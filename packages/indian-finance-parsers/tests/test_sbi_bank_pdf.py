"""sbi_bank_pdf: rows from page lines (invented values), reconciliation, errors."""

import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from indian_finance_parsers.importers import sbi_bank_pdf as sbi

PAGES = json.loads((Path(__file__).parent / "fixtures" / "sbi_bank_pdf_pages.json").read_text())


def test_rows_and_reconciliation():
    t = sbi.rows_from_pages(PAGES)
    assert len(t) == 4
    assert (t[0].date, t[0].amount, t[0].balance_after) == (date(2026, 9, 1), D("-1000.00"), D("9000.00"))
    assert t[0].description == "UPI/DR/000000000001/TESTMART /ICIC/testmart/1234"  # wrapped line joined, noise skipped
    assert t[2].amount == D("50.00") and t[3].description == "INTEREST CREDIT"


def test_wrong_closing_balance_raises():
    pages = json.loads(json.dumps(PAGES).replace("30-09-26: 9000.00", "30-09-26: 9001.00"))
    with pytest.raises(ValueError, match="closing balance"):
        sbi.rows_from_pages(pages)


def test_dropped_row_breaks_chain():
    pages = json.loads(json.dumps(PAGES))
    del pages[0][7]
    with pytest.raises(ValueError, match="chain"):
        sbi.rows_from_pages(pages)


def test_typed_fields_and_statement():
    st, t, _ = sbi._read(PAGES, "x")
    assert (st.opening_balance, st.closing_balance, st.period_start) == (D("10000.00"), D("9000.00"), None)
    assert [r.direction.value for r in t][:3] == ["debit", "debit", "credit"] and all(r.currency == "INR" for r in t)
    assert all(r.ref is None or r.ref != "" for r in t) and all(r.ref_kind is None for r in t)


def test_identity_from_header_lines():
    mail = "pat" + "@" + "example.invalid"
    lines = [
        "Account Name : MR PAT EXAMPLE",
        "Address : FLAT 7",
        "TOWN NOWHERE 123456",
        "Account Number : " + "7" * 11,
        "CIF No. : " + "8" * 11,
        "Email : " + mail,
        "Date Transaction Reference Ref.No./Chq.No. Credit Debit Balance",
        "Branch : AFTER THE TABLE",
    ]
    i = sbi.header_identity(lines)
    assert (i.holder_name, i.address, i.account_number, i.customer_id, i.email, i.pan) == (
        "MR PAT EXAMPLE",
        ("FLAT 7", "TOWN NOWHERE 123456"),
        "7" * 11,
        "8" * 11,
        mail,
        None,
    )
    assert sbi.header_identity(PAGES[0]).account_number is None  # the fixture prints no header
