"""HDFC credit card statement PDF (the monthly emailed statement; password-protected).

Two layouts: 2024 ("dd/mm/yyyy hh:mm:ss  desc  [NeuCoins]  1,234.56[Cr]"; payments and refunds print no time:
"dd/mm/yyyy  desc  1,234.56Cr") and 2025+ ("dd/mm/yyyy| hh:mm  desc  [+] ₹ 1,234.56", '+' = credit). Rows are
rebuilt from word positions; the NeuCoins column is kept as reward_points and dropped from the narration by position. The rows must match the statement's summary
box (payments/credits and purchases/debits), so a dropped row rejects the file (see check_summary).
The annual "Year End Statement & Summary" is refused: its rows are the twelve monthly statements' rows again, worded
differently, so loading both would double-count."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

from indian_finance_parsers._words import below, label, read, right
from indian_finance_parsers.checks import check_card_summary, check_totals
from indian_finance_parsers.models import CardStatement, Direction, Identity, Txn

DATE = re.compile(r"(\d\d/\d\d/\d{4})\|?$")
TIME = re.compile(r"\d\d:\d\d(:\d\d)?$")
AMOUNT = re.compile(r"[\d,]+\.\d\d(Cr)?$")
BOX_AMOUNT = re.compile(r"[C₹`]?(\d[\d,]*\.\d\d)$")  # the 2025+ layout prints the ₹ sign as a "C" glyph


def _rows(page):
    lines: dict[int, list[dict]] = {}
    for w in page.extract_words():
        lines.setdefault(round(w["top"]), []).append(w)
    return [sorted(ws, key=lambda w: w["x0"]) for _, ws in sorted(lines.items())]


def _read(path):
    """(CardStatement, Txns, Identity): the one extraction path behind parse(), statement() and identity()."""
    txns = []
    with pdfplumber.open(path) as pdf:
        if "Year End Statement & Summary" in (pdf.pages[0].extract_text() or ""):
            raise ValueError(
                f"{Path(getattr(path, 'name', path)).name}: annual year-end summary, not a monthly statement; "
                "its rows are the monthly statements' rows, so it is not loaded"
            )
        for page in pdf.pages:
            coins_x = next((w["x0"] for w in page.extract_words() if w["text"].startswith("NeuCoins*")), None)
            txns += rows_from_words(_rows(page), coins_x)
        words = pdf.pages[0].extract_words()
    name = Path(getattr(path, "name", path)).name
    box = summary_from_words(words)
    if box is None:
        raise ValueError(f"{name}: statement summary box not found, so the rows can't be checked")
    check_summary(box, txns, name)
    return card_statement(words, name), sorted(txns, key=lambda t: t.date), identity_from_words(words)


def parse(path):
    return _read(path)[1]


def identity(path) -> Identity:
    """Who the statement is for, as printed on page 0: holder name, address lines, email, the card number (masked as
    printed), the alternate account number and (2025+ layout) the customer id. HDFC prints no PAN or phone here."""
    return _read(path)[2]


def _line(words, top):
    return " ".join(w["text"] for w in sorted((w for w in words if abs(w["top"] - top) < 3), key=lambda w: w["x0"]))


def identity_from_words(words) -> Identity:
    """Identity from page-0 words ({"text","x0","x1","top"}). Left column holds name, address, email; the right column
    holds the card and account numbers. 2024 layout labels the left column ('Name :', 'Address :'); 2025+ does not."""
    new = any(w["text"] == "PREVIOUS" for w in words)
    cut = 190 if new else 250
    left = [w for w in words if w["x0"] < cut and w["top"] < 170]
    tops: list[float] = []
    for t in sorted(w["top"] for w in left):  # one entry per text line (glyph tops of one line differ by a point)
        if not tops or t - tops[-1] >= 3:
            tops.append(t)

    def first(t):
        return min(
            (w for w in left if abs(w["top"] - t) < 3 and w["x0"] > 10), key=lambda w: w["x0"]
        )  # x0 ~ 0: a stray glyph

    mail = next((w for w in left if "@" in w["text"]), None)

    def right_of(*lab):
        return next(
            (
                (w, ws[i + len(lab) :])
                for ws in [sorted(words, key=lambda w: (round(w["top"]), w["x0"]))]
                for i, w in enumerate(ws)
                if [x["text"] for x in ws[i : i + len(lab)]] == list(lab)
            ),
            None,
        )

    def after(*lab):
        hit = right_of(*lab)
        if not hit:
            return None
        w, rest = hit
        return [x["text"] for x in rest if abs(x["top"] - w["top"]) < 3 and x["x0"] > w["x0"]]

    name = addr = None
    if new:
        anchor = next((w for w in words if w["text"] == "Credit" and w["top"] < 170 and w["x0"] >= cut), None)
        if anchor and mail:
            name = _line(left, anchor["top"])
            addr = [_line(left, t) for t in tops if anchor["top"] + 3 < t < mail["top"] - 3]
    else:
        lab = next((w for w in left if w["text"] == "Name"), None)
        if lab:
            name = " ".join(
                w["text"]
                for w in sorted(left, key=lambda w: w["x0"])
                if abs(w["top"] - lab["top"]) < 3 and w["x0"] > lab["x0"] + 20 and w["text"] != ":"
            )
        a = next((w for w in left if w["text"] == "Address"), None)
        if a:
            addr = []
            for t in [t for t in tops if t >= a["top"] - 2]:
                if first(t)["x0"] < 55 and t > a["top"] + 2:
                    break
                addr.append(
                    " ".join(
                        w["text"]
                        for w in sorted(left, key=lambda w: w["x0"])
                        if abs(w["top"] - t) < 3 and w["x0"] >= 55
                    )
                )
    card = after("Card", "No:") or after("Card", "No.") or after("Card", "No")
    acct = after("AAN", ":") or after("Account", "Number")
    cust = after("ID")

    def join(v):
        return " ".join(v) if v else None

    return Identity(
        holder_name=name or None,
        address=tuple(x for x in (addr or []) if x),
        email=mail["text"] if mail else None,
        card_number=join(card),
        account_number=acct[0] if acct else None,
        customer_id=cust[0] if cust and re.fullmatch(r"\d{6,}", cust[0]) else None,
    )


def statement(path) -> CardStatement:
    """The statement's header figures: dates, total and minimum due, the summary box, the limits and the NeuCoins
    summary where printed. Raises ValueError (file + field) if a figure the layout prints is missing or inconsistent."""
    return _read(path)[0]


def rows_from_words(rows, coins_x):
    """Txns from rows of {"text","x0"} words (left to right); coins_x = left edge of the NeuCoins column or None."""
    txns = []
    for n, r in enumerate(rows):
        m = DATE.match(r[0]["text"])
        timed = len(r) > 1 and bool(TIME.match(r[1]["text"]))  # payments in the 2024 layout print no time
        if not m or len(r) < (3 if timed else 2):
            continue
        amt_i = max((i for i, w in enumerate(r) if AMOUNT.match(w["text"])), default=None)
        if amt_i is None:
            continue
        raw = r[amt_i]["text"]
        if not timed and not raw.endswith("Cr"):
            continue  # untimed rows are payments/refunds; an untimed debit is the header's due-date line
        amount = Decimal(raw.removesuffix("Cr").replace(",", ""))
        clock = r[1]["text"] if timed else None
        body = r[2 if timed else 1 : amt_i]
        # a credit's '+' sits right before the ₹ glyph; a '+' in the NeuCoins column is points earned
        credit = raw.endswith("Cr") or any(
            body[i]["text"] == "+" and body[i + 1]["text"] in ("C", "₹") for i in range(len(body) - 1)
        )

        # drop the ₹ glyph, the '+' marker, and the NeuCoins column (by position) from the description
        def is_coin(w):
            return bool(coins_x and w["x0"] >= coins_x - 8 and re.fullmatch(r"[+-]?\d+", w["text"]))

        coins = [int(w["text"]) for w in body if is_coin(w)]  # sparse, unsigned as printed
        if len(coins) > 1:
            raise ValueError(f"row {n + 1}: more than one value in the NeuCoins column")
        body = [w for w in body if w["text"] not in ("+", "C", "₹", "`") and not is_coin(w)]
        if not body:  # a long description is printed on the lines above and below the dated line instead
            body = [
                w for k in (n - 1, n + 1) if 0 <= k < len(rows) and not DATE.match(rows[k][0]["text"]) for w in rows[k]
            ]
        # "EMI " before a merchant marks a charge as merely eligible for EMI conversion (statement legend); it is
        # still an ordinary charge, so the marker becomes emi_eligible. A lone "EMI" word is left alone.
        emi = len(body) > 1 and body[0]["text"] == "EMI"
        txns.append(
            Txn(
                date=datetime.strptime(m[1], "%d/%m/%Y").date(),
                amount=amount if credit else -amount,
                currency="INR",
                direction=Direction.CREDIT if credit else Direction.DEBIT,
                narration=" ".join(w["text"] for w in body[emi:]),
                time=datetime.strptime(clock, "%H:%M:%S" if clock.count(":") == 2 else "%H:%M").time()
                if clock
                else None,
                reward_points=coins[0] if coins else None,
                emi_eligible=True if emi else None,
            )
        )
    return txns


def summary_from_words(words):
    """The summary box's five figures, left to right: opening (previous) balance, payments/credits,
    purchases/debits, finance charges, total due. Read by position below the box's first label in either layout;
    None unless the figures add up (opening - credits + debits + charges = total, within ₹1)."""
    anchor = next((w for w in words if w["text"] in ("Opening", "PREVIOUS")), None)
    if anchor is None:
        return None
    figures = sorted(
        (w["x0"], m[1])
        for w in words
        if anchor["top"] < w["top"] <= anchor["top"] + 35 and (m := BOX_AMOUNT.match(w["text"]))
    )
    if len(figures) != 5:
        return None
    opening, credits, debits, charges, total = (Decimal(a.replace(",", "")) for _, a in figures)
    if abs(opening - credits + debits + charges - total) > 1:  # HDFC rounds the printed total (off by up to ₹1)
        return None
    return {"opening": opening, "credits": credits, "debits": debits, "charges": charges, "total": total}


NOTE = r"\(.*\)"  # "(Including Cash)" is printed between TOTAL CREDIT LIMIT and its figure
NEW_DATE = r"\d\d? [A-Za-z]{3}, \d{4}"
AMT = r"[C₹`]?\d[\d,]*(?:\.\d\d)?"
LABELS = {  # label words per figure: 2025+ layout, then 2024 layout
    True: {
        "credit_limit": ("TOTAL", "CREDIT", "LIMIT"),
        "available_credit": ("AVAILABLE", "CREDIT", "LIMIT"),
        "available_cash": ("AVAILABLE", "CASH", "LIMIT"),
        "minimum_due": ("MINIMUM", "DUE"),
    },
    False: {
        "credit_limit": ("Credit", "Limit"),
        "available_credit": ("Available", "Credit", "Limit"),
        "available_cash": ("Available", "Cash", "Limit"),
        "minimum_due": ("Minimum", "Amount", "Due"),
        "total_due": ("Total", "Dues"),
    },
}


def card_statement(words, name) -> CardStatement:
    """CardStatement from page-0 words ({"text","x0","x1","top"}), read by position relative to the printed labels.
    Only the 2025+ layout prints the billing period. Neither layout prints the cash limit itself (cash_limit is None),
    only the available cash. cash_advances, past_dues (an ageing table, not one figure) and the EMI-eligible count and
    total are not captured: no layout prints a single figure for them."""
    box = summary_from_words(words)
    if box is None:
        raise ValueError(f"{name}: statement summary box not found or doesn't add up")
    new = any(w["text"] == "PREVIOUS" for w in words)

    def need(field, v):
        if v is None:
            raise ValueError(f"{name}: {field} not found")
        return v

    def day(field, text, fmt):
        return read(name, field, lambda t: datetime.strptime(t, fmt).date(), need(field, text))

    fig = {
        field: read(
            name, field, Decimal, re.sub(r"[^\d.]", "", need(field, below(words, label(words, *lab), AMT, skip=NOTE)))
        )
        for field, lab in LABELS[new].items()
    }
    if new:
        statement = day("statement_date", right(words, label(words, "Statement", "Date"), NEW_DATE), "%d %b, %Y")
        period = need("period", right(words, label(words, "Billing", "Period"), f"{NEW_DATE} - {NEW_DATE}")).split(
            " - "
        )
        start, end = day("period", period[0], "%d %b, %Y"), day("period", period[1], "%d %b, %Y")
        due = day("due_date", below(words, label(words, "DUE", "DATE"), NEW_DATE), "%d %b, %Y")
        fig["total_due"] = box["total"]
    else:
        stated = next((m[1] for w in words if (m := re.fullmatch(r"Date:(\d\d/\d\d/\d{4})", w["text"]))), None)
        statement = day("statement_date", stated, "%d/%m/%Y")
        start = end = None
        due = day("due_date", below(words, label(words, "Payment", "Due", "Date"), r"\d\d/\d\d/\d{4}"), "%d/%m/%Y")
        if abs(fig["total_due"] - box["total"]) > 1:  # the header's Total Dues and the box's total are the same figure
            raise ValueError(f"{name}: total_due doesn't match the summary box's total")
    s = CardStatement(
        currency="INR",
        statement_date=statement,
        due_date=due,
        period_start=start,
        period_end=end,
        previous_balance=box["opening"],
        payments=box["credits"],
        purchases=box["debits"],
        finance_charges=box["charges"],
        **fig,
        **rewards(words, new, name),
    )
    check_card_summary(s, name)
    return s


def rewards(words, new, name):
    """The NeuCoins summary (Neu cards; the Swiggy card prints none): five figures on one line under the
    "Adjusted/Lapsed" heading. 2025+ order: closing, opening, earned, transferred, adjusted; 2024 order: opening,
    earned, transferred, adjusted, closing. Raises unless closing = opening + earned - transferred - adjusted."""
    lab = next((w for w in words if w["text"] == "Adjusted/Lapsed"), None)
    if lab is None:
        return {}
    lines: dict[int, list[dict]] = {}
    for w in words:
        if 0 < w["top"] - lab["top"] <= 40 and re.fullmatch(r"\d[\d,]*", w["text"]):
            lines.setdefault(round(w["top"]), []).append(w)
    row = next((sorted(ws, key=lambda w: w["x0"]) for _, ws in sorted(lines.items()) if len(ws) == 5), None)
    if row is None:
        raise ValueError(f"{name}: NeuCoins summary not found")
    v = [int(w["text"].replace(",", "")) for w in row]
    closing, opening, earned, transferred, adjusted = v if new else (v[4], *v[:4])
    if closing != opening + earned - transferred - adjusted:
        raise ValueError(f"{name}: NeuCoins summary doesn't add up")
    return {
        "rewards_opening": opening,
        "rewards_earned": earned,
        "rewards_transferred": transferred,
        "rewards_adjusted": adjusted,
        "rewards_closing": closing,
    }


def check_summary(summary, txns, name):
    """The rows against the box: credits = Payment/Credits; debits = Purchase/Debits, plus Finance Charges when those
    are printed as rows too."""
    check_totals(
        txns, name, credits=summary["credits"], debits=[summary["debits"], summary["debits"] + summary["charges"]]
    )


def meta(path):
    """First 4 card digits from the statement filename ('NNNNXXXXXXXXXXNN_DD-MM-YYYY.PDF'): which card this is."""
    m = re.search(r"(\d{4})X+\d\d_\d\d-\d\d-\d{4}", str(getattr(path, "name", path)))  # a path or a decrypted file
    return {"bin4": m[1] if m else ""}


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from indian_finance_parsers._coverage import statement_pdf

    return statement_pdf(parse, path, **options)
