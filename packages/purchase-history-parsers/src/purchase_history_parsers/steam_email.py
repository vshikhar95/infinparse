"""Steam 'Thank you for your Steam purchase!' receipt email (the issuer, body saved as html).

One Purchase per email, keyed like the purchase-history export (store 'steam', order_id '<invoice>:purchase'; the
email's Invoice number is the history page's transid), so an email and an export row for the same order merge.
Key-activation mails ('activated your product') carry no invoice and raise. Typed: items (a bundle is one item under its own name), VAT/GST as additive tax adjustments, Steam Wallet payment
(is_store_credit), aware placed_at. Items + tax must add up to each block's Total and to the receipt total.
identity() reads the "Account name:" line (customer_id); the greeting repeats it. Fixture-verified only: no real receipt files."""

import re
from decimal import Decimal
from pathlib import Path

from ._mail import aware, ist_date, lines, reconcile
from .models import Adjustment, Identity, Item, OrderStatus, Payment, Purchase

MONEY = r"([₹$])\s*([\d,]+(?:\.\d+)?)"


def _money(m, i=1):
    """(amount, currency) from MONEY's groups i, i+1 of match m."""
    return Decimal(m[i + 1].replace(",", "")), "INR" if m[i] == "₹" else "USD"


def parse(path) -> list[Purchase]:
    ls = lines(path)
    text = " ".join(ls)
    inv = re.search(r"Invoice:\s*(\d+)", text)
    when = re.search(r"Date issued:\s*(\d{1,2} \w{3}, \d{4}) @ (\d{1,2}:\d\d ?[ap]m) (\w+)", text)
    total = re.search(r"Your total for this transaction:\s*" + MONEY, text)
    if not (inv and when and total):
        raise ValueError("not a Steam purchase receipt (no invoice, date or total)")
    amount, currency = _money(total)
    start = next((i for i, line_text in enumerate(ls) if "added to your Steam Library" in line_text), -1) + 1
    end = next(i for i, line_text in enumerate(ls) if line_text.startswith("Account name"))
    buf: list[str]
    items, adj, buf, sub, tax = [], [], [], None, Decimal(0)
    for line_text in ls[start:end]:
        if m := re.fullmatch(r"Subtotal[^:]*:\s*" + MONEY, line_text):
            sub = _money(m)[0]
        elif m := re.fullmatch(r"((?:GST|VAT)[^:]*):\s*" + MONEY, line_text):
            adj.append(Adjustment(kind="tax", label=m[1], amount=_money(m, 2)[0]))
            tax += adj[-1].amount
        elif re.fullmatch(r"[₹$]\s*0", line_text):  # a free item: its name, then just "₹ 0"
            items.append(Item(name=buf.pop(), unit_price=Decimal(0), line_total=Decimal(0)))
        elif m := re.fullmatch(r"Total:\s*" + MONEY, line_text):
            t = _money(m)[0]
            if sub is not None and abs(sub + tax - t) > 1:
                raise ValueError("Steam receipt items do not add up to its total")
            # a bundle is listed under its own name; its contents follow "This bundle contains:" (no parent field to hold them)
            name = buf[buf.index("This bundle contains:") - 1] if "This bundle contains:" in buf else buf[-1]
            line = sub if sub is not None else t  # Subtotal is before tax; the tax lines are the adjustments
            items.append(
                Item(
                    name=name,
                    unit_price=line,
                    line_total=line,
                    components=tuple(buf[buf.index("This bundle contains:") + 1 :])
                    if "This bundle contains:" in buf
                    else (),
                )
            )
            buf, sub, tax = [], None, Decimal(0)
        else:
            buf.append(line_text)
    if not items:
        raise ValueError("Steam receipt has no items")
    method = re.search(r"Payment method:\s*(.+?)\s*(?:Your total|This email)", text)
    pay = (Payment(method=method[1].strip(), is_store_credit=method[1].strip() == "Steam Wallet"),) if method else ()
    reconcile(Path(path).name, amount, items, adj, pay)
    return [
        Purchase(
            store="steam",
            order_id=f"{inv[1]}:purchase",
            date=ist_date(when[1], when[2].replace(" ", ""), when[3], "%d %b, %Y %I:%M%p"),
            placed_at=aware(when[1], when[2].replace(" ", ""), when[3], "%d %b, %Y %I:%M%p"),
            kind="purchase",
            status=OrderStatus.COMPLETED,
            amount=amount,
            currency=currency,
            payments=pay,
            items=tuple(items),
            adjustments=tuple(adj),
            subtotal=None,
        )
    ]


def identity(path) -> Identity:
    ls = lines(path)
    i = next((i for i, line_text in enumerate(ls) if line_text.startswith("Account name")), None)
    name = (
        ls[i].split(":", 1)[1].strip()
        if i is not None and ":" in ls[i] and ls[i].split(":", 1)[1].strip()
        else (ls[i + 1] if i is not None and i + 1 < len(ls) else None)
    )
    return Identity(customer_id=name)


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "steam_email")
