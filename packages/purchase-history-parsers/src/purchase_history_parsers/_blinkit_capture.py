"""Offline interpretation of Blinkit v2 display slots. Locations are one-based."""

import re
from datetime import date
from decimal import Decimal

from ._report import Finding

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
AMOUNT = re.compile(r"([+-]?)\s*₹\s*(\d{1,3}(?:,\d{2})*,\d{3}|\d+)(?:\.(\d{1,2}))?")
FIELDS = {
    "image_text_snippet_type_30": {"title", "subtitle1", "subtitle3"},
    "cart_bill_item": {"left_header", "right_header"},
    "text": {"title", "subtitle2"},
}


def money(text):
    if not text:
        return None
    match = AMOUNT.fullmatch(text.strip())
    if not match:
        raise ValueError("invalid amount")
    return Decimal(match[1] + match[2].replace(",", "") + "." + (match[3] or "00"))


def printed_day(text):
    match = re.search(r"\b(\d{1,2})\s+([a-z]{3})[a-z]*,?\s+(\d{4})\b", text, re.IGNORECASE)
    if not match:
        return None
    return date(int(match[3]), MONTHS.index(match[2].lower()) + 1, int(match[1])).isoformat()


def item(fields):
    quantity = re.search(r"\bx\s*(\d+)\s*$", fields.get("subtitle1", ""), re.IGNORECASE)
    price = fields.get("subtitle3", "")
    strike = re.search(r"~~(.*?)~~", price)
    return {
        "name": fields["title"],
        "qty": quantity[1] if quantity else None,
        "mrp": money(strike[1]) if strike else None,
        "price": money(re.sub(r"~~.*?~~", "", price).strip()),
    }


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid count")
    return value


def decode_order(order, index, issues):
    header = order["header"]
    if order.keys() != {"header", "widgets", "extra"} or header.keys() != {"id", "cart_id", "status", "subtitle"}:
        raise ValueError("changed order layout")
    if not isinstance(order["widgets"], list) or not header["id"] or not header["cart_id"]:
        raise ValueError("invalid order")
    if count(order["extra"]):
        issues.append(Finding("unknown_fields", index))
    items, bill = [], []
    totals, dates = set(), set()
    subtitle = header["subtitle"] or ""
    if "₹" in subtitle:
        totals.add(money(subtitle.split("•", 1)[0]))
    placed = payment = None
    for pos, widget in enumerate(order["widgets"], 1):
        kind = widget["type"]
        if kind in ("excluded", "unrecognised") and len(widget) == 1:
            if kind == "unrecognised":
                issues.append(Finding("unknown_widget", index, pos))
            continue
        if kind not in FIELDS or widget.keys() != {"type", "fields", "extra"}:
            raise ValueError("invalid widget")
        fields = widget["fields"]
        if count(widget["extra"]) or fields.keys() - FIELDS[kind]:
            issues.append(Finding("unknown_fields", index, pos))
        try:
            if kind == "image_text_snippet_type_30":
                product = item(fields)
                items.append(product)
                if product["qty"] is None or product["price"] is None:
                    issues.append(Finding("incomplete_item", index, pos))
            elif kind == "cart_bill_item":
                label, amount = fields["left_header"], fields["right_header"]
                bill.append({"label": label, "amount": amount})
                if re.fullmatch(r"(bill total|grand total|to pay|amount paid)\s*:?", label.strip(), re.IGNORECASE):
                    totals.add(money(amount))
            elif fields["title"].lower().startswith("paid via ") and payment is None and len(fields) == 1:
                payment = fields["title"][9:].strip()
            elif fields["title"].lower().startswith("order placed"):
                if day := printed_day(fields["subtitle2"]):
                    dates.add(day)
                placed = placed or fields["subtitle2"]
            else:
                issues.append(Finding("unknown_widget", index, pos))
        except (ValueError, KeyError, TypeError):
            issues.append(Finding("invalid_widget", index, pos, blocking=True))
    if day := printed_day(subtitle):
        dates.add(day)
    if len(totals) > 1 or len(dates) > 1:
        issues.append(Finding("conflicting_values", index, blocking=True))
    total = next(iter(totals), None)
    if header["status"] == "DELIVERED" and (not items or total is None or total <= 0):
        issues.append(Finding("incomplete_order", index, blocking=True))
    if not header["status"] or (not dates and header["status"] == "DELIVERED"):
        issues.append(Finding("missing_context", index))
    return {
        "id": header["id"], "cart_id": header["cart_id"], "status": header["status"],
        "date_text": subtitle or placed, "date": next(iter(dates), None), "payment": payment,
        "items": items, "bill": bill, "total": total, "currency": "INR" if total is not None else None,
    }
