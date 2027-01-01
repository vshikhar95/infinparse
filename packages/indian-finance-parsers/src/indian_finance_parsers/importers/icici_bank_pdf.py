"""ICICI savings account: the monthly e-statement PDF ('Statement_<yyyy>MTH<mm>_<digits>.pdf', emailed, password-protected).
Same Txn rows as the netbanking XLS (icici_bank.py); meta() is {} for the same reason. The table has a PARTICULARS
cell that wraps over several lines (an optional payee label line first, which the XLS lacks) with the date and amounts
centred vertically on the row; rows are cut at the horizontal rules, columns by the header's right edges.
Reconciles: B/F opening balance -> balance chain, and each page's printed 'Total:' (deposits, withdrawals, balance)."""

import itertools
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pdfplumber

from indian_finance_parsers.checks import check_balance_chain, check_totals
from indian_finance_parsers.models import Direction, Identity, Statement, Txn

DATE = re.compile(r"(\d\d)-(\d\d)-(\d{4})")
MONEY = re.compile(r"[\d,]+\.\d\d")
PAYEE_LABELLED = re.compile(r"(UPI/|NEFT-|IMPS-|RTGS-)")  # descriptions that the bank prints under a payee-name label
FULL = 8  # px: a line ending this close to the widest line was broken mid-token (no space), else at a space


def _money(s):
    return Decimal(s.replace(",", ""))


def _read_file(path):
    name = Path(getattr(path, "name", path)).name
    with pdfplumber.open(path) as pdf:
        return _read(pdf.pages, name)


def parse(path):
    return _read_file(path)[1]


def statement(path):
    return _read_file(path)[0]


def identity(path) -> Identity:
    """Labelled identity details printed above the table on page 0 (account number, customer id/CRN, PAN, mobile,
    email). Only labelled fields are supported. Name and address blocks need layout-specific evidence."""
    return _read_file(path)[2]


LABELLED = {  # field -> label regex, value regex (searched in the header text above the table)
    "account_number": (r"Account\s*(?:Number|No\.?)\s*:?", r"[\dX*]{6,}"),
    "customer_id": (r"(?:Customer\s*ID|CRN|Cust\.?\s*ID)\s*:?", r"\d{5,}"),
    "pan": (r"PAN\s*:?", r"[A-Z]{5}\d{4}[A-Z]|[A-Z*X]{5}\d{4}[A-Z]"),
    "phone": (r"(?:Mobile|Phone|Tel)(?:\s*(?:No\.?|Number))?\s*:?", r"\+?[\dX*]{8,}"),
    "email": (r"E-?mail(?:\s*(?:ID|Id|Address))?\s*:?", r"\S+@\S+"),
}


def labelled_identity(text) -> Identity:
    """Identity from header text by label ('Customer ID: 123'): the first value after each label, as printed."""
    got: dict[str, Any] = {f: m[1] for f, (lab, val) in LABELLED.items() if (m := re.search(rf"{lab}\s*({val})", text))}
    return Identity(**got)


def from_pages(pdf_pages, name):
    """Txns from pdfplumber-like pages (extract_words(), lines): split out so tests can feed synthetic words."""
    return _read(pdf_pages, name)[1]


def _read(pdf_pages, name):
    """(Statement header, Txns): the one extraction path; header comes from the B/F row and the per-page Total rows."""
    pages = [p for p in (_page(pg, name) for pg in pdf_pages) if p]
    first: list = next((pg.extract_words() for pg in pdf_pages if _page(pg, name)), [])
    hdr = next((w for w in first if w["text"] == "PARTICULARS"), None)
    ident = labelled_identity(
        " ".join(
            w["text"]
            for w in sorted(
                (w for w in first if hdr and w["top"] < hdr["top"] - 2), key=lambda w: (round(w["top"]), w["x0"])
            )
        )
    )
    if not pages:
        raise ValueError(f"{name}: no transaction table found")
    width = max((x1 for p in pages for r in p["rows"] for _, x1 in r.get("lines", [])), default=0)
    txns: list[Txn]
    txns, opening, credits, debits = [], None, Decimal(0), Decimal(0)
    for i, p in enumerate(pages):
        got: list[Txn] = []
        for r in p["rows"]:
            if r["bf"] is not None:
                if i or got:
                    raise ValueError(f"{name}: B/F row is not the first row")
                opening = r["bf"]
                continue
            amount = r["dep"] - r["wd"]
            merchant, narration = _join(r["lines"], width)
            got.append(
                Txn(
                    date=r["date"],
                    amount=amount,
                    currency="INR",
                    narration=narration,
                    merchant=merchant,
                    direction=Direction.CREDIT if amount > 0 else Direction.DEBIT if amount < 0 else None,
                    balance_after=r["bal"],
                )
            )
        check_totals(got, name, credits=p["total"][0], debits=p["total"][1])
        if (got[-1].balance_after if got else (txns[-1].balance_after if txns else opening)) != p["total"][2]:
            raise ValueError(f"{name}: page {i + 1} closing balance doesn't match the printed total")
        txns += got
        credits += p["total"][0]
        debits += p["total"][1]
    if opening is None:
        raise ValueError(f"{name}: B/F row not found")
    if txns and check_balance_chain(txns) != opening:
        raise ValueError(f"{name}: first row doesn't follow from the B/F balance")
    closing = txns[-1].balance_after if txns else opening
    return (
        Statement(
            currency="INR", opening_balance=opening, closing_balance=closing, total_credits=credits, total_debits=debits
        ),
        txns,
        ident,
    )


