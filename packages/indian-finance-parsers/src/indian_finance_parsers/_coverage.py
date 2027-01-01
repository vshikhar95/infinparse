"""Optional structural checks for offline readers. No source values in findings."""

import csv
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    blocking: bool = True
    page: int = 0
    sheet: int = 0
    row: int = 0
    column: int = 0


@dataclass(frozen=True, slots=True)
class ReadResult:
    records: tuple[Any, ...] = field(repr=False)
    coverage: str
    issues: tuple[Finding, ...] = ()
    pages: int = 0
    expected: int | None = None


def rewind(path):
    if hasattr(path, "seek"):
        path.seek(0)


def checked(reader, path, scan, **kwargs) -> ReadResult:
    issues: list[Finding] = []
    pages = 0
    expected = None
    try:
        rewind(path)
        scope, expected, pages = scan(path, issues)
        if not any(f.blocking for f in issues):
            rewind(path)
            rows = tuple(reader(path, **kwargs))
            if expected is not None and len(rows) != expected:
                issues.append(Finding("row_count_mismatch"))
            elif not rows:
                issues.append(Finding("no_records"))
            else:
                return ReadResult(rows, "warning" if issues else scope, tuple(issues), pages, expected)
    except (MemoryError, OSError, ImportError):
        raise
    except Exception:  # noqa: BLE001 - sanitise third-party parser failures at this API boundary
        issues.append(Finding("invalid_layout_or_values"))
    finally:
        rewind(path)
    return ReadResult((), "failed", tuple(issues), pages, expected)


def card_csv(path, issues):
    from .importers.icici_card import CARD, DATE

    columns = (
        "transaction date", "serno", "transaction details", "reward point header",
        "intl.amount", "amount(in rs)", "billingamountsign",
    )
    found = False
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as stream:
        for n, row in enumerate(csv.reader(stream, strict=True), 1):
            if not any(c.strip() for c in row):
                continue
            first = row[0].strip()
            label = first.lower().rstrip(".:").replace(" ", "")
            if label == "transactiondate":
                found = True
                for col in range(max(len(columns), len(row))):
                    if col >= len(row) or col >= len(columns) or row[col].strip().lower() != columns[col]:
                        issues.append(Finding("unexpected_column", row=n, column=col + 1))
            elif DATE.fullmatch(first):
                count += 1
                if len(row) != 7:
                    issues.append(Finding("row_width", row=n))
            elif label in {"accountno", "statementdate", "customername", "address"} or CARD.fullmatch(first):
                if any(c.strip() for c in row[1 if CARD.fullmatch(first) else 2:]):
                    issues.append(Finding("unknown_fields", False, row=n))
            elif re.match(r"^\d+[/-]", first) or any(c.strip() for c in row[3:]):
                issues.append(Finding("unreadable_row", row=n))
            else:
                issues.append(Finding("unknown_section", False, row=n))
    if not found:
        issues.append(Finding("missing_header", False))
    return "rows_and_columns_checked", count, 0


def broker_csv(path, issues, *, ledger):
    allowed = {"particulars", "posting_date", "cost_center", "voucher_type", "debit", "credit", "net_balance"} if ledger else {"symbol", "isin", "trade_date", "exchange", "segment", "series", "trade_type", "auction", "quantity", "price", "trade_id", "order_id", "order_execution_time"}
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as stream:
        data = csv.reader(stream, strict=True)
        header = next(data, [])
        for col, label in enumerate(header, 1):
            if label not in allowed or header.count(label) != 1:
                issues.append(Finding("unexpected_column", row=1, column=col))
        for n, row in enumerate(data, 2):
            if not row:
                continue
            if len(row) != len(header):
                issues.append(Finding("row_width", row=n))
            elif not ledger or row[header.index("posting_date")]:
                count += 1
    return "rows_and_columns_checked", count, 0


def ppf_table(path, issues):
    from bs4 import BeautifulSoup

    page = BeautifulSoup(html.unescape(Path(path).read_text(encoding="utf-8")), "html.parser")
    count = 0
    for n, row in enumerate(page.find_all("tr"), 1):
        cells = row.find_all("td")
        labels = row.find_all("th")
        if labels and (len(labels) != 4 or any(
            not c.get_text(strip=True).casefold().startswith(label)
            for c, label in zip(labels, ("date", "description", "amount", "balance"), strict=False)
        )):
            issues.append(Finding("unexpected_column", row=n))
        if len(cells) == 4:
            count += 1
        elif cells:
            issues.append(Finding("row_width", row=n))
    return "table_rows_checked", count, 0


