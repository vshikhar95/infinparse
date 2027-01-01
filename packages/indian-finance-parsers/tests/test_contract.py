"""Fictional documents exercising the public extraction contract."""

import os
from datetime import date, time
from decimal import Decimal as D

import pytest
from indian_finance_parsers import adapter, inspect_file
from indian_finance_parsers.importers import icici_card, zerodha_ledger
from indian_finance_parsers.models import Identity
from indian_finance_parsers.trades import zerodha_contract_note as note

HEADER = "Accountno:,1111\nCustomer Name:,Example Person\nStatement Date:,01/01/2026\n"
ROWS = "01/01/2026,1,Shop,0,0.00,70.00,\n02/01/2026,2,Shop,,,12.00,CR\n"


def test_exact_fields(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text(HEADER + ROWS)
    debit, credit = icici_card.parse(path)
    assert (debit.serial_no, debit.ref, debit.fx_amount, debit.reward_points) == ("1", None, D("0.00"), 0)
    assert debit.currency is None and debit.fx_currency is None
    assert (credit.fx_amount, credit.reward_points, credit.amount) == (None, None, D("12.00"))
    assert icici_card.statement(path).statement_date == date(2026, 1, 1)
    assert icici_card.identity(path) == Identity(holder_name="Example Person", account_number="1111")
    assert "Person" not in repr(icici_card.identity(path))
    assert "Shop" not in repr(debit)
    assert inspect_file(icici_card.parse, path, expected=2).outcome == "count matched"
    assert inspect_file(icici_card.parse, path, expected=3).outcome == "count mismatch"
    os.utime(path, (1, 1))
    assert icici_card.parse(path) == [debit, credit]


@pytest.mark.parametrize(
    "bad",
    ["2026-02-01,1,Secret,0,1,5.00,", "03/01/2026,2,Secret,0,,4.00,INVALID", "Transaction Date,SerNo,Secret,Amount"],
)
def test_no_partial_rows_or_values(tmp_path, bad):
    path = tmp_path / "secret.csv"
    path.write_text(HEADER + ROWS + bad + "\n")
    with pytest.raises(ValueError) as e:
        icici_card.parse(path)
    assert "Secret" not in str(e.value)
    result = inspect_file(icici_card.parse, path)
    assert result.outcome == "rejected" and result.records is None and "secret" not in repr(result)


def test_unrecognised_ledger(tmp_path):
    path = tmp_path / "ledger-ABC-example.csv"
    path.write_text("posting_date,particulars,net_balance,debit,credit,extra\n2026-01-01,Shop,10,2,,value\n")
    with pytest.raises(ValueError):
        zerodha_ledger.parse(path)
    assert zerodha_ledger.identity(path).customer_id is None


@pytest.mark.parametrize(
    "name,body",
    [
        (
            "hdfc_card_alert",
            "Rs. 10.00 has been debited from your HDFC Bank Credit Card ending 1111 towards SHOP on 29 Sep, 2026 at 18:34:43.",
        ),
        ("sbi_card_alert", "Rs. 10.00 spent on your Test Credit Card ending 1111 at SHOP on 18/10/26."),
        (
            "icici_card_alert",
            "Credit Card XX1111 has been used for a transaction of Rs 10.00 on May 10, 2026 at 15:12:00. Info: SHOP. The Available Credit Limit is Rs 90.00 and Total Credit Limit is Rs 100.00",
        ),
        ("sbi_bank_alert", "A/C XX1111 Debited INR 10.00 on 10/05/26 -SHOP. Avl Bal INR 90.00"),
    ],
)
def test_alerts_are_pending(tmp_path, name, body):
    doc = tmp_path / "message.html"
    doc.write_text("<p>" + body + "</p>")
    reader = adapter("importers", name)
    [row] = reader.parse(doc)
    assert row.amount == D("-10.00") and row.pending
    assert reader.meta(doc)["last4"] == "1111"
    assert row == reader.parse(doc)[0]
    report = reader.parse_with_report(doc)
    assert report.records == (row,) and report.coverage == "record_count_checked"
    doc.write_text("unrecognised template")
    with pytest.raises(ValueError):
        reader.parse(doc)


def test_note_preserves_printed_times_and_order():
    lines = [
        "Contract Note No: TEST1",
        "Trade Date: 01/01/2026",
        "Equity",
        "10 10:10:00 21 10:10:01 DEMO-EQ/INE000X01011 S NSE 1 0.00 12.00 12.00",
        "Pay in/Pay out 12.00",
        "Net amount receivable 12.00",
    ]
    [trade], summary = note._read(lines)
    assert (trade.order_id, trade.order_clock, trade.trade_clock, trade.price) == (
        "10",
        time(10, 10),
        time(10, 10, 1),
        None,
    )
    assert summary.net_amount == 12
    with pytest.raises(ValueError):
        note._read(lines[:-1] + ["Net amount receivable 16.00"])
