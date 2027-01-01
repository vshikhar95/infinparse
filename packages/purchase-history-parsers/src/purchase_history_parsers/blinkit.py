"""Offline Blinkit reader for legacy arrays and versioned browser captures.

A store reference can cover multiple orders. Item price is a line total.
Identity is empty because this source deliberately excludes contact details.
"""

import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from ._blinkit_capture import count, decode_order
from ._report import Finding, ReadResult
from .models import BillLine, Identity, Item, OrderStatus, Payment, Purchase

STATUS = {"DELIVERED": OrderStatus.COMPLETED, "CANCELLED": OrderStatus.CANCELLED, "CANCELED": OrderStatus.CANCELLED}


def _payment(raw):
    method = " ".join(re.sub(r"[\d*•]+|\bX{2,}\b", "", re.sub(r"\([^)]*\)", "", raw or ""), flags=re.IGNORECASE).split())
    if not method:
        return ()
    inner = re.search(r"\(([^)]*)\)", raw)
    words = inner[1].split() if inner else []
    suffix = re.search(r"(\d{1,4})\D*$", inner[1]) if inner else None
    return (
        Payment(
            method=method,
            card_brand=words[0] if len(words) > 1 and words[0].isalpha() else None,
            card_suffix=suffix[1] if suffix else None,
        ),
    )


def _optional(value):
    return None if value in (None, "") else Decimal(str(value))


def _parse(orders):
    out = []
    for o in orders:
        if o.keys() - {"id", "cart_id", "date", "total", "currency", "status", "payment", "items", "date_text", "bill"}:
            raise ValueError("unsupported order field")
        if any(item.keys() - {"name", "qty", "price", "mrp"} for item in o["items"]):
            raise ValueError("unsupported item field")
        if o["status"] is not None and o["status"] not in STATUS:
            raise ValueError("unknown order status")
        total = _optional(o["total"])
        status = STATUS.get(o["status"])
        out.append(
            Purchase(
                store="blinkit",
                order_id=o["id"],
                store_ref=o.get("cart_id") or None,
                printed_date=o.get("date_text") or None,
                date=date.fromisoformat(o["date"]) if o["date"] else None,
                kind="purchase" if status == OrderStatus.COMPLETED and total is not None and total > 0 else "other",
                status=status,
                amount=total,
                currency=o["currency"],
                store_type=o["status"],
                items=tuple(
                    Item(
                        name=i["name"],
                        quantity=_optional(i["qty"]),
                        line_total=_optional(i.get("price")),
                        list_price=_optional(i.get("mrp")),
                    )
                    for i in o["items"]
                ),
                payments=_payment(o["payment"]),
                bill=tuple(BillLine(**line) for line in o.get("bill", [])),
            )
        )
    return out


def identity(path) -> Identity:
    return Identity()


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def parse_with_report(path) -> ReadResult:
    """Return diagnostics without leaking source values or publishing a partial batch."""
    issues: list[Finding] = []
    index = 0
    try:
        data = json.loads(Path(path).read_text(), parse_float=Decimal, object_pairs_hook=_unique)
        if isinstance(data, list):
            return ReadResult(tuple(_parse(data)), "not_assessed")
        if (data.keys() != {"format", "version", "orders", "unknownList"}
                or data["format"] != "infinparse.blinkit" or type(data["version"]) is not int
                or data["version"] != 2 or not isinstance(data["orders"], list) or not data["orders"]):
            raise ValueError("unsupported layout")
        if count(data["unknownList"]):
            issues.append(Finding("unknown_list"))
        orders = []
        seen = set()
        for index, raw in enumerate(data["orders"], 1):
            order = decode_order(raw, index, issues)
            if order["id"] in seen:
                issues.append(Finding("duplicate_order", index, blocking=True))
            seen.add(order["id"])
            orders.extend(_parse([order]))
        if not any(f.blocking for f in issues):
            return ReadResult(tuple(orders), "warning" if issues else "captured_slots_checked", tuple(issues))
    except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
        issues.append(Finding("invalid_layout", index, blocking=True))
    return ReadResult((), "failed", tuple(issues))


def parse(path):
    result = parse_with_report(path)
    if result.coverage == "failed":
        raise ValueError("invalid Blinkit capture")
    if result.issues:
        import warnings
        warnings.warn("Incomplete Blinkit coverage. Inspect parse_with_report(path).issues", UserWarning, stacklevel=2)
    return list(result.records)
