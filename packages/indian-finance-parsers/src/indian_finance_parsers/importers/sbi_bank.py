"""SBI savings account: netbanking 'AccountStatement_*.xlsx' export (password-protected).
Layout: statement date in A4, period in row 17, header row 'Date | Details | Ref No/Cheque No | Debit | Credit | Balance',
oldest first. Netbanking caps one export at 2,000 transactions, so long histories come as several files."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.checks import check_balance_chain, check_totals
from indian_finance_parsers.models import Direction, Identity, Statement, Txn

DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d")


def _date(s):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    return None


def _amt(s):
    s = re.sub(r"(?i)(?:cr|dr)$", "", str(s).strip()).replace(",", "").replace("₹", "").strip()
    return Decimal(s) if s not in ("", "-") else Decimal(0)


DATE_IN_TEXT = re.compile(r"\d{1,2}[/\- ](?:\d{1,2}|[A-Za-z]{3})[/\- ]\d{2,4}")


def _dates(text):
    """Every date in a line of text, in order; fragments that are no date are skipped."""
    return [d for m in DATE_IN_TEXT.findall(text) if (d := _date(m))]


def _header_dates(df, hdr):
    """(statement date, period start, period end): the statement date from cell A4, the period from the first line
    above the table (after A4) that holds two dates. None where the export does not print them."""
    top = [" ".join(c for c in r if c.strip()) for _, r in df.iloc[:hdr].iterrows()]
    on = _dates(df.iat[3, 0]) if hdr > 3 else []
    period = next((d[:2] for d in (_dates(t) for t in top[4:]) if len(d) >= 2), (None, None))
    return (on[0] if on else None), *period


LABELLED = re.compile(r"\s*([A-Za-z][A-Za-z ]*?)\s*:\s*(.*)", re.DOTALL)


def _identity(df, hdr):
    """The block above the table. Unlabelled cells in column A above the statement date (A4) are the holder (first
    line = name as printed, with title) and the address lines; 'Label : value' cells give the account number and CIF.
    Recognised branch and nominee labels are optional."""
    fields, top = {}, []
    for i in range(min(hdr, len(df))):
        for c in df.iloc[i]:
            if m := LABELLED.fullmatch(c.strip()):
                fields[re.sub(r"\s+", " ", m[1]).lower()] = m[2].strip()
        a = df.iat[i, 0].strip()
        if a and i < 3 and not LABELLED.fullmatch(a):  # the statement date is in A4: name and address sit above it
            top += [ln.strip() for ln in a.splitlines() if ln.strip()]
    return Identity(
        branch=fields.get("branch name") or fields.get("branch") or None,
        branch_code=fields.get("branch code") or None,
        ckycr=fields.get("ckycr number") or None,
        nominee=fields.get("nominee name") or None,
        ifsc=fields.get("ifsc code") or fields.get("ifs code") or None,
        holder_name=top[0] if top else None,
        address=tuple(top[1:]),
        account_number=fields.get("account number") or None,
        customer_id=fields.get("cif number") or None,
    )


def _read(path):
    """(Statement header, Txns, Identity): the one extraction path."""
    import pandas as pd  # the excel extra; imported here so the PDF importers don't need it

    df = pd.read_excel(path, header=None, dtype=str).fillna("")
    hdr = next(i for i, r in df.iterrows() if {"Date", "Balance"} <= {c.strip() for c in r})
    cols = {c.strip(): j for j, c in enumerate(df.iloc[hdr]) if c.strip()}
    rows: list[dict] = []  # one dict per sheet row; wrapped details extend the previous narration before records freeze
    for _, r in df.iloc[hdr + 1 :].iterrows():
        d = _date(r.iloc[cols["Date"]])
        if d is None:
            if re.match(r"^\d+[/-]", r.iloc[cols["Date"]].strip()) or (
                not r.iloc[cols["Date"]].strip()
                and any(r.iloc[cols[c]].strip() for c in ("Debit", "Credit", "Balance"))
            ):
                raise ValueError("undated or malformed transaction")
            if not r.iloc[cols["Date"]].strip() and r.iloc[cols["Details"]].strip() and rows:
                rows[-1]["narration"] += " " + r.iloc[cols["Details"]].strip()  # wrapped details
                continue
            break  # footer / end of table
        if not r.iloc[cols["Balance"]].strip() or not any(r.iloc[cols[k]].strip() for k in ("Debit", "Credit")):
            raise ValueError("missing transaction amount or balance")
        debit, credit = _amt(r.iloc[cols["Debit"]]), _amt(r.iloc[cols["Credit"]])
        if debit and credit:
            raise ValueError("a row prints both a debit and a credit")
        ref = r.iloc[cols["Ref No/Cheque No"]].strip() if "Ref No/Cheque No" in cols else ""
        rows.append(
            {
                "date": d,
                "amount": credit - debit,
                "narration": re.sub(r"\s+", " ", r.iloc[cols["Details"]]).strip(),
                "balance_after": _balance(r.iloc[cols["Balance"]]),
                "ref": ref if ref not in ("", "-") else None,  # "-" = nothing printed (as in sbi_bank_pdf)
                "ref_kind": None,
            }
        )
    currency = (
        "INR"
        if any(re.search(r"₹|\bINR\b|\bRs\.", str(cell), re.IGNORECASE) for cell in df.iloc[: hdr + 1].values.flat)
        else None
    )
    txns = [
        Txn(
            currency=currency,
            direction=Direction.CREDIT if w["amount"] > 0 else Direction.DEBIT if w["amount"] < 0 else None,
            **w,
        )
        for w in rows
    ]
    expected = sum(1 for v in df.iloc[hdr + 1 :, cols["Date"]] if _date(v))
    if len(txns) != expected:  # an early stop still passes the balance chain, so count explicitly
        raise ValueError(f"parsed {len(txns)} rows but sheet has {expected} dated rows")
    opening = check_balance_chain(txns)
    summary = _summary(df)
    if summary:
        _check_summary(summary, txns, opening, Path(getattr(path, "name", path)).name)
    on, start, end = _header_dates(df, hdr)
    header = {"currency": currency, "statement_date": on, "period_start": start, "period_end": end}
    if summary:
        header |= {
            "opening_balance": summary["opening"],
            "closing_balance": summary["closing"],
            "credit_count": summary["cr_count"],
            "debit_count": summary["dr_count"],
            "total_credits": summary["credits"],
            "total_debits": summary["debits"],
        }
    _check_header(header, txns, Path(getattr(path, "name", path)).name)
    return Statement(**header), txns, _identity(df, hdr)


def _check_header(h, txns, name):
    """Printed header fields against the rows (document order is oldest first): period bounds every row's date, the
    opening balance is the first row's balance before it, the closing balance is the last row's balance."""
    if not txns:
        return
    if h["period_start"] and h["period_end"] and any(not h["period_start"] <= t.date <= h["period_end"] for t in txns):
        raise ValueError(f"{name}: a row's date falls outside the printed period (period regex or document)")
    first, last = txns[0], txns[-1]
    if h.get("opening_balance") is not None and h["opening_balance"] != first.balance_after - first.amount:
        raise ValueError(f"{name}: opening_balance is not the first row's balance before its amount")
    if h.get("closing_balance") is not None and h["closing_balance"] != last.balance_after:
        raise ValueError(f"{name}: closing_balance is not the last row's balance_after")


def parse(path):
    return _read(path)[1]


def statement(path):
    """Header: statement date, period and the Statement Summary row (brought forward, counts, totals, closing)."""
    return _read(path)[0]


def _balance(s):
    """'1,900.50CR' -> 1900.50; a 'DR' balance (overdrawn) is negative."""
    return -_amt(s) if str(s).strip().upper().endswith("DR") else _amt(s)


def _summary(df):
    """The "Statement Summary" footer: a header row (Brought Forward, Dr Count, Cr Count, Total Debits, Total Credits,
    Closing Balance) with its figures on the next row. None if the export has no summary."""
    at = next((i for i, r in df.iterrows() if any(c.strip().startswith("Total Debits") for c in r)), None)
    if at is None:
        return None
    if at + 1 >= len(df):
        raise ValueError("missing statement summary values")
    head = [c.strip() for c in df.iloc[at]]
    vals = dict(zip(head, df.iloc[at + 1], strict=True))  # both rows span the sheet's full width

    def pick(prefix):
        return next((v for k, v in vals.items() if k.startswith(prefix)), None)

    fields = {
        "opening": pick("Brought Forward"),
        "dr_count": pick("Dr Count"),
        "cr_count": pick("Cr Count"),
        "debits": pick("Total Debits"),
        "credits": pick("Total Credits"),
        "closing": pick("Closing Balance"),
    }
    if any(v is None or not str(v).strip() for v in fields.values()):
        raise ValueError("incomplete statement summary")
    return {
        "opening": _balance(fields["opening"]),
        "closing": _balance(fields["closing"]),
        "dr_count": int(_amt(fields["dr_count"])),
        "cr_count": int(_amt(fields["cr_count"])),
        "debits": _amt(fields["debits"]),
        "credits": _amt(fields["credits"]),
    }


def _check_summary(summary, txns, opening, name):
    """The rows against the statement's own summary: totals, row counts, and the balances at both ends (a dropped
    first or last row still chains, so the ends are checked against the printed figures)."""
    check_totals(txns, name, credits=summary["credits"], debits=summary["debits"])
    if sum(t.amount < 0 for t in txns) != summary["dr_count"]:
        raise ValueError(f"{name}: parsed debit rows don't match the statement's Dr Count")
    if sum(t.amount > 0 for t in txns) != summary["cr_count"]:
        raise ValueError(f"{name}: parsed credit rows don't match the statement's Cr Count")
    if txns and opening != summary["opening"]:
        raise ValueError(f"{name}: the opening balance doesn't match the statement's Brought Forward")
    if txns and txns[-1].balance_after != summary["closing"]:
        raise ValueError(f"{name}: the closing balance doesn't match the statement's Closing Balance")


def identity(path):
    return _read(path)[2]


def meta(path):
    return {}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from functools import partial

    from indian_finance_parsers._coverage import checked, sheet_table

    return checked(parse, path, partial(sheet_table, bank="sbi"), **options)
