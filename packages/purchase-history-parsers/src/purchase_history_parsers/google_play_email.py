"""Google Play 'Your Google Play Order Receipt from <date>' email (the issuer, body saved as html).

One Purchase per email. The order-history export has no order numbers, so its order_id is a hash of date|title|amount;
this parser builds the same hash (dates in IST) so an email and an export row for the same order merge. The email's
GPA/GPAS/SOP number is store_ref. Typed: item (app, developer, recurring_price, renews_on), additive "Tax:" line, payment
method as printed, aware placed_at. "(Includes GST of ...)" is stored separately in included_tax. Trials (0.00) are kept, like the export. The first item names the order; Total is the amount.
identity() reads the "Your account:" line (the receiving e-mail address). Fixture-verified only: no real receipt files."""

import hashlib
import re
from decimal import Decimal
from pathlib import Path

from ._mail import aware, ist_date, lines, reconcile
from .models import Adjustment, Identity, Item, OrderStatus, Payment, Purchase

PRICE = re.compile(r"([₹$])([\d,]+\.\d\d)(?:/(\w+))?")  # group 3: the billing period of a subscription price
DAY = r"\d{1,2}-[A-Za-z]{3,}-\d{4}|[A-Za-z]{3,} \d{1,2}, \d{4}|\d{1,2} [A-Za-z]{3,},? \d{4}"
WHEN = re.compile(
    r"Order date:\s*(" + DAY + r") "
    r"(\d{1,2}:\d\d:\d\d ?[ap]m) (GMT[+-]\d{1,2}:\d\d|\w+)",
    re.IGNORECASE,
)


def _day(s):
    """-> (day text, strptime format) for '08-May-2023', 'Jan 7, 2020', '4 Mar, 2018', '6 Jan 2025'."""
    s = re.sub(r"([A-Za-z]{3})[a-z]+", r"\1", s)  # "Sept" -> "Sep"
    if "-" in s:
        return s, "%d-%b-%Y"
    return (s, "%b %d, %Y") if s[0].isalpha() else (s.replace(",", ""), "%d %b %Y")


def _amt(m):
    return Decimal(m[2].replace(",", ""))


def parse(path) -> list[Purchase]:
    ls = lines(path)
    text = " ".join(ls)
    order = re.search(r"Order number:\s*([A-Z]{3,4}\.\d[\d.-]*\d)", text)
    when = WHEN.search(text)
    head = re.search(r"Item\s+Price\s+(.*?)\s+(?:Subtotal|Tax|Total)\s*:", text)
    total = re.search(r"Total\s*:\s*" + PRICE.pattern, text)
    if not (order and when and head and total):
        raise ValueError("not a Google Play order receipt (no order number, date, item or total)")
    if len(PRICE.findall(head[1])) > 1:
        raise ValueError("multiple Google Play price lines require review")
    price = PRICE.search(head[1])
    if not price:
        raise ValueError("Google Play receipt has no item price")
    # one item per receipt; later prices in the item block are promo/discount lines (Total is what was charged)
    # the export shows the bare title: drop "(by developer)" and the "(app name)" the receipt adds
    # a title with no app-name group loses its own last "(...)"; list it as an exception if one turns up
    printed = head[1][: price.start()].strip()
    dev = re.search(r"\s*\(by ([^()]*)\)$", printed)
    no_dev = printed[: dev.start()] if dev else printed
    app = re.search(r"\s*\(([^()]*)\)$", no_dev)
    title = no_dev[: app.start()] if app else no_dev
    amount = _amt(total)
    day, fmt = _day(when[1])
    dtfmt = fmt + " %I:%M:%S%p"
    d = ist_date(day, when[2].replace(" ", ""), when[3].upper(), dtfmt)
    key = f"{d}|{title}|{amount.to_eng_string()}|1"  # the export's key, first occurrence
    unit = _amt(price)
    renew = re.search(r"Auto[- ]renews on:?\s*(" + DAY + ")", text, re.IGNORECASE)
    rday, rfmt = _day(renew[1]) if renew else (None, None)
    item = Item(
        name=title,
        printed_title=printed,
        unit_price=unit,
        line_total=unit,
        app=app[1] if app else None,
        developer=dev[1] if dev else None,
        renews_on=ist_date(rday, "12:00AM", "IST", rfmt + " %I:%M%p") if rday and rfmt else None,
        recurring_price=unit if price[3] else None,
    )
    sub = re.search(r"Subtotal\s*:\s*" + PRICE.pattern, text)
    tax = re.search(
        r"\bTax\s*:\s*" + PRICE.pattern, text
    )  # additive (USD receipts); "(Includes GST of" is already in Total
    adj = (Adjustment(kind="tax", label="Tax", amount=_amt(tax)),) if tax else ()
    pm = next((line_text for line_text in ls if line_text.startswith("Payment method:")), None)
    k = ls.index(pm) if pm else 0
    method = pm and (pm.split(":", 1)[1].strip() or (ls[k + 1] if k + 1 < len(ls) else ""))
    pay = (Payment(method=method),) if method else ()
    reconcile(Path(path).name, amount, (item,), adj, pay)
    included = re.search(r"Includes GST of\s*" + PRICE.pattern, text, re.IGNORECASE)
    return [
        Purchase(
            included_tax=_amt(included) if included else None,
            store="google_play",
            order_id=hashlib.sha1(key.encode()).hexdigest()[:16],
            store_ref=order[1],
            date=d,
            placed_at=aware(day, when[2].replace(" ", ""), when[3].upper(), dtfmt),
            title=title,
            kind="purchase",
            status=OrderStatus.COMPLETED,
            amount=amount,
            currency="INR" if total[1] == "₹" else "USD",
            subtotal=_amt(sub) if sub else None,
            items=(item,),
            payments=pay,
            adjustments=adj,
        )
    ]


def identity(path) -> Identity:
    ls = lines(path)
    i = next((i for i, line_text in enumerate(ls) if line_text.startswith("Your account")), None)
    mail = (
        (ls[i].split(":", 1)[1].strip() if ":" in ls[i] else "") or (ls[i + 1] if i + 1 < len(ls) else "")
        if i is not None
        else ""
    )
    return Identity(email=mail if re.fullmatch(r"\S+@\S+", mail) else None)


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "google_play_email")
