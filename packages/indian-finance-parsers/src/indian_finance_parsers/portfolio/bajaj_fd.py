"""Bajaj Finance FD receipts (the "Fixed Deposit Receipt" PDF; page 2 is the receipt, page 1 the terms) -> one Deposit per
receipt, as it states it. Whether the deposit has matured, what it is worth today, and the snapshot row built from it are the
loader's. identity() reads the depositor block: name, customer id, PAN, mobile, e-mail, the address lines under "Address" (up to
the line ending in the pincode) and the "Bank Account Number". Also on the Deposit: the renewal count printed after
the deposit number ("FDR NO.: N*") is renewal_no, "Bank Name" / "IFSC Code" are payout_bank / payout_ifsc, "TDS Waiver Opted" is
tds_waiver (NA = None), "Type of Nominee" is nominee_type, "Guardian Name" is guardian_name (NA = None). Deliberately skipped: the
deposit amount in words, the empty "Nominee N :" slots."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers._words import read
from indian_finance_parsers.checks import check_deposit
from indian_finance_parsers.models import Deposit, Identity

D8 = r"(\d\d-\d\d-\d{4})"
AMT = r"(\d[\d,]*\.\d\d)"
# deposit date, scheme, "<months>M <days>D", maturity date, rate, deposit amount, interest amount, maturity amount
ROW = re.compile(rf"{D8} ([A-Za-z][\w -]*?) (\d+)M (\d+)D {D8} (\d+(?:\.\d+)?)% {AMT} {AMT} {AMT}")
LEFT_COLUMN_X = 340  # the right-hand column (PAN, mobile, e-mail) starts at x=349; the address lines are left of it


def _d(s):
    return datetime.strptime(s, "%d-%m-%Y").date()


def deposit_from_text(text, name="receipt") -> Deposit:
    """The receipt's terms as printed. Raises ValueError (naming `name` and the field) if they contradict each other:
    deposit amount + interest amount must equal the maturity amount (within 1 rupee), plus the checks.check_deposit ones."""
    no = re.search(r"DEPOSIT NUMBER: (\d+)", text)
    row = ROW.search(text)
    issuer = re.search(r"Bajaj Finance Limited", text)
    if not (issuer and no and row):
        raise ValueError("not a Bajaj Finance FD receipt (missing issuer, deposit number or the deposit row)")
    payout = re.search(r"Interest Payment Frequency ?: (\S+)", text)
    first = re.search(rf"First Interest Payout Date ?: {D8}", text)
    renewal = re.search(r"FDR NO\.? ?: ?(\d+)\*?", text)
    bank = re.search(r"Bank Name ?: (.+?)(?: Nomination Registered|$)", text, re.MULTILINE)
    ifsc = re.search(r"IFSC Code ?: ([A-Z0-9]+)", text)
    tds = re.search(r"TDS Waiver Opted ?: (\S+)", text)
    ntype = re.search(r"Type of Nominee ?: (\S+)", text)
    guardian = re.search(r"Guardian Name ?: (.+?)(?: Nominee \d|$)", text, re.MULTILINE)
    registered = re.search(r"Nomination Registered ?: (Yes|No)\b", text, re.IGNORECASE)
    nominees = tuple(
        n
        for n in (m.strip() for m in re.findall(r"Nominee \d+ ?:[ \t]*(.*)$", text, re.MULTILINE))
        if n and n.upper() not in ("NA", "N.A.", "NIL", "-")
    )
    amount, interest, maturity = (
        read(name, f, Decimal, row[i].replace(",", ""))
        for f, i in (("deposit amount", 7), ("interest amount", 8), ("maturity amount", 9))
    )
    if abs(amount + interest - maturity) > 1:
        raise ValueError(f"{name}: maturity_amount doesn't equal the deposit amount plus the interest amount")
    channel = re.search(r"^Channel *: *(.+)$", text, re.MULTILINE)
    rm = re.search(r"^RM Code *: *(\S+)", text, re.MULTILINE)
    d = Deposit(
        channel=channel[1].strip() if channel else None,
        manager_code=rm[1] if rm else None,
        deposit_no=no[1],
        issuer=issuer[0],
        deposited=read(name, "deposit date", _d, row[1]),
        amount=amount,
        currency="INR",
        rate=read(name, "rate", Decimal, row[6]),
        tenure_months=int(row[3]),
        tenure_days=int(row[4]),
        matures=read(name, "maturity date", _d, row[5]),
        maturity_amount=maturity,
        interest_amount=interest,
        scheme=row[2],
        cumulative="cumulative" in row[2].lower() and not re.search(r"non[\s-]*cumulative", row[2].lower()),
        payout=payout[1] if payout else None,
        first_interest_date=read(name, "first interest payout date", _d, first[1]) if first else None,
        nominees=nominees,
        nominee_present=registered[1].lower() == "yes" if registered else (True if nominees else None),
        nominee_type=ntype[1] if ntype else None,
        renewal_no=int(renewal[1]) if renewal else None,
        guardian_name=guardian[1].strip()
        if guardian and guardian[1].strip().upper() not in ("NA", "N.A.", "NIL", "-")
        else None,
        payout_bank=bank[1].strip() if bank else None,
        payout_ifsc=ifsc[1] if ifsc else None,
        tds_waiver={"yes": True, "no": False}.get(tds[1].lower()) if tds else None,
    )
    check_deposit(d, name)
    return d


def identity_from_text(text, left=None) -> Identity:
    """The depositor block as printed. `left` is the receipt page's left column alone: the address lines share y positions with
    the right column's e-mail, so the plain text glues them (text is used when `left` is not given)."""

    def one(pat):
        m = re.search(pat, text, re.MULTILINE)
        return m[1] if m else None

    address = []
    lines = [ln.strip() for ln in (left or "").splitlines()]
    start = next((i for i, ln in enumerate(lines) if ln.startswith("Address ")), None)
    if start is not None:
        for ln in [lines[start][len("Address ") :], *lines[start + 1 :]]:
            if ln and ln != ":":
                address.append(ln)
                if re.search(r"\d{6}$", ln):
                    break
        else:
            address = []  # never reached a pincode line: not the address block
    return Identity(
        holder_name=one(r"^Name ?: (.+?)(?: Mobile Number|$)"),
        customer_id=one(r"Customer ID ?: ?(\d+)"),
        pan=one(r"\bPAN ?: ?([A-Z0-9]+)"),
        address=tuple(address),
        phone=one(r"Mobile Number ?: ?(\d+)"),
        email=one(r"Email ID ?(\S+@\S+)"),
        account_number=one(r"Bank Account Number ?: ?(\d+)"),
    )


def _pages(path):
    with pdfplumber.open(path) as pdf:
        return [
            (p.extract_text() or "", p.crop((0, 0, LEFT_COLUMN_X, p.height)).extract_text() or "") for p in pdf.pages
        ]


def parse(path) -> list[Deposit]:
    name = Path(getattr(path, "name", path)).name
    try:
        return [deposit_from_text("\n".join(t for t, _ in _pages(path)), name)]
    except ValueError as e:
        raise ValueError(e if str(e).startswith(name) else f"{name}: {e}") from None


def identity(path) -> Identity:
    pages = _pages(path)
    return identity_from_text("\n".join(t for t, _ in pages), "\n".join(line_text for _, line_text in pages))


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import checked, pdf_pages

    return checked(parse, path, pdf_pages, **options)
