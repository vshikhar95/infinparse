"""Sovereign Gold Bond certificate. Report issue price and consideration separately."""

import re
from datetime import datetime
from decimal import Decimal

import pdfplumber

from indian_finance_parsers.models import Holding, Identity


def _d(s):
    return datetime.strptime(s.title(), "%d-%b-%Y").date()


def _nominees(text):
    """Names under "Nominee Details" (rows: serial, then the name), as a tuple; () if the section or its rows are absent.
    The column header (the line holding "Nominee Name") is skipped; words it lists after "Nominee Name" are further
    one-word columns (relationship, share), so as many trailing words are dropped from each row."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == "Nominee Details"), None)
    if start is None:
        return ()
    rest, extra = lines[start + 1 :], 0
    if rest and "Nominee Name" in rest[0]:
        extra = len(rest[0].split("Nominee Name", 1)[1].split())
        rest = rest[1:]
    names = []
    for ln in rest:
        m = re.fullmatch(r"\s*\d{1,2} (\S.*?)\s*", ln)
        if not m:
            break
        words = m[1].split()
        names.append(" ".join(words[:-extra] if extra and len(words) > extra else words))
    return tuple(names)


def holding_from_text(text) -> Holding:
    isin = re.search(r"Security Code (IN\w{10})(?: \d+)? - (SGB [\w-]+ SERIES \w+)", text)
    settled = re.search(r"Settlement Date (\d\d-[A-Z]{3}-\d{4})", text)
    units = re.search(r"Number of Units (\d+) Issue Price ([\d.]+)", text)
    matures = re.search(r"Maturity Date (\d\d-[A-Z]{3}-\d{4})", text)
    if not (isin and settled and units and matures):
        raise ValueError("not an RBI SGB certificate (missing security code, dates or units)")
    grams, price = Decimal(units[1]), Decimal(units[2])
    paid = re.search(
        r"Consideration Amount\s*[`₹]?\s*([\d,]+\.\d\d)", text
    )  # what was paid, as the certificate states it
    return Holding(
        as_of=_d(settled[1]),
        source="sgb",
        account=None,
        kind="sovereign_gold_bond",
        name=isin[2],
        isin=isin[1],
        units=grams,
        price=price,
        value=None,
        matures=_d(matures[1]),
        acquired=_d(settled[1]),
        nominees=_nominees(text),
        cost=Decimal(paid[1].replace(",", "")) if paid else None,
    )


def identity_from_text(text) -> Identity:
    inv = re.search(r"Investor ID (\S+) - (\S.*?)\s*$", text, re.MULTILINE)
    bank = re.search(r"Bank Account Number (\d+)", text)
    return Identity(
        customer_id=inv[1] if inv else None,
        holder_name=inv[2] if inv else None,
        account_number=bank[1] if bank else None,
    )


def _text(path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def parse(path) -> list[Holding]:
    return [holding_from_text(_text(path))]


def identity(path) -> Identity:
    return identity_from_text(_text(path))


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import checked, pdf_pages

    return checked(parse, path, pdf_pages, **options)
