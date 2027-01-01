"""ICICI credit card statement PDF (the monthly emailed statement; password-protected).
Filenames name the card product: '<card>_<n>_Retail_<Product>_NORM.pdf'; meta() returns it as `product`.
Rows: 'dd/mm/yyyy <serial> <description> <reward points> <amount>[ CR]'; add-on cards appear as section lines.
The CSV export (icici_card.py) covers the same rows; leave ambiguous overlaps to the caller."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers._words import below, label, norm, read
from indian_finance_parsers.checks import check_card_summary, check_totals
from indian_finance_parsers.models import CardStatement, Direction, Identity, Txn

# date, ref, description, [reward points], [foreign amount [currency]], INR amount, [CR]
ROW = re.compile(
    r"^(\d\d/\d\d/\d{4}) (\d{8,}) (.*?)(?: (-?\d+))?(?: ([\d,]*\.\d+)(?: ([A-Z]{3}))?)? ([\d,]+\.\d\d)( CR)?$"
)
# A whole-number foreign amount is not split off by ROW: it stays in the narration (ids), ending "<points> <amount> <CCY>".
# "<n> EMI" ends other narrations and is not a currency.
INT_FX = re.compile(r"(?:^| )(-?\d+) (\d[\d,]*) (?!EMI$)([A-Z]{3})$")
CARD = re.compile(r"^\d{4}X{6,}\d{4}$")  # add-on card section line, masked by ICICI


def _read(path):
    """(page-0 words, whole text, Txns, STATEMENT SUMMARY figures or None, first card section line or None): the one
    extraction behind parse(), statement() and identity()."""
    with pdfplumber.open(path) as pdf:
        lines = [ln for page in pdf.pages for ln in _table_text(page).splitlines()]
        words = pdf.pages[0].extract_words()
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    figures = _figures(words)
    card = next((ln.strip() for ln in lines if CARD.match(ln.strip())), None)
    return words, text, rows_from_lines(lines), figures and [abs(v) for v in figures], card


def parse(path):
    _, _, rows, figures, _ = _read(path)
    if figures:
        check_summary(figures, rows)
    if not rows and not figures:
        raise ValueError("missing ICICI table and summary")
    return sorted(rows, key=lambda t: t.date)


def summary_figures(path):
    """The STATEMENT SUMMARY row (previous, purchases, cash advances, payments as positives), or None."""
    return _read(path)[3]


TITLE = {"MR", "MRS", "MS", "MISS", "DR", "MR.", "MRS.", "MS.", "DR.", "MX", "SHRI", "SMT"}


def identity(path) -> Identity:
    """Page 0's left block (name, then the address lines down to the line with the PIN code) and the first card number
    section line as printed. This statement prints no customer id, PAN, phone or holder email (the e-mail addresses
    on page 0 are the bank's own)."""
    words, _, _, _, card = _read(path)
    return identity_from_words(words, card)


def identity_from_words(words, card=None) -> Identity:
    left = [w for w in words if w["x0"] < 270 and 85 <= w["top"] < 180 and not re.fullmatch(r"\d+_\d+", w["text"])]
    lines: list[list[dict]] = []
    for w in sorted(left, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) < 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    texts = [[w["text"] for w in sorted(ln, key=lambda w: w["x0"])] for ln in lines]
    end = next((i for i, t in enumerate(texts) if any(re.fullmatch(r"\d{6}", x) for x in t)), len(texts) - 1)
    texts = texts[: end + 1]
    name = [x for x in (texts[0] if texts else []) if x not in TITLE]
    return Identity(holder_name=" ".join(name) or None, address=tuple(" ".join(t) for t in texts[1:]), card_number=card)


def rows_from_lines(lines):
    """Txns from table text lines; a card section line sets card_last4 of the rows after it (None before any)."""
    txns, last4, bin4, mask = [], None, None, None
    for line in lines:
        line = line.strip()
        if CARD.match(line):
            last4, bin4, mask = line[-4:], line[:4], line
            continue
        m = ROW.match(line)
        if not m:
            if re.match(r"^\d{1,4}[/-]\d{1,2}[/-]\d{2,4}\s+\d{8,}", line):
                raise ValueError("unrecognised card transaction row")
            continue
        amount = Decimal(m[7].replace(",", ""))
        credit = bool(m[8])
        desc, points = m[3].strip(), int(m[4]) if m[4] else None
        fx, ccy = (Decimal(m[5].replace(",", "")), m[6]) if m[5] else (None, None)
        if fx is None and (f := INT_FX.search(desc)):
            points, fx, ccy = int(f[1]), Decimal(f[2].replace(",", "")), f[3]
        txns.append(
            Txn(
                date=datetime.strptime(m[1], "%d/%m/%Y").date(),
                currency="INR",
                amount=amount if credit else -amount,
                direction=Direction.CREDIT if credit else Direction.DEBIT,
                narration=desc,
                serial_no=m[2],
                reward_points=points,
                fx_amount=fx,
                fx_currency=ccy,
                card_last4=last4,
                card_bin4=bin4,
                card_mask=mask,
            )
        )
    return txns


def _table_text(page):
    """Text of the transaction table only. Newer statements put a side panel (offers, EMI notes) next to the
    table, and plain extract_text() merges panel lines into rows at the same height; cropping to the area
    right of / below the 'Date SerNo.' header keeps rows intact. Pages without the header are read whole."""
    words = page.extract_words()
    hdr = next(
        (w for i, w in enumerate(words[:-1]) if w["text"] == "Date" and words[i + 1]["text"].startswith("SerNo")), None
    )
    if hdr is None:
        return page.extract_text() or ""
    return page.crop((max(hdr["x0"] - 3, 0), hdr["top"], page.width, page.height)).extract_text() or ""


def _summary(page):
    """The four STATEMENT SUMMARY figures as positive numbers (what the rows are checked against), or None."""
    vals = _figures(page.extract_words())
    return vals and [abs(v) for v in vals]


def _figures(words):
    """STATEMENT SUMMARY row: Previous Balance, Purchases/Charges, Cash Advances, Payments/Credits ('`1,234.56'),
    read left to right under the 'Previous' label. A figure followed by a separate 'CR' word is a credit balance
    and comes back negative. None if the layout isn't there."""
    lab = next((w for w in words if norm(w["text"]) == "Previous"), None)
    if lab is None:
        return None
    vals = sorted(
        (
            w
            for w in words
            if re.fullmatch(FIG, w["text"]) and 0 < w["top"] - lab["top"] < 30 and w["x0"] > lab["x0"] - 30
        ),
        key=lambda w: w["x0"],
    )
    if len(vals) != 4:
        return None
    return [
        (
            -1
            if any(c["text"] == "CR" and abs(c["top"] - w["top"]) < 3 and 0 <= c["x0"] - w["x1"] < 12 for c in words)
            else 1
        )
        * Decimal(w["text"].lstrip("`").replace(",", ""))
        for w in vals
    ]


def statement(path) -> CardStatement:
    """The statement's header figures: dates, total and minimum due, the summary row, the limits and the points earned
    where printed. Optional extra next to parse(); raises ValueError (file + field) if a figure is missing or the summary
    row doesn't add up to the total due. parse() checks the rows against the summary."""
    name = Path(getattr(path, "name", path)).name
    words, text, _, _, _ = _read(path)
    return card_statement(words, name, text)


MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DAY = rf"{MONTH} \d\d?, \d{{4}}"
PERIOD = re.compile(rf"Statement period\s*:\s*({DAY}) to ({DAY})")
FIG = r"`\d[\d,]*(?:\.\d\d)?"
MONEY = r"`\d[\d,]*\.\d\d(?: CR)?"


def _day(t):
    for f in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(t, f).date()
        except ValueError:
            pass
    raise ValueError


def card_statement(words, name, text="") -> CardStatement:
    """CardStatement from page-0 words ({"text","x0","x1","top"}) and the whole statement's text (for the period, which
    is optional). Cash advances go in `cash_advances`: ICICI prints no finance-charges figure. rewards_earned is the
    "Earned" column figure where the layout has one (Amazon, Platinum, some Rubyx); transferred is not captured: it
    is printed only as a heading without a figure. Previous balance and
    total due may be credit balances ('CR'), which come back negative; the summary row must give the total due:
    previous + purchases + cash advances - payments (within ₹1)."""
    row = _figures(words)
    if row is None:
        raise ValueError(f"{name}: statement summary row not found")

    def need(field, v):
        if v is None:
            raise ValueError(f"{name}: {field} not found")
        return v

    def money(field, *words_, pad=10):
        t = need(field, below(words, label(words, *words_), MONEY, pad=pad))
        return (-1 if t.endswith(" CR") else 1) * read(name, field, Decimal, re.sub(r"[^\d.]", "", t))

    total = money("total_due", "Total", "Amount", "due", pad=30)  # a trailing CR sits just past the label's width
    lab = label(words, "Credit", "Limit")
    limits = sorted(
        (
            w
            for w in words
            if lab and re.fullmatch(FIG, w["text"]) and 0 < w["top"] - lab["top"] <= 30 and w["x0"] > lab["x0"] - 30
        ),
        key=lambda w: w["x0"],
    )
    if len(limits) != 4:
        raise ValueError(f"{name}: credit limits not found")
    limit, avail, cash_limit, avail_cash = (
        read(name, "credit limits", Decimal, w["text"][1:].replace(",", "")) for w in limits
    )
    prev, purchases, cash_adv, payments = row
    if abs(prev + purchases + cash_adv - payments - total) > 1:
        raise ValueError(
            f"{name}: total_due doesn't follow from the summary row (previous + purchases + cash advances - payments)"
        )
    period = PERIOD.search(text)

    def day(field, t):
        return read(name, field, _day, need(field, t))

    earned = below(words, label(words, "Points", "Earned") or label(words, "Earned"), r"\d[\d,]*")
    s = CardStatement(
        currency="INR",
        statement_date=day("statement_date", below(words, label(words, "STATEMENT", "DATE"), DAY)),
        due_date=day("due_date", below(words, label(words, "PAYMENT", "DUE", "DATE"), DAY)),
        total_due=total,
        minimum_due=money("minimum_due", "Minimum", "Amount", "due", pad=30),
        previous_balance=prev,
        payments=payments,
        purchases=purchases,
        cash_advances=cash_adv,
        credit_limit=limit,
        available_credit=avail,
        cash_limit=cash_limit,
        available_cash=avail_cash,
        period_start=day("period", period[1]) if period else None,
        period_end=day("period", period[2]) if period else None,
        rewards_earned=int(earned.replace(",", "")) if earned else None,
    )
    check_card_summary(s, name)
    return s


MARKUP_SHARE = Decimal("0.05")


def check_summary(summary, txns, name="statement"):
    """Rows must add up to the statement's own Purchases+Cash and Payments/Credits totals. One exception: a foreign
    refund row prints the amount net of the forex markup (the footer says markup and GST are "included in the
    transaction amount displayed"), while the summary counts the gross refund in Payments/Credits and the markup in
    Purchases/Charges. Both sides are then short by the same amount; that is accepted only when it is at most 5% of
    the foreign-currency credit rows. This is a tolerance, not a reported fee."""
    _prev, purchases, cash, credits = summary
    try:
        check_totals(txns, name, credits=credits, debits=purchases + cash)
    except ValueError:
        gap = credits - sum(t.amount for t in txns if t.amount > 0)
        foreign = sum(t.amount for t in txns if t.amount > 0 and t.fx_currency)
        if not (
            0 < gap <= foreign * MARKUP_SHARE and purchases + cash + sum(t.amount for t in txns if t.amount < 0) == gap
        ):
            raise


def meta(path):
    m = re.search(r"_Retail_(\w+?)_", str(getattr(path, "name", path)))  # a path or a decrypted file
    return {"product": m[1] if m else "Unknown"}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import statement_pdf

    return statement_pdf(parse, path, **options)
