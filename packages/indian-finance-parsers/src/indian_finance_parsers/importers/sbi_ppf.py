"""SBI PPF: the YONO/netbanking transaction table, saved as a page whose table markup is escaped text.
Columns: Date | Description | Amount(₹) | Balance(₹), newest first. The amount's sign is only an icon, so each row's
sign comes from the balance change, and every row must chain.
Leave the first direction unknown without an opening balance. No date-based interest classification."""

import html
import itertools
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from indian_finance_parsers.models import Direction, Identity, Txn


def _cells(row):
    return [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in row.find_all("td")]


def _money(s):
    return Decimal(re.sub(r"[^\d.]", "", s))


def parse(path, *, opening_balance: Decimal | None = None) -> list[Txn]:
    """Oldest first, with balance_after. Without an opening balance, the oldest amount has unknown direction."""
    page = html.unescape(Path(path).read_text(encoding="utf-8"))
    table = [_cells(r) for r in BeautifulSoup(page, "html.parser").find_all("tr")]
    if any(c and re.match(r"^\d+[/-]", c[0]) and len(c) != 4 for c in table):
        raise ValueError("unexpected PPF transaction columns")
    cells = [c for c in table if len(c) == 4]
    raw = [(datetime.strptime(d, "%d/%m/%Y").date(), desc, _money(a), _money(b)) for d, desc, a, b in cells]
    if not raw:
        raise ValueError(f"{Path(path).name}: no PPF transaction rows found")
    raw.reverse()
    raw.sort(key=lambda t: t[0])  # oldest first, keeping same-day page order
    first_day, description, first_amount, balance = raw[0]
    signed_amount = None
    if opening_balance is not None:
        if abs(balance - opening_balance) != first_amount:
            raise ValueError("PPF opening balance mismatch")
        signed_amount = first_amount if balance >= opening_balance else -first_amount
    signed = [(first_day, description, signed_amount, balance)]
    for row, ((_, _, _, prev), (d, desc, amount, bal)) in enumerate(itertools.pairwise(raw), start=2):
        if abs(bal - prev) != amount:
            raise ValueError(f"{Path(path).name}: PPF balance doesn't chain at row {row} (oldest first)")
        signed.append((d, desc, amount if bal >= prev else -amount, bal))
    return [
        Txn(
            date=d,
            amount=a,
            unsigned_amount=first_amount if a is None else None,
            currency="INR" if "₹" in page else None,
            narration=desc,
            balance_after=b,
            direction=Direction.CREDIT if a and a > 0 else Direction.DEBIT if a and a < 0 else None,
        )
        for d, desc, a, b in signed
    ]


def identity(path) -> Identity:
    """The saved page holds only the transaction table: it prints no name, address or account number."""
    return Identity()


def meta(path):
    return {}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import checked, ppf_table

    return checked(parse, path, ppf_table, **options)
