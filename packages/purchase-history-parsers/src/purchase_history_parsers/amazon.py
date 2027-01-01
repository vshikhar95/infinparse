"""Amazon ZIP. Keep all order lines and refund events, including cancellations and incomplete rows."""

import csv
import io
import re
import zipfile
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from .models import Adjustment, Item, OrderStatus, Payment, Purchase

MAX_MEMBER_BYTES = 200 * 1024 * 1024  # a real export is a few MB; a zip bomb expands far past this
ORDERS = "Your Amazon Orders/Order History.csv"
DIGITAL = "Your Amazon Orders/Digital Content Orders.csv"
DIGITAL_TYPE = "Digital Content Orders"
REFUNDS = "Your Returns & Refunds/Refund Details.csv"
STATUS = {"Closed": OrderStatus.COMPLETED, "Cancelled": OrderStatus.CANCELLED}
CARD = re.compile(r"(.+?) - (\d{4})")  # "Visa - 1234"


def _rows(z, name):
    if name not in z.namelist():
        return []
    if z.getinfo(name).file_size > MAX_MEMBER_BYTES:
        raise ValueError(f"{name.rsplit('/', 1)[-1]} in the zip is too large to be an Amazon export")
    with z.open(name) as stream, io.TextIOWrapper(stream, "utf-8-sig") as text:
        reader = csv.DictReader(text, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("missing or duplicate Amazon columns")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("malformed Amazon record")
        return rows


def _amt(s):
    return Decimal(s.replace(",", ""))


def _num(s):
    """A printed number, or None for 'Not Available' and blanks."""
    if s in (None, "", "Not Applicable", "Not Available"):
        return None
    return _amt(s)


def _day(s):
    return date.fromisoformat(s[:10]) if s[:1].isdigit() else None  # "Not Shipped"


def _printed(rows, col):
    """The distinct non-blank values of a column over an order's rows, in order ("Not Available" is the export's blank)."""
    return list(dict.fromkeys(v for r in rows if (v := r.get(col, "").strip()) and v != "Not Available"))


def _parts(rows, col):
    """The order's address cell split at its commas (all distinct addresses)."""
    return tuple(part for v in _printed(rows, col) for p in v.split(",") if (part := p.strip()))


def _order(rows):
    """One order's item rows -> Purchase, including cancelled items."""
    live = [r for r in rows if r["Order Status"] != "Cancelled"]
    first = (live or rows)[0]
    if len({r["Currency"] for r in rows}) != 1:
        raise ValueError("mixed order currencies")
    status = {s for s in (r["Order Status"] for r in rows) if s not in STATUS}
    if status:
        raise ValueError("Order History.csv: unknown Order Status")
    placed: datetime | None = datetime.fromisoformat(first["Order Date"])
    if placed is not None and placed.tzinfo is None:
        placed = None
    items = tuple(
        Item(
            name=r["Product Name"],
            quantity=_num(r.get("Original Quantity")),
            unit_price=_num(r.get("Unit Price")),
            discount=_num(r.get("Total Discounts")),
            status=STATUS[r["Order Status"]],
            shipping=_num(r.get("Shipping Charge")),
            reported_total=_num(r["Total Amount"]),
            shipment_subtotal=_num(r.get("Shipment Item Subtotal")),
            shipment_tax=_num(r.get("Shipment Item Subtotal Tax")),
            unit_tax=_num(r.get("Unit Price Tax")),
            sku=r["ASIN"] if r.get("ASIN", "") not in ("", "Not Available") else None,
            shipped_on=_day(r.get("Ship Date", "")),
        )
        for r in rows
    )

    def sums(col):
        return [n for r in live if (n := _num(r.get(col))) is not None]

    adjustments = tuple(
        Adjustment(kind=k, amount=sum(v))
        for k, v in (("tax", sums("Shipment Item Subtotal Tax")), ("shipping", sums("Shipping Charge")))
        if v
    )
    pay = first["Payment Method Type"]
    gift: dict[str, Any] = {
        k: "; ".join(_printed(rows, c)) or None
        for k, c in (
            ("gift_message", "Gift Message"),
            ("gift_sender", "Gift Sender Name"),
            ("gift_recipient", "Gift Recipient Contact"),
        )
    }
    card = CARD.fullmatch(pay)
    return Purchase(
        store="amazon",
        order_id=first["Order ID"],
        date=date.fromisoformat(first["Order Date"][:10]),
        placed_at=placed,
        kind="purchase" if live else "other",
        status=OrderStatus.COMPLETED if live else OrderStatus.CANCELLED,
        amount=sum((_amt(r["Total Amount"]) for r in live), Decimal(0)) if live else None,
        currency=first["Currency"],
        subtotal=sum(sums("Shipment Item Subtotal"), Decimal(0)) if sums("Shipment Item Subtotal") else None,
        service=first["Website"] or None,
        items=items,
        adjustments=adjustments,
        ship_to=_parts(rows, "Shipping Address"),
        bill_to=_parts(rows, "Billing Address"),
        is_gift=True if any(gift.values()) else None,
        **gift,
        payments=(
            Payment(
                method=pay,
                card_brand=card[1] if card else None,
                card_suffix=card[2] if card else None,
                is_store_credit=pay == "Gift Certificate/Card",
            ),
        )
        if pay
        else (),
    )


def _digital(rows):
    """Digital Content Orders.csv -> one Purchase per order id (a row per component)."""
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r["Order ID"], []).append(r)
    out = []
    for oid, rs in groups.items():
        if any(r["Order Status"] != "SUCCESS" for r in rs):
            raise ValueError("Digital Content Orders.csv: unknown Order Status")
        first = rs[0]
        placed = datetime.fromisoformat(first["Order Date"])
        if placed.tzinfo is None:
            raise ValueError("Digital Content Orders.csv: Order Date has no time zone")
        out.append(
            Purchase(
                store="amazon",
                order_id=oid,
                date=date.fromisoformat(first["Order Date"][:10]),
                placed_at=placed,
                kind="purchase",
                status=OrderStatus.COMPLETED,
                amount=sum((_amt(r["Transaction Amount"]) for r in rs), Decimal(0)),
                currency=first["Price Currency Code"] or None,
                store_type=DIGITAL_TYPE,
                service=first["Marketplace"] or None,
                items=tuple(
                    Item(
                        name=r["Product Name"],
                        quantity=_num(r.get("Original Quantity")),
                        sku=r["ASIN"] if r.get("ASIN", "") not in ("", "Not Available") else None,
                    )
                    for r in rs
                ),
            )
        )
    return out


