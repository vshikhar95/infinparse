"""PlayStation Store receipt email saved as HTML ("Thank You For Your Purchase", pre-order confirmations).
One order per file. ₹0 orders (PS Plus claims) are kept; the loader flags them, the parser only reports kind.
Prints and captured: order number, date (day only), items with price (+ recurring fee and its next date), subtotal, tax, total,
the cards charged (brand, first 4 and last 4 digits, amount), "Current Wallet Amount" (wallet_balance, the balance when
bought, not a payment).
identity() reads the "Name: <name> Online ID: <id>" line (holder_name, customer_id); the receipt prints no address or e-mail."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from ._mail import reconcile
from .models import Adjustment, Identity, Item, OrderStatus, Payment, Purchase

RS = r"Rs ([\d,]+(?:\.\d\d)?)"
CARD = re.compile(r"(VISA|MasterCard|MC|AMEX|American Express|RuPay)\s*(\d{4})\*+(\d{4})\s*:\s*" + RS)
RECUR = re.compile(r"Recurring Subscription Fee: " + RS + r" will be charged on (\S+)")


def _money(s):
    return Decimal(s.replace(",", ""))


def _text(raw):
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup("style"):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _items(details):
    """Item names with their prices; a recurring-fee line belongs to the item before it."""
    fees = []

    def mark(m):
        fees.append(m)
        return f"\x00{len(fees) - 1}\x00"

    pieces = re.split(RS, RECUR.sub(mark, details))  # name, price, name, price, ..., name
    names, prices = pieces[::2], pieces[1::2]
    items: list[dict]
    items, last = [], None  # last: index in `items` of the item the next marker belongs to
    for k, piece in enumerate(names):
        for n in re.findall(r"\x00(\d+)\x00", piece):
            if last is not None:
                items[last]["recurring_price"] = _money(fees[int(n)][1])
                try:
                    items[last]["renews_on"] = datetime.strptime(fees[int(n)][2].rstrip(".,"), "%d/%m/%Y").date()
                except ValueError:
                    pass  # a date format we do not know: the fee amount is still kept
        name = re.sub(r"\x00\d+\x00", "", piece).strip()
        if name:
            price = _money(prices[k]) if k < len(prices) else None
            items.append({"name": name, "unit_price": price, "line_total": price})
            last = len(items) - 1
        else:
            last = None
    return [Item(**i) for i in items]


def parse(path):
    t = _text(Path(path).read_text(encoding="utf-8"))
    order = re.search(r"Order Number: (\d+)", t)
    when = re.search(r"(?:Date Purchased|Date and time of purchase): (\d\d/\d\d/\d{4})", t)  # new | old layout
    total = re.search(r"Total: " + RS, t)
    if not (order and when and total):
        raise ValueError("not a PlayStation purchase receipt (missing order number, date or total)")
    heading = re.search(r"Details (?:Unit of )?Price", t)
    start = heading.end() if heading else len(t)  # no Details heading: no items
    end = min(
        (i for i in (t.find("Subtotal:"), t.find("Current Wallet Amount"), t.find("Total:")) if i > start),
        default=len(t),
    )
    items = _items(t[start:end])
    cards = CARD.findall(t[total.end() :])
    payments = tuple(
        Payment(method=f"{n} {a}…{b}", amount=_money(c), card_brand=n, card_suffix=b) for n, a, b, c in cards
    )
    sub, tax, wallet = (re.search(p + RS, t) for p in ("Subtotal: ", r"\bTax: ", r"Current Wallet Amount\*?: "))
    amount = _money(total[1])
    adjustments = (Adjustment(kind="tax", amount=_money(tax[1])),) if tax else ()
    # The receipt may list just the card share of a mixed wallet/card purchase.
    # The printed wallet balance is not the amount spent from it.
    if sum(p.amount for p in payments if p.amount is not None) > amount:
        raise ValueError("card contribution exceeds receipt total")
    reconcile(Path(path).name, amount, items, adjustments, ())
    return [
        Purchase(
            store="playstation",
            order_id=order[1],
            date=datetime.strptime(when[1], "%d/%m/%Y").date(),
            kind="purchase" if amount > 0 else "other",
            status=OrderStatus.COMPLETED,
            amount=amount,
            currency="INR",
            subtotal=_money(sub[1]) if sub else None,
            items=tuple(items),
            payments=payments,
            adjustments=adjustments,
            wallet_balance=_money(wallet[1]) if wallet else None,
        )
    ]


def identity(path) -> Identity:
    m = re.search(r"\bName: (.+?) Online ID: (\S+)", _text(Path(path).read_text(encoding="utf-8")))
    return Identity(holder_name=m[1] if m else None, customer_id=m[2] if m else None)


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "playstation")
