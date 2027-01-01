"""ICICI savings account: netbanking 'OpTransactionHistory*.xls' export."""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.checks import check_balance_chain, order_by_balance
from indian_finance_parsers.models import Direction, Identity, Statement, Txn

DATES = re.compile(r"(?<!\d)(\d\d)\D(\d\d)\D(\d{4})(?!\d)")


def _date(s):
    match = re.fullmatch(r"(\d\d)\D(\d\d)\D(\d{4})", s.strip())
    if not match:
        raise ValueError("ICICI date is not dd/mm/yyyy")
    d, m, y = match.groups()
    return date(int(y), int(m), int(d))


def _amt(s):
    return Decimal(str(s).replace(",", "").strip() or "0")


def _period(df, hdr):
    """(from, to) from the first line above the table that names a period and holds two dates, else (None, None)."""
    for _, r in df.iloc[:hdr].iterrows():
        text = " ".join(c for c in r if c.strip())
        found = DATES.findall(text)
        if len(found) >= 2 and re.search(r"period|from", text, re.IGNORECASE):
            try:
                return tuple(date(int(y), int(m), int(d)) for d, m, y in found[:2])
            except ValueError:
                pass
    return None, None


def _identity(df, hdr):
    """What the rows above the table print about the holder: the account number (the first token of the 'Account Number'
    cell's neighbour; the product text after it is not identity). The export prints no name or address."""
    for _, r in df.iloc[:hdr].iterrows():
        cells = [c.strip() for c in r if c.strip()]
        if "Account Number" in cells[:-1]:
            return Identity(account_number=cells[cells.index("Account Number") + 1].split()[0])
    return Identity()


def _read(path):
    """(Statement header, Txns, Identity): the one extraction path."""
    import pandas as pd  # the excel extra; imported here so the PDF importers don't need it

    df = pd.read_excel(path, header=None, dtype=str).fillna("")
    hdr = next(i for i, r in df.iterrows() if any(c.strip() == "S No." for c in r))
    cols = {c.strip(): j for j, c in enumerate(df.iloc[hdr])}
    rows: list[
        dict
    ] = []  # one dict per sheet row; a wrapped remark extends the previous row's narration before records freeze
    for _, r in df.iloc[hdr + 1 :].iterrows():
        sno, remarks = r.iloc[cols["S No."]].strip(), r.iloc[cols["Transaction Remarks"]].strip()
        if not sno and r.iloc[cols["Transaction Date"]].strip():
            raise ValueError("missing transaction serial")
        if not sno:
            if remarks and rows:  # long remarks wrap onto a row with only the remarks cell
                rows[-1]["narration"] += remarks
            continue
        if not sno.isdigit():
            break  # legend/footer starts
        amounts = [r.iloc[cols[c]].strip() for c in ("Deposit Amount(INR)", "Withdrawal Amount(INR)")]
        if not any(amounts) or all(_amt(n) for n in amounts) or not r.iloc[cols["Balance(INR)"]].strip():
            raise ValueError("invalid transaction amount or balance")
        cheque = r.iloc[cols["Cheque Number"]].strip() if "Cheque Number" in cols else ""
        rows.append(
            {
                "serial_no": sno,
                "date": _date(r.iloc[cols["Transaction Date"]]),
                "value_date": _date(r.iloc[cols["Value Date"]])
                if "Value Date" in cols and r.iloc[cols["Value Date"]].strip()
                else None,
                "amount": _amt(r.iloc[cols["Deposit Amount(INR)"]]) - _amt(r.iloc[cols["Withdrawal Amount(INR)"]]),
                "narration": remarks,
                "balance_after": _amt(r.iloc[cols["Balance(INR)"]]),
                "ref": cheque or None,
                "ref_kind": "cheque" if cheque else None,
            }
        )
    txns = [
        Txn(
            currency="INR",
            direction=Direction.CREDIT if w["amount"] > 0 else Direction.DEBIT if w["amount"] < 0 else None,
            **w,
        )
        for w in rows
    ]
    expected = sum(1 for v in df.iloc[hdr + 1 :, cols["S No."]] if v.strip().isdigit())
    if len(txns) != expected:  # an early stop still passes the balance chain, so count explicitly
        raise ValueError(f"parsed {len(txns)} rows but sheet has {expected} numbered rows")
    if len(txns) > 1 and txns[0].date > txns[-1].date:
        txns.reverse()  # export can be newest-first; the balance chain needs oldest-first
    txns = order_by_balance(txns)
    check_balance_chain(txns)
    start, end = _period(df, hdr)
    if start and end:
        name = Path(getattr(path, "name", path)).name
        if any(not start <= t.date <= end for t in txns):
            raise ValueError(f"{name}: a row's date falls outside the printed period (period regex or document)")
    return Statement(currency="INR", period_start=start, period_end=end), txns, _identity(df, hdr)


def parse(path):
    return _read(path)[1]


def statement(path):
    """Header: the period the export covers (no totals are printed)."""
    return _read(path)[0]


def identity(path):
    return _read(path)[2]


def meta(path):
    return {}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from functools import partial

    from indian_finance_parsers._coverage import checked, sheet_table

    return checked(parse, path, partial(sheet_table, bank="icici"), **options)
