"""SBI savings account: the emailed 'E-account statement' PDF (password-protected; sender the issuer).
Transaction table: 'Date | Transaction Reference | Ref.No./Chq.No. | Credit | Debit | Balance', dd-mm-yy, oldest first.
A long reference wraps onto a line above its dated line. The table opens with 'Balance on dd-mm-yy: <opening>' and ends
with 'Your Closing Balance on dd-mm-yy: <closing>'; both are checked, with the running balance chain.
Descriptions are the reference text only: the netbanking XLSX (sbi_bank.py) prefixes 'WDL TFR '/'DEP TFR ' and appends
branch text, so a caller loading both should dedupe on date + amount, not description. meta() is {} like the XLSX."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers.checks import check_balance_chain
from indian_finance_parsers.models import Direction, Identity, Statement, Txn

D1 = Decimal("0.01")
AMT = r"[\d,]+(?:\.\d+)?"
ROW = re.compile(rf"^(\d\d-\d\d-\d\d)\s+(?:(.*?)\s+)?(\S+) ({AMT}) ({AMT}) ({AMT})$")
OPENING = re.compile(rf"\bon (\d\d-\d\d-\d\d): ({AMT}) null")
CLOSING = re.compile(rf"Closing Balance on \d\d-\d\d-\d\d: ({AMT})")
HEADER = re.compile(r"^Date\s+Transaction Reference")
NOISE = re.compile(r"^INVESTMENTS$|Customer Care|\d of \d+$|^\*")


def _d(s):
    return Decimal(s.replace(",", ""))


def _read_file(path):
    with pdfplumber.open(path) as pdf:
        lines = [[ln.strip() for ln in (p.extract_text() or "").splitlines()] for p in pdf.pages]
    return _read(lines, Path(getattr(path, "name", path)).name)


def parse(path):
    return _read_file(path)[1]


def statement(path):
    return _read_file(path)[0]


def identity(path) -> Identity:
    """The account header above the table: 'Account Name :', 'Address :' (continuation lines until the next label),
    'Account Number :', 'CIF No. :' (customer_id), and PAN / mobile / e-mail when labelled. Check the printed labels before enabling owner validation."""
    return _read_file(path)[2]


LABEL = re.compile(r"^([A-Za-z][A-Za-z .\-/]{1,30}?)\s*:\s*(.*)$")


def header_identity(lines) -> Identity:
    """Identity from the first page's text lines above the table (before 'Date Transaction Reference'/the opening line)."""
    head = []
    for ln in lines:
        if HEADER.match(ln) or OPENING.search(ln):
            break
        head.append(ln)
    got, addr, last = {}, [], None
    for ln in head:
        m = LABEL.match(ln)
        if m:
            last = re.sub(r"[^a-z]", "", m[1].lower())
            if last == "address":
                addr = [m[2]] if m[2] else []
            elif m[2] and last not in got:
                got[last] = m[2].strip()
        elif last == "address" and ln:
            addr.append(ln)

    def first(*keys):
        return next((got[k] for k in keys if k in got), None)

    return Identity(
        holder_name=first("accountname", "customername", "name"),
        address=tuple(a for a in addr if a),
        account_number=first("accountnumber", "accountno"),
        customer_id=first("cifno", "cif", "customerid", "crn"),
        pan=first("pan"),
        phone=first("mobile", "mobileno", "phone"),
        email=first("email", "emailid"),
    )


def rows_from_pages(pages, name="statement"):
    """Txns from the text lines of each page; checked against the printed opening and closing balances."""
    return _read(pages, name)[1]


def _read(pages, name):
    """(Statement header, Txns): the one extraction path. period_start/end stay None: 'Balance on <date>' is not
    stated to be a period bound."""
    pending: list[str]
    txns, opening, closing, pending, in_table = [], None, None, [], False
    ident = header_identity(pages[0]) if pages else Identity()
    for lines in pages:
        pending, in_table = (
            [],
            False,
        )  # a wrapped reference never crosses a page break; each page re-opens at its header
        for line in lines:
            if m := OPENING.search(line):
                opening, in_table = _d(m[2]), True
            elif m := CLOSING.search(line):
                closing, in_table = _d(m[1]), False
            elif HEADER.match(line):
                in_table = True
            elif not in_table or not line or NOISE.search(line):
                continue
            elif m := ROW.match(line):
                credit, debit = _d(m[4]), _d(m[5])
                desc = " ".join(pending + ([m[2]] if m[2] else []))
                amount = credit - debit
                txns.append(
                    Txn(
                        date=datetime.strptime(m[1], "%d-%m-%y").date(),
                        amount=amount,
                        currency="INR",
                        narration=re.sub(r"\s+", " ", desc).strip(),
                        balance_after=_d(m[6]),
                        direction=Direction.CREDIT if amount > 0 else Direction.DEBIT if amount < 0 else None,
                        ref=None if m[3] == "-" else m[3],
                    )
                )
                pending = []
            else:
                pending.append(line)
    if opening is None or closing is None:
        raise ValueError(f"{name}: no opening or closing balance printed")
    if not txns:
        if opening != closing:
            raise ValueError(f"{name}: no rows but the opening and closing balances differ")
        return Statement(currency="INR", opening_balance=opening, closing_balance=closing), txns, ident
    if (
        abs(check_balance_chain(txns) - opening) > D1
    ):  # SBI's printed opening has been 1 paisa off the chain (the DB's XLSX balance agrees with the chain)
        raise ValueError(f"{name}: the opening balance doesn't match the first row")
    if txns[-1].balance_after != closing:
        raise ValueError(f"{name}: the closing balance doesn't match the last row")
    return Statement(currency="INR", opening_balance=opening, closing_balance=closing), txns, ident


def meta(path):
    return {}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import statement_pdf

    return statement_pdf(parse, path, **options)
