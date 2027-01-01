"""Swiggy order email (body.html saved by the mail exporter with save = "body": first line is the
`<!-- Date: ... | Subject: ... -->` comment). Food ("Your Swiggy order was delivered") and Instamart ("Your Instamart
order ...") share store "swiggy" (Purchase.service: food | instamart); card charges read `PYU*Swiggy Food` and
`Swiggy Instamart`, so one `match = ["SWIGGY"]` covers both. amount = the bill's "Paid Via" / "Grand Total" (whole
rupees, as billed). Items (line_total), fees/tax/discounts (adjustments) and the paid-via payment are typed; they must add up to it within ₹1 (rounding), else the file is rejected.
Other Swiggy mail (membership, newsletters) raises: keep the mail_fetch query to order mails."""

import re
from decimal import Decimal
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from ._mail import reconcile
from .models import Adjustment, Item, OrderStatus, Payment, Purchase

HEAD = re.compile(r"<!-- Date: (.*?) \| Subject:")
MONEY = re.compile(r"^(- )?₹\s*([\d,]+(?:\.\d+)?)$")
FOOD_ITEM = re.compile(r"^(.+?) x(\d+)$")
IM_ITEM = re.compile(r"^(\d+) x (.+)$")


class _Lines(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style") and self.skip > 0

    def handle_data(self, data):
        if not self.skip and (t := " ".join(data.split())):
            self.lines.append(t)


def _money(line):
    m = MONEY.match(line)
    return None if not m else Decimal(m[2].replace(",", "")) * (-1 if m[1] else 1)


def _after(lines, label):
    i = lines.index(label)  # ValueError if absent
    return lines[i + 1]


def _lines_between(lines, start, stop):
    """(label, amount) for each label line directly followed by a ₹ line or 'FREE' (0). Inline add-ons like
    'With Extra Cheese (₹10)' have no value line of their own and are skipped (already inside the item's price)."""
    return [
        (lines[i], Decimal(0) if lines[i + 1] == "FREE" else _money(lines[i + 1]))
        for i in range(start, stop - 1)
        if _money(lines[i]) is None
        and lines[i] != "FREE"
        and (lines[i + 1] == "FREE" or _money(lines[i + 1]) is not None)
    ]


def _kind(label):
    low = label.lower()
    return "discount" if "discount" in low else "tax" if "tax" in low else "shipping" if "delivery" in low else "fee"


def _split(rows, parse_item):
    """-> (items, adjustments, subtotal): rows whose label parses as an item are items, 'Item Bill' is the subtotal."""
    items, adj, sub = [], [], None
    for label, amt in rows:
        if m := parse_item(label):
            items.append(Item(name=m[0], quantity=Decimal(m[1]), line_total=amt))
        elif label == "Item Bill":
            sub = amt
        else:
            adj.append(Adjustment(kind=_kind(label), label=label, amount=amt))
    return tuple(items), tuple(adj), sub


def _food(lines):
    b, paid = (
        lines.index("BILL DETAILS"),
        next(i for i, line_text in enumerate(lines) if line_text.startswith("Paid Via")),
    )
    items, adj, sub = _split(
        _lines_between(lines, b + 1, paid),
        lambda line_text: (m[1], m[2]) if (m := FOOD_ITEM.match(line_text)) else None,
    )
    return items, adj, sub, lines[paid], _money(lines[paid + 1]), _after(lines, "Order ID:"), "food"


def _instamart(lines):
    if "was successfully delivered." not in lines:
        raise ValueError("Instamart mail: not a delivered order")
    o, s = lines.index("Order Items"), lines.index("Order Summary")
    g = lines.index("Grand Total")
    items, _, _ = _split(
        _lines_between(lines, o + 1, s), lambda line_text: (m[2], m[1]) if (m := IM_ITEM.match(line_text)) else None
    )
    _, adj, sub = _split(_lines_between(lines, s + 1, g), lambda line_text: None)
    if sum(i.line_total for i in items) != sub:
        raise ValueError("Instamart mail: item prices do not add up to Item Bill")
    return items, adj, sub, "", _money(lines[g + 1]), _after(lines, "Your Instamart order id:"), "instamart"


def parse(path):
    html = Path(path).read_text(encoding="utf-8")
    head = HEAD.match(html)
    if not head:
        raise ValueError("no Date header comment at the top (not saved by the mail exporter with save = 'body')")
    sent_at = parsedate_to_datetime(head[1])
    if sent_at.tzinfo is None:
        raise ValueError("missing email time zone")
    p = _Lines()
    p.feed(html)
    lines = p.lines
    try:
        if "BILL DETAILS" in lines:
            items, adj, sub, paid_line, total, order_id, kind = _food(lines)
        elif "Order Summary" in lines:
            items, adj, sub, paid_line, total, order_id, kind = _instamart(lines)
        else:
            raise ValueError("not a Swiggy order email (no bill section)")
    except StopIteration:
        raise ValueError("Swiggy order email: 'Paid Via' line missing") from None
    if total is None or total < 0 or not re.fullmatch(r"\d{6,}", order_id):
        raise ValueError("Swiggy order email: total or order id not readable")
    method = re.sub(r"^Paid Via\s*", "", paid_line)
    pay = (Payment(method=method, amount=total),) if method else ()
    reconcile(Path(path).name, total, items, adj, pay)
    # placed_at stays None: the journey prints only times of day, and the Date header is the send time
    return [
        Purchase(
            store="swiggy",
            order_id=order_id,
            sent_at=sent_at,
            date=None,
            items=items,
            kind="purchase",
            status=OrderStatus.COMPLETED,
            amount=total,
            currency="INR",
            subtotal=sub,
            service=kind,
            payments=pay,
            adjustments=adj,
        )
    ]


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "swiggy_email")