def parse(path):
    with zipfile.ZipFile(path) as z:
        if not set(z.namelist()).intersection({ORDERS, REFUNDS, DIGITAL}):
            raise ValueError("no Amazon order files")
        if any(z.namelist().count(n) > 1 for n in (ORDERS, REFUNDS, DIGITAL)):
            raise ValueError("duplicate Amazon order file")
        orders, refunds, digital = _rows(z, ORDERS), _rows(z, REFUNDS), _rows(z, DIGITAL)
    groups: dict[str, list] = {}
    order_ids: list[str] = []  # order ids in the order their first non-cancelled row appears
    for r in orders:
        groups.setdefault(r["Order ID"], []).append(r)
        if r["Order ID"] not in order_ids:
            order_ids.append(r["Order ID"])
    by_id = {oid: p for oid in order_ids if (p := _order(groups[oid]))}
    out: list[Purchase] = list(by_id.values())
    seen: Counter[tuple[str, str]] = Counter()
    for r in refunds:
        oid = r["Order ID"]
        amount = _num(r["Refund Amount"])
        complete = r["Disbursement Type"] == "Refund" and r["Reversal Status"] == "Completed" and amount is not None
        prefix = "refund" if complete else "event"
        seen[(prefix, oid)] += 1
        out.append(
            Purchase(
                store="amazon",
                order_id=f"{prefix}:{oid}:{seen[(prefix, oid)]}",
                store_ref=oid,
                date=_day(r["Refund Date"]),
                created_on=_day(r["Creation Date"]),
                printed_date=r["Refund Date"] or None,
                status=OrderStatus.COMPLETED if complete else None,
                kind="refund" if complete else "other",
                amount=-amount if amount is not None and r["Disbursement Type"] == "Refund" else amount,
                currency=r["Currency"] or None,
                service=r["Website"] or None,
                store_type=r["Disbursement Type"] or None,
                refund_quantity=_num(r.get("Quantity")),
                direct_debit_refund=_num(r.get("Direct Debit Refund Amount")),
                payment_status=r.get("Payment Status") or None,
                reversal_status=r["Reversal Status"] or None,
            )
        )
    return out + _digital(digital)


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "amazon")
