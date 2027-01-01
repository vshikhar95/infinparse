"""Amazon order confirmations with a Date and Subject header comment.
Preserve the message timestamp separately from the printed placement date. The subject
can provide a truncated item name. Order totals include any unitemised shipping."""

import re
from datetime import datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from ._mail import reconcile
from .models import Item, OrderStatus, Purchase

INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u2060\u2066\u2067\u2068\u2069\xad\u034f\ufeff\xa0"), " ")
ORDER_ID = re.compile(r"\d{3}-\d{7}-\d{7}$")
AMOUNT = re.compile(r"(?:₹|Rs\.?)\s*([\d,]+(?:\.\d\d)?)$")
PLACED = re.compile(r"Placed on \w+, (\w+ \d{1,2}, \d{4})$")
HEADER = re.compile(r"<!-- Date: (.*?) \| Subject: (.*?) -->")
SUBJECT_ITEM = re.compile(r"^Your Amazon\.in order of (.+?)(\.\.\.)?(?: and \d+ more item\(s\))?$")


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self._skip -= tag in ("script", "style")

    def handle_data(self, data):
        if not self._skip and (t := " ".join(data.translate(INVISIBLE).split())):
            self.lines.append(t)


def _amount(line):
    m = AMOUNT.match(line)
    return Decimal(m[1].replace(",", "")) if m else None


def _price(rest):
    """Unit price after 'Quantity: n': '₹', '1,349', '00' (superscript paise) or one '₹1,349.00' line; None if absent."""
    if len(rest) >= 3 and rest[0] == "₹" and re.fullmatch(r"[\d,]+", rest[1]) and re.fullmatch(r"\d\d", rest[2]):
        return Decimal(f"{rest[1].replace(',', '')}.{rest[2]}")
    return _amount(rest[0]) if rest else None


def _item(name, qty=None, price=None):
    return Item(
        name=name, quantity=Decimal(qty) if qty is not None else None, unit_price=price, truncated=name.endswith("...")
    )


def parse(path):
    name = Path(getattr(path, "name", path)).name
    raw = Path(path).read_bytes().decode("utf-8")
    h = HEADER.search(raw)
    if not h:
        raise ValueError(f'{name}: no Date/Subject header comment (fetch_mail save = "body" writes one)')
    sent_at = parsedate_to_datetime(h[1])
    if sent_at.tzinfo is None:
        raise ValueError("missing email time zone")
    m = SUBJECT_ITEM.match(" ".join(h[2].translate(INVISIBLE).split()))
    first_item = m[1] + (m[2] or "") if m else ""
    p = _Text()
    p.feed(raw)
    lines = p.lines
    starts = [
        i
        for i, line_text in enumerate(lines)
        if line_text == "Order #" and i + 1 < len(lines) and ORDER_ID.match(lines[i + 1])
    ]
    out = []
    seen: dict[str, list[str]] = {}
    for a, b in zip(starts, starts[1:] + [len(lines)], strict=True):
        block, oid = lines[a:b], lines[a + 1]
        if "Order Total:" in block:  # older layout
            total = (
                _amount(block[block.index("Order Total:") + 1])
                if block.index("Order Total:") + 1 < len(block)
                else None
            )
            placed = next((PLACED.match(line_text) for line_text in block if PLACED.match(line_text)), None)
            when = datetime.strptime(placed[1], "%B %d, %Y").date() if placed else None
            items = (
                () if any(PLACED.match(line_text) for line_text in lines) or not first_item else (_item(first_item),)
            )
        elif "Total" in block:  # 2025+ layout
            total = _amount(block[block.index("Total") + 1]) if block.index("Total") + 1 < len(block) else None
            when = None
            end = block.index("Total")
            items = tuple(
                _item(block[i - 1], q[1], _price(block[i + 1 : end]))
                for i, line_text in enumerate(block[:end])
                if (q := re.match(r"Quantity: (\d+)$", line_text)) and i
            )
        else:
            continue  # an id listed in the header, not an order block
        if total is None:
            raise ValueError(f"{name}: an order block has no readable total")
        if oid in seen:
            if seen[oid] != block:
                raise ValueError("conflicting Amazon order details")
            continue
        seen[oid] = block
        reconcile(name, total, items, (), ())
        out.append(
            Purchase(
                store="amazon",
                order_id=oid,
                sent_at=sent_at,
                date=when,
                items=items,
                kind="purchase",
                status=OrderStatus.COMPLETED,
                amount=total,
                currency="INR",
            )
        )
    if {lines[a + 1] for a in starts} - seen.keys():
        raise ValueError("order without readable detail")
    if not starts:
        raise ValueError(f"{name}: no order ids found; not an Amazon.in order confirmation?")
    return out


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "amazon_email")
