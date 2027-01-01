"""SBI Card: 'Transaction_history.pdf' from the SBI Card site (covers up to 2 years back from download).
Columns sit at fixed x positions (Date | Description | Type | Amount). Wrapped descriptions spill above and below
their row, so words are assigned to the nearest dated row by position, not by text order."""

import re
import statistics
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers.models import Direction, FxMemo, Identity, Statement, Txn

DATE = re.compile(r"\d\d/\d\d/\d{4}$")
AMOUNT = re.compile(r"[\d,]+\.\d\d$")
PERIOD = re.compile(r"(\d\d-[A-Za-z]{3}-\d{4}) to (\d\d-[A-Za-z]{3}-\d{4})")
CARD_LINE = re.compile(r"My Card\s+(?:[X*]{4}[\s-]+){3}(\d{4})")  # header: "My Card XXXX-XXXX-XXXX-<last4>"
DESC_X, TYPE_X, AMOUNT_X = 100, 365, 460  # column left edges (points)
MEMO = re.compile(r"(\d\d/\d\d/\d\d) ([\d,]+\.\d\d) ([A-Z]{3})$")  # memo description: "mm/dd/yy <foreign amount> <CCY>"
# link_memos is a recommendation (the loader decides): INR-per-foreign-unit bands, then a median tie-break.
RATE_BAND = {"USD": (75, 100), "EUR": (80, 110)}
MEDIAN_DAYS = 45  # local median rate: same currency, within this many days
MEDIAN_TOL = Decimal("0.04")  # an ambiguous memo's candidate must sit within 4% of that median
MAX_GAP = 40  # a wrapped fragment further than this from any row is page furniture, not data


def _read(path):
    """(Statement, Txns, FxMemos, Identity): the one extraction path behind parse(), statement(), memos() and identity()."""
    txns, found = [], []  # found: FxMemo field dicts in reading order
    row = 0
    with pdfplumber.open(path) as pdf:
        head = pdf.pages[0].extract_text() or ""
        card = CARD_LINE.search(head)
        ident = identity_from_words(pdf.pages[0].extract_words(), card and card[0].removeprefix("My Card"))
        for n, page in enumerate(pdf.pages, 1):
            try:
                t, m, row = _page(page.extract_words(), card and card[1], n, row)
            except ValueError as e:
                raise ValueError(f"{Path(path).name}: {e}") from None
            txns += t
            found += m
    period = PERIOD.search(head)

    def day(text, fmt):
        return datetime.strptime(text, fmt).date()

    stmt = Statement(
        currency="INR",
        # the "dd Mon yyyy" line atop page 1 has no label (download date): not a statement date
        period_start=day(period[1], "%d-%b-%Y") if period else None,
        period_end=day(period[2], "%d-%b-%Y") if period else None,
    )
    txns = sorted(txns, key=lambda t: t.date)  # history is newest-first
    memos = [
        FxMemo(
            candidates=tuple(i for i, t in enumerate(txns) if t.date == m["date"] and t.direction == Direction.DEBIT),
            **m,
        )
        for m in found
    ]
    return stmt, txns, memos, ident


def parse(path):
    return _read(path)[1]


def memos(path) -> list[FxMemo]:
    """The fx memo lines, in reading order; `candidates` index into parse(path)."""
    return _read(path)[2]


def identity(path) -> Identity:
    """The history's header: holder name, email, mobile (masked as printed) and 'My Card' number (masked). The page
    prints no address, PAN or customer id."""
    return _read(path)[3]


def identity_from_words(words, card_text=None) -> Identity:
    """Left column of page 0 above the first table: a date line, the name line, 'Email:' (value on the next line),
    'Mobile:' (value on the same line)."""
    left = [w for w in words if w["x0"] < 200 and w["top"] < 150]
    lines: list[list[str]] = []
    last = None
    for w in sorted(left, key=lambda w: (w["top"], w["x0"])):
        if last is None or abs(w["top"] - last) >= 3:
            lines.append([])
        lines[-1].append(w["text"])
        last = w["top"]

    def value(label):
        return next(
            (
                ln[1] if len(ln) > 1 else (lines[i + 1][0] if i + 1 < len(lines) else None)
                for i, ln in enumerate(lines)
                if ln[0] == label
            ),
            None,
        )

    name = " ".join(lines[1]) if len(lines) > 1 and lines[1][0] not in ("Email:", "Mobile:") else None
    return Identity(
        holder_name=name,
        email=value("Email:"),
        phone=value("Mobile:"),
        card_number=card_text and re.sub(r"\s+", " ", card_text).strip() or None,
    )


def statement(path) -> Statement:
    """Header: the history prints a statement date and the period; no totals."""
    return _read(path)[0]


def rows_from_words(words, card_last4=None):
    """Txns from one page's words ({"text","x0","top"}); nearest dated row owns each fragment."""
    return _page(words, card_last4)[0]


