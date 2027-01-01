"""Blinkit order export (blinkit-orders.PERSONAL.json from the browser exporter)."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

from purchase_history_parsers import blinkit

FIXTURE = Path(__file__).parent / "fixtures" / "blinkit_orders.json"


def by_id():
    return {p.order_id: p for p in blinkit.parse(FIXTURE)}


def test_delivered_order_is_a_purchase_with_total_date_and_items():
    p = by_id()["ORD1000000001"]
    assert (p.store, p.kind, p.amount, p.currency, p.date, p.store_type) == (
        "blinkit",
        "purchase",
        D(150),
        "INR",
        date(2024, 3, 1),
        "DELIVERED",
    )
    assert " | ".join(i.name for i in p.items) == "Test Milk 500ml | Test Bread"


def test_cancelled_and_null_total_orders_are_other():
    ps = by_id()
    assert (ps["ORD1000000002"].kind, ps["ORD1000000002"].store_type) == ("other", "CANCELLED")
    assert (ps["ORD1000000003"].kind, ps["ORD1000000003"].amount) == ("other", None)


def test_order_without_a_date_is_retained():
    assert by_id()["ORD1000000004"].date is None


def test_card_digits_never_reach_payment():
    ps = by_id()
    assert (
        ps["ORD1000000001"].payments[0].method,
        ps["ORD1000000005"].payments[0].method,
        ps["ORD1000000002"].payments[0].method,
    ) == ("Card", "Card", "UPI")


def test_item_quantity_and_line_price():
    first, second = by_id()["ORD1000000001"].items
    assert first.line_total == 50 and second.quantity == 2 and second.line_total == 100


def test_ids_are_stable_across_reparses():
    assert [p.order_id for p in blinkit.parse(FIXTURE)] == [p.order_id for p in blinkit.parse(FIXTURE)]


def test_capture_coverage_and_failures(tmp_path):
    import json

    import pytest

    path = tmp_path / "capture.json"
    assert blinkit.parse_with_report(FIXTURE).coverage == "not_assessed"
    order = {
        "header": {"id": "ORD1", "cart_id": "7", "subtitle": "₹150 • 1 Mar", "status": "DELIVERED"},
        "widgets": [
            {"type": "image_text_snippet_type_30", "extra": 0,
             "fields": {"title": "Milk", "subtitle1": "pack x 2", "subtitle3": "₹100"}},
            {"type": "cart_bill_item", "extra": 0, "fields": {"left_header": "Bill total", "right_header": "₹150"}},
        ], "extra": 0,
    }
    doc = {"version": 2, "format": "infinparse.blinkit", "unknownList": 0, "orders": [order]}
    path.write_text(json.dumps(doc))
    assert blinkit.parse_with_report(path).records[0].date is None
    order["header"]["subtitle"] += " 2024"
    path.write_text(json.dumps(doc))
    assert blinkit.parse_with_report(path).coverage == "captured_slots_checked"
    for broken in (dict(doc, version=3), dict(doc, orders=[order,order]), dict(doc, orders=[]), dict(doc, extra=True)):
        path.write_text(json.dumps(broken))
        assert blinkit.parse_with_report(path).coverage == "failed"
        with pytest.raises(ValueError):
            blinkit.parse(path)
    widgets = [{"type": "text", "extra": 0, "fields": {"title": "Order placed", "subtitle2": value}}
               for value in ("1 Mar 2024", "2 Mar 2024")]
    path.write_text(json.dumps(dict(doc, orders=[dict(order, widgets=order["widgets"] + widgets)])))
    assert blinkit.parse_with_report(path).issues[0].code == "conflicting_values"
    order["widgets"][1]["fields"]["right_header"] = "₹160"
    path.write_text(json.dumps(doc))
    result = blinkit.parse_with_report(path)
    assert not result.records and result.issues[0].code == "conflicting_values"


def test_legacy_unmasked_method_still_strips_digits():
    payment, = blinkit._payment("Card " + " ".join(["4111"] + ["1111"] * 3))
    assert payment.method == "Card" and payment.card_suffix is None