def sheet_table(path, issues, *, bank):
    import pandas as pd

    from .importers.sbi_bank import _date

    if bank == "sbi":
        key = "Date"
        allowed = {"Date", "Details", "Ref No/Cheque No", "Debit", "Credit", "Balance"}
        financial = {"Debit", "Credit", "Balance"}
    else:
        key = "S No."
        financial = {"Withdrawal Amount(INR)", "Deposit Amount(INR)", "Balance(INR)"}
        allowed = financial | {"S No.", "Value Date", "Transaction Date", "Cheque Number", "Transaction Remarks"}
    with pd.ExcelFile(path) as book:
        for number in range(2, len(book.sheet_names) + 1):
            issues.append(Finding("additional_sheet", False, sheet=number))
        table = pd.read_excel(book, header=None, dtype=str, keep_default_na=False)
    header: list[str] = []
    count = 0
    summary = 0
    for n, values in enumerate(table.itertuples(index=False, name=None), 1):
        row = [str(v).strip() for v in values]
        if not header:
            if key not in row or (bank == "sbi" and "Balance" not in row):
                continue
            header = row
            for j, label in enumerate(header, 1):
                if label and (label not in allowed or header.count(label) != 1):
                    issues.append(Finding("unexpected_column", sheet=1, row=n, column=j))
            continue
        if not any(row):
            continue
        if bank == "sbi" and any(x.startswith("Statement Summary") for x in row):
            summary = n
            continue
        cell = row[header.index(key)]
        if (bank == "sbi" and _date(cell)) or (bank == "icici" and cell.isdigit()):
            count += 1
        elif summary and n <= summary + 2:
            continue
        elif any(x and h in financial for h, x in zip(header, row, strict=True)):
            issues.append(Finding("unreadable_row", sheet=1, row=n))
        elif cell and not cell.lower().startswith("legend"):
            issues.append(Finding("unknown_section", False, sheet=1, row=n))
        for col, (label, value) in enumerate(zip(header, row, strict=True), 1):
            if value and not label:
                issues.append(Finding("unlabelled_column", sheet=1, row=n, column=col))
    if not header:
        issues.append(Finding("missing_header"))
    return "rows_and_columns_checked", count, 0


def pdf_pages(path, issues, *, password=None, candidates=None, opening_row=None):
    import pdfplumber

    with pdfplumber.open(path, password=password) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            text = (page.extract_text() or "").strip()
            if candidates is not None:
                for line, value in enumerate(text.splitlines(), 1):
                    if re.match(r"^\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", value) and re.search(
                        r"\d[\d,]*\.\d{2}(?!\d)", value
                    ):
                        if opening_row and not candidates and opening_row.fullmatch(value.strip()):
                            opening_row = None  # only one B/F can precede the first posting
                            continue
                        candidates.append((n, line))
            if not text:
                issues.append(Finding("unreadable_page", page=n))
            page.close()
        if not pdf.pages:
            issues.append(Finding("no_pages"))
        return "page_text_checked", None, len(pdf.pages)


def holdings_sheet(path, issues):
    from openpyxl import load_workbook

    from .portfolio.zerodha_holdings import EXTRA

    allowed = set(EXTRA) | {"Symbol", "ISIN", "Instrument Type", "Average Price", "Sector", "Previous Closing Price"}
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        active = book.active
        index = book.index(active) + 1
        for number in range(1, len(book.sheetnames) + 1):
            if number != index:
                issues.append(Finding("additional_sheet", False, sheet=number))
        header = None
        count = 0
        for n, row in enumerate(active.iter_rows(values_only=True), 1):
            if header is None:
                if "Symbol" not in row or "ISIN" not in row:
                    continue
                header = row
                for col, label in enumerate(row, 1):
                    if label and (label not in allowed or row.count(label) > 1):
                        issues.append(Finding("unexpected_column", sheet=index, row=n, column=col))
                continue
            symbol = row[header.index("Symbol")]
            if symbol and not str(symbol).startswith("Notes:"):
                count += 1
                for col, value in enumerate(row, 1):
                    if value is not None and not header[col-1]:
                        issues.append(Finding("unlabelled_column", sheet=index, row=n, column=col))
        if header is None:
            issues.append(Finding("missing_header"))
        return "rows_and_columns_checked", count, 0
    finally:
        book.close()


def statement_pdf(reader, path, *, memo_count=None, opening_row=None, **options):
    """A lower bound from visually dated money lines, independent of each table parser."""
    from functools import partial

    candidates: list[tuple[int, int]] = []
    result = checked(reader, path, partial(pdf_pages, candidates=candidates, opening_row=opening_row), **options)
    accounted = len(result.records) + (memo_count() if memo_count else 0)
    if result.records and len(candidates) > accounted:
        return ReadResult((), "failed", (Finding("excess_dated_lines"),), result.pages, len(candidates))
    return result
