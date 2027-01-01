"""HDFC credit card transaction ALERT email (HTML body from the issuer; older hdfcbank.net/.com).

One email = one debit. Three templates, all matched on the flattened text:
  a) "Rs. 1.00 has been debited from your HDFC Bank Credit Card ending 1234 towards SHOP on 29 Sep, 2026 at 18:34:43."
  b) "...Credit Card ending in 1234. You made a transaction of Rs. 1.00 at SHOP on 16-06-2026 19:09:37.
     Authorization code: 123456." (the only one that prints an authorization code, kept as ref)
  c) "Rs.1.00 is debited from your HDFC Bank Credit Card ending 1234 towards SHOP on 02 Apr, 2026 at 12:43:52."
Amount is negative (spend); the time is `time`. An email that matches none is refused: it is not a debit alert."""

import re
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from indian_finance_parsers.models import Direction, Identity, Txn, TxnKind

AMT = r"Rs\.?\s*(?P<amt>[\d,]+(?:\.\d\d?)?)"
LAST4 = r"Credit Card ending(?: in)?\s*(?P<last4>\d{4})"
WHEN_A = r"(?P<d>\d\d? [A-Za-z]{3},? \d{4}) at (?P<t>\d\d:\d\d:\d\d)"
WHEN_B = r"(?P<d>\d\d-\d\d-\d{4}) (?P<t>\d\d:\d\d:\d\d)"
TEMPLATES = [
    re.compile(AMT + r" (?:has been|is) debited from your HDFC Bank " + LAST4 + r" towards (?P<m>.+?) on " + WHEN_A),
    re.compile(
        LAST4
        + r"\W+You made a transaction of "
        + AMT
        + r" at (?P<m>.+?) on "
        + WHEN_B
        + r"\W+(?:Authorization code:\s*(?P<ref>\w+))?"
    ),
]


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _text(path):
    p = _Text()
    p.feed(Path(path).read_text(encoding="utf-8"))
    return re.sub(r"\s+", " ", " ".join(p.parts))


def _match(path):
    text = _text(path)
    for rx in TEMPLATES:
        if m := rx.search(text):
            return m
    raise ValueError(
        f"{Path(path).name}: not an HDFC card debit alert (no known debit template matched), so it is not loaded"
    )


def _when(m):
    d = m["d"].replace(",", "")
    for fmt in ("%d %b %Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(f"{d} {m['t']}", f"{fmt} %H:%M:%S")
        except ValueError:
            pass
    raise ValueError("alert date not in a known format")


def parse(path):
    m = _match(path)
    try:
        when = _when(m)
        amount = Decimal(m["amt"].replace(",", ""))
    except ArithmeticError as e:
        raise ValueError(f"{Path(path).name}: amount unreadable") from e
    except ValueError as e:
        raise ValueError(f"{Path(path).name}: {e}") from None
    ref = m.groupdict().get("ref") or None
    merchant = m["m"].strip()
    return [
        Txn(
            date=when.date(),
            time=when.time(),
            amount=-amount,
            currency="INR",
            direction=Direction.DEBIT,
            narration=merchant,
            merchant=merchant,
            pending=True,
            kind=TxnKind.DEBIT,
            card_last4=m["last4"],
            ref=ref,
            ref_kind="auth_code" if ref else None,
        )
    ]


def meta(path):
    return {"last4": _match(path)["last4"]}


GREETING = re.compile(
    r"\bDear\s+(?!(?:Customer|Cardholder|Card ?Member|Sir|Madam|Valued|Sir/Madam)\b)([A-Za-z][A-Za-z .']{1,60}?)\s*[,:]"
)


def _holder(text):
    """The greeting's name when the mail addresses a person ('Dear Customer'/'Dear Cardholder' name nobody)."""
    m = GREETING.search(text)
    return m[1].strip() if m else None


def identity(path) -> Identity:
    """The card digits as the alert prints them ('ending 4111') and the greeting's name if it has one.
    UNVERIFIED on real mail: no real alert files exist, only the invented fixtures built from the known templates."""
    return Identity(holder_name=_holder(_text(path)), card_number=_match(path)["last4"])


def parse_with_report(path):
    """One alert per input. This checks output count only."""
    from indian_finance_parsers._coverage import checked

    return checked(parse, path, lambda *_: ("record_count_checked", 1, 0))
