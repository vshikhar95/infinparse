"""Shriram Finance FD receipts (deposit advice PDFs; some password-protected) -> one Deposit per receipt, as it states
it. Whether the deposit has matured, what it is worth today, and the snapshot row built from it are the loader's.
identity() reads the depositor block: name, customer id, PAN, the address lines under the name (all-capitals lines up to the
"- <pincode>" line), mobile, e-mail and the "Bank A/c Number". "Renewal Details" is renewed_from ("-" = None). Optional labelled maturity and depositor fields are captured when present."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers._words import read
from indian_finance_parsers.checks import check_deposit
from indian_finance_parsers.models import Deposit, Identity

D8 = r"(\d\d-\d\d-\d{4})"


def _d(s):
    return datetime.strptime(s, "%d-%m-%Y").date()


def _label(text, label):
    match = re.search(rf"^(?:{label})[ \t]*:[ \t]*(.+)$", text, re.MULTILINE | re.IGNORECASE)
    return match[1].strip() or None if match else None


def deposit_from_text(text, name="receipt") -> Deposit:
    """The receipt's terms as printed. Raises ValueError (naming `name` and the field) if they contradict each other."""
    no = re.search(r"Deposit No\. ([A-Z]+-\d+)", text)
    row = re.search(
        D8 + r" (\d+) \*?(\d[\d,]*\.\d\d) " + D8, text
    )  # deposit date, months, maturity amount, maturity date
    amount = re.search(r"Deposit Amount : ₹?(\d[\d,]*\.\d\d)", text)
    yld = re.search(r"Yield Rate ?: ?([\d.]{1,8}) % p\.a\.", text)
    rate = re.search(
        r"(?<![\d.])([\d.]{1,8}) % p\.a\.", text.replace(yld[0], "") if yld else text
    )  # the yield line is not the rate
    scheme = re.search(r"Deposit No\. \S+ Scheme (.+)", text)
    issuer = re.search(r"For ([A-Z][A-Z .&]*LIMITED)\b", text)
    payout = re.search(r"Interest Frequency ?: (.+)$", text, re.MULTILINE)  # "Interest Frequency : Payable on Maturity"
    renewal = re.search(r"Renewal Details ?: (\S+)", text)
    named = re.search(r"Nominee : (.+)", text)
    if not (no and row and amount):
        raise ValueError("not a Shriram FD receipt (missing deposit no, dates or amount)")
    if not scheme:
        raise ValueError("not a Shriram FD receipt (missing scheme or issuer)")
    s = scheme[1].strip()
    nominee = named[1].strip() if named else ""
    none = nominee.upper() in ("NA", "N.A.", "NIL", "-", "")
    d = Deposit(
        maturity_instructions=_label(text, "Maturity Instructions?"),
        branch=_label(text, "Bank Branch"),
        payout_ifsc=_label(text, "IFSC(?: Code)?"),
        guardian_name=_label(text, "Guardian Name"),
        deposit_no=no[1],
        issuer=issuer[1] if issuer else None,
        deposited=read(name, "deposit date", _d, row[1]),
        amount=read(name, "deposit amount", Decimal, amount[1].replace(",", "")),
        currency="INR",
        rate=read(name, "rate", Decimal, rate[1]) if rate else None,
        yield_rate=read(name, "yield rate", Decimal, yld[1]) if yld else None,
        tenure_months=int(row[2]),
        matures=read(name, "maturity date", _d, row[4]),
        maturity_amount=read(name, "maturity amount", Decimal, row[3].replace(",", "")),
        scheme=s,
        cumulative="cumulative" in s.lower() and not re.search(r"non[\s-]*cumulative", s.lower()),
        payout=payout[1].strip() if payout else None,
        nominees=() if none else (nominee,),
        nominee_present=None if not nominee else not none,  # NA = the receipt says none
        renewed_from=renewal[1] if renewal and renewal[1] != "-" else None,
    )
    check_deposit(d, name)
    return d


RIGHT_COLUMN_X = (
    295  # the receipt's right-hand column (loan/bank labels) starts at x=298; the depositor block is left of it
)


def identity_from_text(text, left=None) -> Identity:
    """The depositor block as printed. The address has no label: it is the all-capitals lines after the line that repeats the
    depositor's name, up to the one ending "- <pincode>". `left` is the page's left column alone (the right column's lines
    share y positions with the address and break the plain text); text is used when it is not given."""

    def one(pat):
        m = re.search(pat, text)
        return m[1] if m else None

    name = one(r"Name of Depositor ?: ?(.+?)(?: Date of |$)")
    lines = [ln.strip() for ln in (left or text).splitlines()]
    address = []
    if name and name in lines[1:]:
        for ln in lines[lines.index(name, 1) + 1 :]:
            if ln and ln == ln.upper() and re.search(r"[A-Z]", ln) and ":" not in ln:
                address.append(ln)
                if re.search(r"- ?\d{6}$", ln):
                    break
        else:
            address = []  # never reached a pincode line: not the address block
    dob = _label(text, "Date of Birth")
    return Identity(
        birth_date=read("identity", "birth date", _d, dob) if dob else None,
        senior_citizen=_label(text, "Senior Citizen"),
        residency=_label(text, "Residential Status|Residency Status"),
        holder_name=name,
        customer_id=one(r"Customer ID ?: ?(\S+)"),
        pan=one(r"\bPAN ([A-Z0-9]+)"),
        address=tuple(address),
        phone=one(r"Mobile No ?: ?(\+?[\d ]+\d)"),
        email=one(r"Email ?:? ?(\S+@\S+)"),
        account_number=one(r"Bank A/c Number ?: ?(\d+)"),
    )


def _text(path):
    with pdfplumber.open(path) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def _left_text(path):
    with pdfplumber.open(path) as pdf:
        return "\n".join(p.crop((0, 0, RIGHT_COLUMN_X, p.height)).extract_text() or "" for p in pdf.pages)


def parse(path) -> list[Deposit]:
    name = Path(getattr(path, "name", path)).name
    text = _text(path)
    try:
        return [deposit_from_text(text, name)]
    except ValueError as e:
        raise ValueError(e if str(e).startswith(name) else f"{name}: {e}") from None


def identity(path) -> Identity:
    return identity_from_text(_text(path), _left_text(path))


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import checked, pdf_pages

    return checked(parse, path, pdf_pages, **options)
