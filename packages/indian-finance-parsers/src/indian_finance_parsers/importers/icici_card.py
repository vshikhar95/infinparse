"""ICICI credit cards: 'CreditCardStatement*.CSV' export. Two known variants share one header:
dd/mm/yyyy + 'CR' sign column, and dd-Mon-yy + signed amounts. Add-on cards appear as sections; one account."""

import csv
import re
from datetime import datetime
from decimal import Decimal

from indian_finance_parsers.models import Direction, Identity, Statement, Txn

DATE = re.compile(r"\d\d[/-](\d\d|[A-Za-z]{3})[/-]\d{2,4}$")
CARD = re.compile(r"\d{4}[\sX]+\d{3,4}$")  # section line, already masked by ICICI: "4111 XXXX XXXX 111"


LAST4 = re.compile(r"\d{3,4}$")


def _date(s):
    for fmt in ("%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError("unreadable transaction date")


def _read(path):
    txns, card = [], ""
    currency = None
    printed = None
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line, row in enumerate(csv.reader(f, strict=True), 1):
            if row and CARD.match(row[0].strip()) and not any(c.strip() for c in row[1:]):
                card = re.sub(r"\s+", " ", row[0].strip())
                continue
            if not row:
                continue
            first = row[0].strip()
            if first.lower().rstrip(":") == "statement date":
                printed = _date(row[1].strip())
                continue
            if first.lower() == "transaction date":
                if len(row) != 7 or "ser" not in row[1].lower() or "amount" not in row[5].lower():
                    raise ValueError("unrecognised ICICI column layout")
                if re.search(r"Rs|INR|₹", row[5], re.IGNORECASE):
                    currency = "INR"
                continue
            if not DATE.match(first):
                if re.match(r"^\d+[/-]", first) or any(c.strip() for c in row[3:]):
                    raise ValueError(f"unrecognised transaction at row {line}")
                continue
            if len(row) == 7 and row[6].strip().upper() not in ("", "CR", "DR"):
                raise ValueError(f"invalid direction at row {line}")
            if len(row) != 7:
                raise ValueError(f"transaction line with {len(row)} fields, expected 7")
            amt = Decimal(row[5].replace(",", "").strip())  # + = charge, - = payment/refund
            if row[6].strip().upper() == "CR":
                amt = -abs(amt)
            fx = Decimal(row[4].replace(",", "").strip()) if row[4].strip() else None
            serial = row[1].strip() or None
            txns.append(
                Txn(
                    date=_date(row[0].strip()),
                    amount=-amt,
                    currency=currency,
                    direction=Direction.CREDIT if amt < 0 else Direction.DEBIT if amt > 0 else None,
                    narration=row[2].strip(),
                    serial_no=serial,
                    reward_points=int(row[3].strip()) if row[3].strip() else None,
                    fx_amount=fx,
                    card_last4=m.group() if (m := LAST4.search(card)) else None,
                    card_bin4=card[:4] or None,
                    card_mask=card or None,
                )
            )
    if not txns:
        raise ValueError("no recognised card transactions")
    return Statement(currency=currency, statement_date=printed), sorted(txns, key=lambda t: t.date)


def parse(path):
    return _read(path)[1]


def statement(path):
    return _read(path)[0]


def meta(path):
    """Last 4 of the statement's 'Accountno:' (an account number ICICI prints for the card, not the card number)."""
    with open(path, encoding="utf-8-sig") as f:
        first = next(csv.reader(f))
    if not first or first[0].strip().lower().replace(" ", "").rstrip(".:") != "accountno":
        return {}
    digits = re.sub(r"\D", "", first[1] if len(first) > 1 else "")
    return {"acct4": digits[-4:]}


def identity(path) -> Identity:
    """Header rows 'Accountno:', 'Customer Name:', 'Address:' (one line) and the first card section line, as printed."""
    got, card = {}, None
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.reader(f, strict=True):
            cell = row[0].strip() if row else ""
            if DATE.match(cell):
                break
            if CARD.match(cell):
                card = card or re.sub(r"\s+", " ", cell)
            elif cell.endswith(":") and len(row) > 1 and row[1].strip():
                got[cell.rstrip(":").replace(" ", "").lower()] = row[1].strip()
    return Identity(
        holder_name=got.get("customername"),
        address=(got["address"],) if "address" in got else (),
        account_number=got.get("accountno"),
        card_number=card,
    )


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import card_csv, checked

    return checked(parse, path, card_csv, **options)
