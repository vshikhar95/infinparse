"""Amazon 'Request your data' export (Your Orders.zip): orders grouped per order id, cancellations dropped, refunds."""

import csv
import io
import zipfile
from datetime import date
from decimal import Decimal as D

from purchase_history_parsers import amazon

ORDER_COLS = [
    "Order ID",
    "Order Date",
    "Website",
    "Currency",
    "Product Name",
    "Total Amount",
    "Order Status",
    "Payment Method Type",
    "Shipping Address",
]
REFUND_COLS = [
    "Order ID",
    "Refund Date",
    "Creation Date",
    "Currency",
    "Refund Amount",
    "Disbursement Type",
    "Reversal Status",
    "Website",
]


def _csv(cols, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, cols)
    w.writeheader()
    w.writerows(rows)
    return "﻿" + buf.getvalue()  # Amazon writes a BOM


def _zip(tmp_path, orders, refunds):
    p = tmp_path / "Your Orders.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Your Amazon Orders/Order History.csv", _csv(ORDER_COLS, orders))
        z.writestr("Your Returns & Refunds/Refund Details.csv", _csv(REFUND_COLS, refunds))
    return p


def o(oid, day, name, total, status="Closed", pay="Visa - 1111", site="Amazon.in", cur="INR"):
    return {
        "Order ID": oid,
        "Order Date": f"2026-01-{day:02d}T10:00:00Z",
        "Website": site,
        "Currency": cur,
        "Product Name": name,
        "Total Amount": total,
        "Order Status": status,
        "Payment Method Type": pay,
        "Shipping Address": "SECRET ADDRESS",
    }


def test_items_of_one_order_become_one_purchase(tmp_path):
    p = _zip(tmp_path, [o("A1", 5, "Kettle", "1,299"), o("A1", 5, "Mug", "200")], [])
    [x] = amazon.parse(p)
    assert (
        x.store,
        x.order_id,
        x.date,
        " | ".join(i.name for i in x.items),
        x.kind,
        x.amount,
        x.currency,
        x.payments[0].method,
    ) == ("amazon", "A1", date(2026, 1, 5), "Kettle | Mug", "purchase", D(1499), "INR", "Visa - 1111")
    assert x.ship_to == ("SECRET ADDRESS",)
    assert "SECRET" not in repr(x)


def test_cancelled_items_and_orders_are_retained(tmp_path):
    p = _zip(
        tmp_path,
        [
            o("A1", 5, "Kettle", "1299"),
            o("A1", 5, "Mug", "200", status="Cancelled"),
            o("A2", 6, "Lamp", "999", status="Cancelled"),
        ],
        [],
    )
    assert [(x.order_id, " | ".join(i.name for i in x.items), x.amount) for x in amazon.parse(p)] == [
        ("A1", "Kettle | Mug", D(1299)),
        ("A2", "Lamp", None),
    ]


def test_gift_card_orders_charge_no_real_account(tmp_path):
    p = _zip(
        tmp_path,
        [
            o("A1", 5, "Book", "349", pay="Gift Certificate/Card"),
            o("A2", 6, "Pen", "50", pay="Gift Certificate/Card and Visa - 1111"),
        ],
        [],
    )
    assert [(x.order_id, x.payments[0].is_store_credit) for x in amazon.parse(p)] == [("A1", True), ("A2", False)]


def test_completed_refunds_are_negative_rows_keyed_per_order(tmp_path):
    refund = {
        "Order ID": "A1",
        "Refund Date": "2026-01-20T10:00:00Z",
        "Currency": "INR",
        "Refund Amount": "2,399",
        "Disbursement Type": "Refund",
        "Reversal Status": "Completed",
        "Website": "Amazon.in",
    }
    other = dict(refund, **{"Disbursement Type": "FATEReport"})
    rows = amazon.parse(_zip(tmp_path, [o("A1", 5, "Shoes", "2399")], [refund, refund, other]))
    refunds = [(x.order_id, x.kind, x.date, x.amount) for x in rows if x.kind == "refund"]
    assert refunds == [
        ("refund:A1:1", "refund", date(2026, 1, 20), D(-2399)),
        ("refund:A1:2", "refund", date(2026, 1, 20), D(-2399)),
    ]


def test_refund_keeps_creation_date_separate(tmp_path):
    refund = {
        "Order ID": "A1",
        "Refund Date": "Not Applicable",
        "Creation Date": "2026-01-18T10:00:00Z",
        "Currency": "INR",
        "Refund Amount": "10",
        "Disbursement Type": "Refund",
        "Reversal Status": "Completed",
        "Website": "Amazon.in",
    }
    rows = amazon.parse(_zip(tmp_path, [], [refund]))
    assert rows[0].date is None
    assert [(x.created_on, x.amount) for x in rows] == [(date(2026, 1, 18), D(-10))]


def test_refund_without_an_amount_is_unknown(tmp_path):
    refund = {
        "Order ID": "A1",
        "Refund Date": "2026-01-20T10:00:00Z",
        "Creation Date": "",
        "Currency": "INR",
        "Refund Amount": "Not Applicable",
        "Disbursement Type": "Refund",
        "Reversal Status": "Completed",
        "Website": "Amazon.in",
    }
    assert amazon.parse(_zip(tmp_path, [], [refund]))[0].amount is None


def test_incomplete_total(tmp_path):
    p = _zip(tmp_path, [o("A1", 5, "Kettle", "100"), o("A1", 5, "Mug", "Not Available")], [])
    [row] = amazon.parse(p)
    assert row.amount is None and row.items[0].reported_total == 100


def test_digital_mixed_currency():
    import pytest

    rows = [{"Order ID": "A", "Order Status": "SUCCESS", "Price Currency Code": c} for c in ("USD", "INR")]
    with pytest.raises(ValueError, match="mixed digital"):
        amazon._digital(rows)
