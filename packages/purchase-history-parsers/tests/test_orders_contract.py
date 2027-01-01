import json
from decimal import Decimal

import pytest
from purchase_history_parsers import inspect_file, parser
from purchase_history_parsers.models import Item, Purchase


def test_blinkit_missing_zero_and_unknown(tmp_path):
    doc = tmp_path / "orders.json"
    order = {
        "id": "fake",
        "date": None,
        "status": "DELIVERED",
        "total": None,
        "currency": None,
        "payment": None,
        "items": [{"name": "Sample", "qty": None, "price": None}],
        "bill": [{"label": "Delivery", "amount": "FREE"}],
    }
    doc.write_text(json.dumps([order, dict(order, total=0, id="two")]))
    read = parser("blinkit").parse
    first, second = read(doc)
    assert first.amount is None and first.date is None and first.items[0].quantity is None
    assert first.bill[0].amount == "FREE" and second.amount == Decimal(0)
    assert first.items[0].line_total is None
    doc.write_text(json.dumps([order, dict(order, new_field="secret")]))
    assert inspect_file(read, doc).outcome == "rejected"


def test_sensitive_data():
    record = Purchase(
        store="shop",
        order_id="ABC",
        date=None,
        amount=None,
        currency=None,
        kind="other",
        status=None,
        ship_to=("Hidden location",),
        items=(Item(name="Private title"),),
    )
    assert "Hidden" not in repr(record) and "Private" not in repr(record.items)
    with pytest.raises(ValueError) as e:
        Item(name="Private title", quantity="Private amount")
    assert "Private" not in str(e.value)


@pytest.mark.parametrize(
    "name,body",
    [
        (
            "steam_email",
            "Invoice: 123|Date issued: 1 Jan, 2026 @ 9:00 am IST|added to your Steam Library|Sample|Total: ₹10.00|Account name: Example|Your total for this transaction: ₹10.00",
        ),
        (
            "google_play_email",
            "Order number: GPA.1111|Order date: 1 Jan 2026 9:00:00 AM IST|Item Price Sample ₹10.00|Total: ₹10.00",
        ),
        ("amazon_email", "Order #|123-1234567-1234567|Sample|Quantity: 1|₹10.00|Total|₹10.00"),
        ("swiggy_email", "Order ID:|123456|BILL DETAILS|Sample x1|₹10|Paid Via Card|₹10"),
    ],
)
def test_email(tmp_path, name, body):
    path = tmp_path / "order.html"
    path.write_text(
        "<!-- Date: Thu, 01 Jan 2026 10:00:00 +0530 | Subject: Example -->"
        + "".join(f"<p>{line}</p>" for line in body.split("|"))
    )
    read = parser(name).parse
    result = parser(name).parse_with_report(path)
    assert result.coverage == "receipt_markers_checked" and list(result.records) == read(path)
    [row] = read(path)
    if name in {"amazon_email", "swiggy_email"}:
        assert row.date is None and row.sent_at is not None
    assert row.amount == 10 and row.currency == "INR"
    assert row.items[0].name == "Sample" and [row] == read(path)
    path.write_text("unknown layout")
    assert inspect_file(read, path).outcome == "rejected"


def test_receipt_identity(tmp_path):
    path = tmp_path / "sample.html"
    for ref in ("GPA.1111", "GPA.2222"):
        path.write_text(
            f"<p>Order number: {ref}</p><p>Order date: 1 Jan 2026 9:00:00 AM IST</p>"
            "<p>Item Price Sample (Deluxe) ₹10.00</p><p>Total: ₹10.00</p>"
        )
        [row] = parser("google_play_email").parse_with_report(path).records
        assert row.order_id == ref and row.items[0].name == "Sample (Deluxe)"


def test_repeated_amazon_marker(tmp_path):
    path = tmp_path / "order.html"
    text = ("<!-- Date: Thu, 01 Jan 2026 10:00:00 +0530 | Subject: Example -->"
            + "<p>Order #</p><p>123-1234567-1234567</p>" * 2
            + "<p>Sample</p><p>Quantity: 1</p><p>₹10.00</p><p>Total</p><p>₹10.00</p>")
    path.write_text(text)
    report = parser("amazon_email").parse_with_report
    assert len(report(path).records) == 1
    path.write_text(text + "<p>Order #</p>")
    assert report(path).coverage == "failed"


def test_amazon_duplicate_details(tmp_path):
    path = tmp_path / "order.html"
    header = "<!-- Date: Thu, 01 Jan 2026 10:00:00 +0530 | Subject: Example -->"
    detail = ("<p>Order #</p><p>123-1234567-1234567</p><p>Sample</p>"
              "<p>Quantity: 1</p><p>₹10.00</p><p>Total</p><p>₹10.00</p>")
    report = parser("amazon_email").parse_with_report
    path.write_text(header + detail * 2)
    assert len(report(path).records) == 1
    path.write_text(header + detail * 2 + "<p>Thank you for shopping.</p>")
    assert len(report(path).records) == 1
    for changed in (detail.replace("10.00", "11.00"), detail.replace("Sample", "Different")):
        path.write_text(header + detail + changed)
        result = report(path)
        assert result.coverage == "failed" and not result.records
