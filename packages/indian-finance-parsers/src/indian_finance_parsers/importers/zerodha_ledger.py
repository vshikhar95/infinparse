"""Zerodha Console funds ledger CSV (ledger-<client id>-<period>.csv)."""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.checks import check_balance_chain
from indian_finance_parsers.models import Direction, Identity, Statement, Txn


def _dec(v) -> Decimal:
    return Decimal(str(v or 0).replace(",", "").strip() or 0)


def _read(path):
    """(Statement header, Txns): the one extraction path. Dated rows only are Txns. The Opening Balance row and, if
    present, the Closing Balance row become the Statement, checked against the rows; every row's balance must chain."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames or []
        if (
            not header
            or len(set(header)) != len(header)
            or set(header) - {"particulars", "posting_date", "cost_center", "voucher_type", "debit", "credit", "net_balance"}
        ):
            raise ValueError("unknown or duplicate CSV columns")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("invalid CSV row width")
    name = Path(path).name
    txns = []
    for r in rows:
        if not r["net_balance"] or None in r:
            raise ValueError("missing ledger balance or invalid row width")
        if not r["posting_date"]:
            if not (
                r is rows[0]
                and r["particulars"] == "Opening Balance"
                or r is rows[-1]
                and r["particulars"] == "Closing Balance"
            ):
                raise ValueError("undated ledger row")
            continue
        if not (r["credit"] or r["debit"]):
            raise ValueError("missing debit and credit")
        debit, credit = _dec(r["debit"]), _dec(r["credit"])
        if debit and credit:
            raise ValueError(f"{name}: a row prints both a debit and a credit")
        amount = credit - debit
        d = date.fromisoformat(r["posting_date"])
        txns.append(
            Txn(
                date=d,
                booking_date=d,
                amount=amount,
                currency=None,
                narration=r["particulars"],
                direction=Direction.CREDIT if amount > 0 else Direction.DEBIT if amount < 0 else None,
                balance_after=_dec(r["net_balance"]),
                voucher_type=(r.get("voucher_type") or "").strip() or None,
                cost_center=(r.get("cost_center") or "").strip()
                if (r.get("cost_center") or "").strip() not in ("", "--")
                else None,
            )
        )
    opening = _dec(rows[0]["net_balance"]) if rows and rows[0]["particulars"] == "Opening Balance" else None
    start = check_balance_chain(txns)  # raises if the rows don't chain among themselves
    if txns and opening is not None and start != opening:
        raise ValueError(f"{name}: rows don't chain from the Opening Balance row")
    last = txns[-1].balance_after if txns else opening
    closing = None
    if rows and rows[-1]["particulars"] == "Closing Balance":
        closing = _dec(rows[-1]["net_balance"])
        if closing != last:
            raise ValueError(f"{name}: Closing Balance row doesn't match the last row's balance")
    return Statement(currency=None, opening_balance=opening, closing_balance=closing), txns


def parse(path) -> list[Txn]:
    return _read(path)[1]


def statement(path) -> Statement:
    """Header from the Opening Balance and Closing Balance rows (None where a row is absent)."""
    return _read(path)[0]


def meta(path):
    return {}


def identity(path) -> Identity:
    """Filename hints are not printed identity."""
    return Identity()


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from functools import partial

    from indian_finance_parsers._coverage import broker_csv, checked

    return checked(parse, path, partial(broker_csv, ledger=True), **options)
