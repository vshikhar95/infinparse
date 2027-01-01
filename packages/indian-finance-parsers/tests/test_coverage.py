import io
from decimal import Decimal
from pathlib import Path

import pytest
from indian_finance_parsers.importers import icici_bank, icici_card, sbi_bank, sbi_ppf, zerodha_ledger
from indian_finance_parsers.portfolio import zerodha_holdings
from openpyxl import Workbook


@pytest.mark.parametrize("variant", ["a", "b"])
def test_card_layout(variant, tmp_path):
    path = Path(__file__).parent / "fixtures" / f"icici_card_{variant}.csv"
    original = icici_card.parse_with_report(path)
    assert original.coverage == "warning" and original.issues[0].row == 11
    clean = tmp_path / "clean.csv"
    clean.write_text("\n".join(path.read_text().splitlines()[:-1]))
    result = icici_card.parse_with_report(clean)
    assert result.coverage == "rows_and_columns_checked" and result.expected == 3
    assert list(result.records) == icici_card.parse(path)
    copy = tmp_path / "private.csv"
    copy.write_text(path.read_text().replace("Transaction Details", "CONFIDENTIAL"))
    report = icici_card.parse_with_report(copy)
    assert not report.records and report.coverage == "failed"
    assert report.issues[0].column == 3 and report.issues[0].row == 4
    assert "CONFIDENTIAL" not in repr(report) and "private" not in repr(report)
    copy.write_text(path.read_text() + "\nUnseen section,CONFIDENTIAL\n")
    report = icici_card.parse_with_report(copy)
    assert report.coverage == "warning" and report.records == result.records
    assert "CONFIDENTIAL" not in repr(report) and "TESTMART" not in repr(report)


def test_in_memory_workbook_and_extra_sheet():
    book = Workbook()
    book.active.append(["Date", "Details", "Debit", "Credit", "Balance"])
    book.active.append(["01/01/2026", "Example", "20", "", "80"])
    book.create_sheet("Other")
    stream = io.BytesIO()
    book.save(stream)
    stream.name = "test.xlsx"
    result = sbi_bank.parse_with_report(stream)
    assert stream.tell() == 0 and not stream.closed
    assert result.coverage == "warning" and result.issues[0].sheet == 2
    assert result.expected == len(result.records) == 1


@pytest.mark.parametrize("reader,header", [
    (sbi_bank, ["Date", "Details", "Debit", "Credit", "Balance"]),
    (icici_bank, ["S No.", "Transaction Date", "Balance(INR)"]),
    (zerodha_holdings, ["Symbol", "ISIN"]),
])
def test_unknown_column_blocks_table(reader, header, tmp_path):
    book = Workbook()
    book.active.append(header + ["Confidential"])
    path = tmp_path / "statement.xlsx"
    book.save(path)
    report = reader.parse_with_report(path)
    assert report.coverage == "failed" and not report.records
    assert report.issues[0].column == len(header) + 1
    assert "Confidential" not in repr(report)


def test_ppf_and_broker(tmp_path):
    path = tmp_path / "page.html"
    path.write_text("<table><tr><td>01/01/2026</td><td>Test</td><td>5</td><td>15</td></tr></table>")
    report = sbi_ppf.parse_with_report(path, opening_balance=Decimal(10))
    assert report.expected == 1 and report.records[0].amount == 5
    path.write_text(path.read_text().replace("</table>", "<tr><td>unmapped</td></tr></table>"))
    assert sbi_ppf.parse_with_report(path).issues[0].row == 2
    path = tmp_path / "example.csv"
    path.write_text("particulars,posting_date,debit,credit,net_balance\nOpening Balance,,,,10\nTest,2026-01-01,,5,15\n")
    assert zerodha_ledger.parse_with_report(path).expected == 1
    path.write_text(path.read_text() + "Bad,2026-01-02,1,,14,unexpected\n")
    assert zerodha_ledger.parse_with_report(path).issues[0].row == 4