def meta(path):
    return {}


def _join(lines, width):
    """(payee, description): the payee label line (kept out of the description, returned as the payee), then the
    wrapped lines joined (a space where the bank broke at a word, none where a long token was cut at the cell edge)."""
    texts = [t for t, _ in lines]
    payee = None
    if len(lines) > 1 and PAYEE_LABELLED.match(texts[1]) and not PAYEE_LABELLED.match(texts[0]):
        payee, lines = texts[0], lines[1:]
    out = lines[0][0]
    for (_, x1), (t, _) in itertools.pairwise(lines):
        out += ("" if x1 >= width - FULL else " ") + t
    return payee, out


def _page(pg, name):
    words = pg.extract_words()
    hdr = next((w for w in words if w["text"] == "PARTICULARS"), None)
    if hdr is None:
        return None
    head = {w["text"]: w for w in words if abs(w["top"] - hdr["top"]) < 2}
    try:
        cols = {k: head[k]["x1"] for k in ("DEPOSITS", "WITHDRAWALS", "BALANCE")}
    except KeyError:
        raise ValueError(f"{name}: table header columns not found") from None
    left = hdr["x0"] - 3
    cuts = [max(w["bottom"] for w in head.values()) + 1] + sorted(
        line_text["top"]
        for line_text in pg.lines
        if abs(line_text["top"] - line_text["bottom"]) < 0.5
        and line_text["x0"] < 40
        and 60 < line_text["x1"] < 90
        and line_text["top"] > hdr["bottom"]
    )
    body = [w for w in words if w["top"] > hdr["bottom"]]
    rows = []
    for a, b in itertools.pairwise(cuts):
        rw = [w for w in body if a <= (w["top"] + w["bottom"]) / 2 < b]
        if rw:
            rows.append(_row(rw, cols, left, name))
    tot = next((w for w in body if w["text"] == "Total:"), None)
    if tot is None:
        raise ValueError(f"{name}: printed 'Total:' row not found")
    t = _amounts([w for w in body if abs(w["top"] - tot["top"]) < 3], cols, name)
    if set(t) != set(cols):
        raise ValueError(f"{name}: printed totals incomplete")
    return {"rows": rows, "total": (t["DEPOSITS"], t["WITHDRAWALS"], t["BALANCE"])}


def _amounts(ws, cols, name):
    out = {}
    for w in ws:
        if w["x0"] > left_of(cols) and MONEY.fullmatch(w["text"]):
            col = min(cols, key=lambda k: abs(cols[k] - w["x1"]))
            if col in out:
                raise ValueError(f"{name}: two amounts in one column")
            out[col] = _money(w["text"])
    return out


def left_of(cols):
    return cols["DEPOSITS"] - 60  # amounts start right of the PARTICULARS cell


def _row(rw, cols, left, name):
    right = left_of(cols)
    dates = [w for w in rw if w["x0"] < left - 60 and DATE.fullmatch(w["text"])]
    if len(dates) != 1:
        raise ValueError(f"{name}: a table row has no single date")
    amt = _amounts(rw, cols, name)
    if "BALANCE" not in amt:
        raise ValueError(f"{name}: a table row has no balance")
    if any(w["text"] == "B/F" for w in rw):
        return {"bf": amt["BALANCE"]}
    if ("DEPOSITS" in amt) == ("WITHDRAWALS" in amt):
        raise ValueError(f"{name}: a table row needs exactly one of deposit / withdrawal")
    lines: dict[int, list] = {}
    for w in sorted((w for w in rw if left <= w["x0"] < right), key=lambda w: (round(w["top"]), w["x0"])):
        lines.setdefault(round(w["top"]), []).append(w)
    match = DATE.fullmatch(dates[0]["text"])
    if not match:
        raise ValueError("invalid table date")
    d, m, y = map(int, match.groups())
    return {
        "bf": None,
        "date": date(y, m, d),
        "dep": amt.get("DEPOSITS", Decimal(0)),
        "wd": amt.get("WITHDRAWALS", Decimal(0)),
        "bal": amt["BALANCE"],
        "lines": [(" ".join(w["text"] for w in ws), ws[-1]["x1"]) for ws in lines.values()],
    }


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import statement_pdf

    opening = re.compile(r"\d{2}-\d{2}-\d{4}\s+B/F\s+[-\d,]+\.\d{2}")
    return statement_pdf(parse, path, opening_row=opening, **options)
