"""icici_bank_pdf on synthetic pdfplumber-like pages (invented values; layout mimics the real statement)."""

import copy
import json
from decimal import Decimal as D
from pathlib import Path

import pytest
from indian_finance_parsers.importers import icici_bank_pdf as P

PAGES = json.loads((Path(__file__).parent / "fixtures" / "icici_bank_pdf_pages.json").read_text())


class Page:
    def __init__(self, d):
        self.words, self.lines = d["words"], d["lines"]

    def extract_words(self):
        return self.words


def rows(pages=PAGES):
    return P.from_pages([Page(p) for p in pages], "x.pdf")


def test_rows_descriptions_and_reconciliation():
    t = rows()
    assert [(r.date.isoformat(), r.amount, r.balance_after) for r in t] == [
        ("2030-01-03", D("-250.00"), D("9750.00")),
        ("2030-01-05", D("-2000.00"), D("7750.00")),
        ("2030-01-31", D("100000.00"), D("107750.00")),
        ("2030-01-31", D("500.00"), D("108250.00")),
    ]
    assert t[0].description == (
        "UPI/TESTMART/testmart-alias/MandateExe/AXIS " + "BANK/000000000001/AXI00000000000000000000000000000"[:49] + "42/"
    )
    assert t[1].description == "WMS/Mutual Fund/ABC-000000000/00000000000000"
    assert t[2].description == "NEFT-TESTREF0000-TEST EMPLOYER LTD SALARY JAN-0000-TEST0000"
    assert P.meta("x") == {}


def test_broken_page_total_raises():
    bad = copy.deepcopy(PAGES)
    for w in bad[0]["words"]:
        if w["text"] == "2,250.00":
            w["text"] = "2,251.00"
    with pytest.raises(ValueError, match="total debits"):
        rows(bad)


def test_missing_row_breaks_the_chain_not_silently():
    bad = copy.deepcopy(PAGES)
    bad[0]["words"] = [w for w in bad[0]["words"] if w["text"] != "7,750.00"]
    with pytest.raises(ValueError):
        rows(bad)


def test_typed_fields_and_statement():
    t = rows()
    assert [r.merchant for r in t] == [t[0].merchant, None, "TEST EMPLOYER LTD", "TEST FRIEND"] and t[0].merchant
    assert [r.direction.value for r in t] == ["debit", "debit", "credit", "credit"]
    assert all(r.value_date is None for r in t)
    st = P._read([Page(p) for p in PAGES], "x.pdf")[0]
    assert (st.opening_balance, st.closing_balance) == (D("10000.00"), D("108250.00"))
    assert st.total_credits == D("100500.00") and st.total_debits == D("2250.00")


def test_labelled_identity():
    mail = "pat" + "@" + "example.invalid"
    i = P.labelled_identity(f"Account Number: {'6' * 12} Customer ID : {'5' * 9} Email {mail} Mobile No: {'9' * 10}")
    assert (i.account_number, i.customer_id, i.email, i.phone, i.holder_name) == (
        "6" * 12,
        "5" * 9,
        mail,
        "9" * 10,
        None,
    )
    assert rows() and P.labelled_identity("no labels") == P.labelled_identity("")


def test_report_distinguishes_opening_from_missing_postings(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    lines = ["01-01-2030 B/F 10,000.00"] + ["03-01-2030 Example 100.00"] * 4
    page = SimpleNamespace(extract_text=lambda: "\n".join(lines), close=lambda: None)
    monkeypatch.setattr(P.pdfplumber, "open", lambda *a, **kw: nullcontext(SimpleNamespace(pages=[page])))
    monkeypatch.setattr(P, "_read_file", lambda _: (None, rows()))
    result = P.parse_with_report("example.pdf")
    assert result.coverage == "page_text_checked" and list(result.records) == rows()
    lines.append("03-01-2030 Example 200.00")
    assert P.parse_with_report("example.pdf").issues[0].code == "excess_dated_lines"
    lines.pop(0)
    assert P.parse_with_report("example.pdf").coverage == "failed"