def _page(words, card_last4=None, page=1, row=0):
    """(Txns, memo field dicts, next row number) for one page."""
    txns: list[Txn] = []
    found: list[dict] = []
    header = next((w["top"] for w in words if w["text"] == "Description"), -1)
    anchors = [w for w in words if w["x0"] < DESC_X and DATE.match(w["text"]) and w["top"] > header]
    if not anchors:
        return txns, found, row
    rows = {id(a): {"date": a["text"], "desc": [], "type": [], "amt": []} for a in anchors}
    for w in words:
        if w["top"] <= header + 5 or w in anchors or w["x0"] < DESC_X:
            continue
        a = min(anchors, key=lambda a: abs(a["top"] - w["top"]))
        if abs(a["top"] - w["top"]) > MAX_GAP:
            continue
        col = "amt" if w["x0"] >= AMOUNT_X else "type" if w["x0"] >= TYPE_X else "desc"
        if col == "amt" and not AMOUNT.match(w["text"]):
            continue  # wrapped column header "Amount (Rs.)"
        rows[id(a)][col].append(w)
    for a in anchors:
        row += 1
        r = rows[id(a)]
        if not r["amt"]:
            raise ValueError("missing card row amount")
        amount = Decimal("".join(w["text"] for w in r["amt"]).replace(",", ""))
        kind = " ".join(w["text"] for w in r["type"])
        if amount == 0:
            # Memo rows (0.00) are not attached to a row here: on the real history their page order does not put
            # them next to the row they annotate. They come out as FxMemo records; link_memos recommends a parent.
            desc = " ".join(w["text"] for w in sorted(r["desc"], key=lambda w: (round(w["top"]), w["x0"])))
            m = MEMO.search(desc)
            if not m:
                found.append(
                    {
                        "date": datetime.strptime(a["text"], "%d/%m/%Y").date(),
                        "narration": desc,
                        "fx_amount": None,
                        "fx_currency": None,
                        "printed_date": None,
                        "page": page,
                        "row": row,
                    }
                )
                continue
            try:
                printed = datetime.strptime(m[1], "%m/%d/%y").date()
            except ValueError:
                raise ValueError("memo row: printed date is not mm/dd/yy") from None
            found.append(
                {
                    "date": datetime.strptime(a["text"], "%d/%m/%Y").date(),
                    "fx_amount": Decimal(m[2].replace(",", "")),
                    "narration": desc,
                    "fx_currency": m[3],
                    "printed_date": printed,
                    "page": page,
                    "row": row,
                }
            )
            continue
        if kind not in ("Debit", "Credit"):
            raise ValueError("unexpected type (expected Debit or Credit)")
        desc = " ".join(w["text"] for w in sorted(r["desc"], key=lambda w: (round(w["top"]), w["x0"])))
        txns.append(
            Txn(
                date=datetime.strptime(a["text"], "%d/%m/%Y").date(),
                currency="INR",
                narration=desc,
                amount=-amount if kind == "Debit" else amount,
                direction=Direction.DEBIT if kind == "Debit" else Direction.CREDIT,
                card_last4=card_last4,
            )
        )
    return txns, found, row


def link_memos(rows, memos):
    """Recommend a parent row per memo: ({memo index: row index} confident links, [ambiguous or unlinked memo indexes]).
    Pass 1: same-date Debit candidates with INR per foreign unit inside RATE_BAND. Pass 2: if several remain, keep those
    within MEDIAN_TOL of the local median rate of the pass-1 unique links. One-to-one: a row wanted by two memos links neither."""

    def rate(m, i):
        return -rows[i].amount / m.fx_amount

    def band(m):
        return [
            i
            for i in m.candidates
            if m.fx_currency in RATE_BAND and RATE_BAND[m.fx_currency][0] <= rate(m, i) <= RATE_BAND[m.fx_currency][1]
        ]

    pass1 = [band(m) if m.fx_amount and m.fx_currency else [] for m in memos]
    uniq = {k: c[0] for k, c in enumerate(pass1) if len(c) == 1}
    pick = dict(uniq)
    for k, c in enumerate(pass1):
        if len(c) < 2:
            continue
        near = [
            rate(memos[j], i)
            for j, i in uniq.items()
            if j != k
            and memos[j].fx_currency == memos[k].fx_currency
            and abs((memos[j].date - memos[k].date).days) <= MEDIAN_DAYS
        ]
        if near:
            med = statistics.median(near)
            c = [i for i in c if abs(rate(memos[k], i) / med - 1) <= MEDIAN_TOL]
            if len(c) == 1:
                pick[k] = c[0]
    taken: dict[int, list[int]] = {}
    for k, i in pick.items():
        taken.setdefault(i, []).append(k)
    links = {k: i for k, i in pick.items() if len(taken[i]) == 1}
    return links, [k for k in range(len(memos)) if k not in links]


def meta(path):
    """The card's last 4 as printed in the header (not part of the account key: sources.toml has no placeholder)."""
    with pdfplumber.open(path) as pdf:
        m = CARD_LINE.search(pdf.pages[0].extract_text() or "")
    return {"last4": m[1]} if m else {}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import statement_pdf

    memos_seen = 0

    def read(source):
        nonlocal memos_seen
        _, transactions, notes, _ = _read(source)
        memos_seen = len(notes)
        return transactions

    return statement_pdf(read, path, memo_count=lambda: memos_seen, **options)
