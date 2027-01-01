"""Steam: saved 'Account > View purchase history' page (store.steampowered.com/account/history).

One Purchase per history row. Prints and captured: date, item names, type (store_type; is_gift when it says
Gift), payment (brand with last 2 digits, a wallet part and a card part when split), list price and discount percent (list_total,
discount_pct), price after discount (subtotal), tax (Adjustment), shipping (Adjustment, none printed so far), total, wallet change
and wallet balance. Per-item prices are not printed.
identity() reads the account menu: the persona (display) name as holder_name and the "Account name" login as customer_id. The page prints
no e-mail; the 17-digit SteamID appears only inside links and is not captured. Ids: `<transid>:<kind>` (+ nth repeat); market rows hash their text."""

import hashlib
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from ._mail import reconcile
from .models import Adjustment, Identity, Item, OrderStatus, Payment, Purchase

SPLIT = re.compile(
    r"(?P<sym>₹|\$)\s?(?P<w>[\d,.]+)(?: USD)? Wallet (?P=sym)\s?(?P<c>[\d,.]+)(?: USD)? (?P<brand>.+)"
)  # "₹ 300 Wallet ₹ 999 Visa"
CARD = re.compile(r"(.+?) \*\*(\d{1,4})")  # "Visa **11"
BRANDS = {"Visa", "MasterCard"}


def _cell(row, cls):
    return row.select_one(f"td.{cls}")


def _text(node):
    """The node's text pieces, stripped; [] for a missing node."""
    return list(node.stripped_strings) if node else []


def _money(s):
    """'₹ 1,299' -> (Decimal('1299'), 'INR'); '$9.99 USD' -> (Decimal('9.99'), 'USD')."""
    m = re.search(r"[\d,]+(?:\.\d+)?", s)
    if not m:
        return None, None
    return Decimal(m.group().replace(",", "")), "INR" if "₹" in s else s.split()[-1] if re.fullmatch(
        "[A-Z]{3}", s.split()[-1]
    ) else None


def _signed(s):
    """'-₹ 999' -> Decimal(-999); '+$9.99 USD' -> Decimal('9.99'); blank -> None."""
    n = _money(s)[0]
    return None if n is None else -n if s.lstrip().startswith("-") else n


def _order_id(transid, row, kind, seen):
    """A purchase and its refund(s) share a transid, so key on transid + kind (+ nth repeat).
    Market rows have no transid: hash the row's text so a re-saved page maps to the same id."""
    if not transid:
        return "h" + hashlib.sha1(" ".join(_text(row)).encode()).hexdigest()[:16]
    key = f"{transid.group(1)}:{kind}"
    seen[key] += 1
    return key if seen[key] == 1 else f"{key}:{seen[key]}"


def _instrument(text, amount):
    m = CARD.fullmatch(text)
    return Payment(
        method=text,
        amount=amount,
        card_brand=m[1] if m else text if text in BRANDS else None,
        card_suffix=m[2] if m else None,
    )


def _payments(payment, kind, amount):
    """The payment column as Payments: a split names both parts with amounts; a single payment carries the total on purchases."""
    if not payment:
        return ()
    if m := SPLIT.fullmatch(payment):
        return (
            Payment(method="Wallet", amount=Decimal(m["w"].replace(",", "")), is_store_credit=True),
            _instrument(m["brand"], Decimal(m["c"].replace(",", ""))),
        )
    whole = amount if kind == "purchase" else None
    if payment == "Wallet" or payment.startswith("Wallet "):  # "Wallet", "Wallet Credit"
        return (Payment(method=payment, amount=whole, is_store_credit=True),)
    return (_instrument(payment, whole),)


def parse(path):
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    out: list[Purchase] = []
    seen: Counter[str] = Counter()
    for row in soup.select("table.wallet_history_table tr.wallet_table_row"):
        transid = re.search(r"transid=(\d+)", " ".join(str(v) for v in row.attrs.values()))
        type_lines = _text(_cell(row, "wht_type"))
        if not type_lines:
            continue  # header-ish rows
        raw_type, payment = type_lines[0], re.sub(r"\s+", " ", " ".join(type_lines[1:]))
        amount, currency = _money(" ".join(_text(_cell(row, "wht_total"))))
        if amount is None:
            raise ValueError("unreadable Steam transaction total")
        wallet_change = " ".join(_text(_cell(row, "wht_wallet_change")))
        if "Market" in raw_type:
            kind = "market"
        elif "Refund" in raw_type:
            kind, amount = "refund", -amount
        elif "Purchase" in raw_type or "Gift" in raw_type:
            kind = "purchase"
        else:
            kind = "other"
        if kind == "market" and wallet_change.startswith("+"):
            amount = -amount  # sold an item: money came back into the wallet
        payments = _payments(payment, kind, amount)
        if kind == "purchase":
            reconcile(Path(path).name, amount, (), (), payments)
        orig = row.select_one(".wht_original_price")
        if orig:  # discounted: struck-through list price, price paid, percent
            subtotal = _money(row.select_one(".wht_discounted_price").get_text())[0]
            pct = re.search(r"[\d.]+", row.select_one(".wht_discount_pct").get_text())
        else:
            subtotal, pct = _money(" ".join(_text(_cell(row, "wht_base_price"))))[0], None
        adjustments = [
            Adjustment(kind=k, amount=_money(" ".join(t))[0])
            for k, t in (("tax", _text(_cell(row, "wht_tax"))), ("shipping", _text(_cell(row, "wht_shipping"))))
            if t
        ]
        out.append(
            Purchase(
                store="steam",
                # market rows have no transid: hash the row's text so re-saved pages map to the same id
                order_id=_order_id(transid, row, kind, seen),
                store_ref=transid.group(1) if transid else None,
                date=datetime.strptime(_text(_cell(row, "wht_date"))[0], "%d %b, %Y").date(),
                kind=kind,
                status=OrderStatus.REFUNDED if "wht_refunded" in str(row) else OrderStatus.COMPLETED,
                amount=amount,
                currency=currency or None,
                store_type=raw_type,
                is_gift="Gift" in raw_type,
                items=tuple(Item(name=n) for n in _text(_cell(row, "wht_items"))),
                payments=payments,
                adjustments=tuple(adjustments),
                subtotal=subtotal,
                list_total=_money(orig.get_text())[0] if orig else None,
                discount_pct=Decimal(pct[0]) if pct else None,
                wallet_change=_signed(wallet_change),
                wallet_balance=_money(" ".join(_text(_cell(row, "wht_wallet_balance"))))[0],
            )
        )
    return out


def identity(path) -> Identity:
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")

    def text(sel):
        return (n.get_text(strip=True) or None) if (n := soup.select_one(sel)) else None

    return Identity(holder_name=text(".persona_name_text_content"), customer_id=text("#account_dropdown .account_name"))


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "steam")
