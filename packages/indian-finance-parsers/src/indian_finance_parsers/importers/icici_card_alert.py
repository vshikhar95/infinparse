"""ICICI credit card transaction ALERT email (HTML body; save = "body").
Two templates: the issuer 'Transaction alert' (card use, foreign or INR) and the issuer
'Transaction Success notification for Standing Instruction'. One mail = one row. Amount is negative (spend), INR.
Foreign-currency alerts print no INR amount, so amount is None and fx_amount/fx_currency carry it. Anything else from these senders (upcoming SI, payment received, confirmation requests) raises; no sample of a payment-received mail exists."""

import re
from datetime import datetime, time
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from indian_finance_parsers.models import CardNotice, Direction, Identity, Txn, TxnKind

ALERT = re.compile(
    r"Credit Card (?:XX)?(\d{4}) has been used for a transaction of (Rs|[A-Z]{3}) ([\d,]*\.?\d+) on "
    r"([A-Za-z]{3,9} \d{1,2}, \d{4})(?:\s+at\s+|;\s*)(\d\d:\d\d:\d\d)\.\s*Info:\s*(.*?)\.\s*The Available Credit Limit"
    r"(?:[^.]*? is (Rs|[A-Z]{3}) ([\d,]*\.?\d+) and Total Credit Limit is (Rs|[A-Z]{3}) ([\d,]*\.?\d+))?"
)
# declines: T3 "Transaction of .. could not be completed due to <reason>", T4 "As the <reason>, your transaction .. has been declined"
DECL_A = re.compile(
    r"Transaction of (Rs|[A-Z]{3}) ([\d,]*\.?\d+) using your ICICI Bank Credit Card (?:XX)?(\d{4})(?: at (.+?))? on "
    r"([A-Za-z]{3,9} \d{1,2}, \d{4})(?: at \d\d:\d\d:\d\d)? could not be completed due to (.+?)\.(?:\s|$)"
)
DECL_B = re.compile(
    r"As (?:the )?(.+?), your transaction of (Rs|[A-Z]{3}) ([\d,]*\.?\d+) using your ICICI Bank Credit Card (?:XX)?(\d{4}) "
    r"has been declined on ([A-Za-z]{3,9} \d{1,2}, \d{4})"
)
SI = re.compile(
    r"successfully processed your payment of ([A-Z]{3}) ([\d,]*\.?\d+) towards (.*?),\s*with Standing "
    r"Instruction (.*?),\s*on (\d\d/\d\d/\d{4}), through your ICICI Bank Credit Card (?:XX)?(\d{4})"
)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("style", "script")

    def handle_endtag(self, tag):
        self.skip -= tag in ("style", "script")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _text(path):
    p = _Text()
    p.feed(Path(path).read_text(encoding="utf-8"))
    return re.sub(r"\s+", " ", " ".join(p.parts)).strip()


def _amt(s):
    return Decimal(s.replace(",", ""))


def _day(s):
    return datetime.strptime(s, "%B %d, %Y" if len(s.split()[0]) > 3 else "%b %d, %Y").date()


def _ccy(c):
    return "INR" if c == "Rs" else c


def _parse(path):
    """-> (last4, Txn)"""
    t = _text(path)
    if m := ALERT.search(t):
        last4, ccy, amt, day, hms, info, avail_ccy, avail, limit_ccy, limit = m.groups()
        d = _day(day)
        ccy, avail_ccy, limit_ccy = _ccy(ccy), avail_ccy and _ccy(avail_ccy), limit_ccy and _ccy(limit_ccy)
        if {avail_ccy, limit_ccy} - {None, "INR"}:
            raise ValueError(f"{_name(path)}: credit limits in a non-INR currency")
        common: dict[str, Any] = {
            "narration": info,
            "merchant": info,
            "time": time.fromisoformat(hms),
            "pending": True,
            "card_last4": last4,
            "available_credit": avail and _amt(avail),
            "total_credit_limit": limit and _amt(limit),
        }
        if ccy == "INR":
            return last4, Txn(
                date=d, amount=-_amt(amt), currency="INR", direction=Direction.DEBIT, kind=TxnKind.DEBIT, **common
            )
        return last4, Txn(
            date=d, amount=None, currency="INR", fx_amount=_amt(amt), fx_currency=ccy, kind=TxnKind.DEBIT, **common
        )
    if m := SI.search(t):
        ccy, amt, info, sid, day, last4 = m.groups()
        if ccy != "INR":
            raise ValueError(f"{_name(path)}: standing-instruction alert in a non-INR currency")
        sid = re.sub(r"^ID\s*:?\s*", "", sid.strip())
        return last4, Txn(
            date=datetime.strptime(day, "%d/%m/%Y").date(),
            amount=-_amt(amt),
            currency="INR",
            narration=info,
            merchant=info,
            direction=Direction.DEBIT,
            kind=TxnKind.MANDATE,
            pending=True,
            card_last4=last4,
            ref=sid or None,
            ref_kind="mandate" if sid else None,
        )
    if DECL_A.search(t) or DECL_B.search(t):
        raise ValueError(f"{_name(path)}: declined notice (no money moved)")
    raise ValueError(
        f"{_name(path)}: not an ICICI card transaction alert (upcoming SI, confirmation request, or new template)"
    )


def _name(path):
    return re.sub(r".*/", "", str(path))


def parse(path):
    return [_parse(path)[1]]


def notices(path) -> list[CardNotice]:
    """The declined-transaction mails as CardNotice (no money moved, so not Txn); parse() still raises on them. Anything else raises ValueError."""
    t = _text(path)
    if m := DECL_A.search(t):
        ccy, amt, last4, site, day, reason = m.groups()
    elif m := DECL_B.search(t):
        reason, ccy, amt, last4, day = m.groups()
        site = None
    else:
        raise ValueError(f"{_name(path)}: not an ICICI card declined notice")
    return [
        CardNotice(
            kind="declined",
            card_last4=last4,
            merchant=site or None,
            amount=_amt(amt),
            currency=_ccy(ccy),
            txn_date=_day(day),
            reason=reason.strip(),
        )
    ]


def meta(path):
    return {"last4": _parse(path)[0]}


GREETING = re.compile(
    r"\bDear\s+(?!(?:Customer|Cardholder|Card ?Member|Sir|Madam|Valued|Sir/Madam)\b)([A-Za-z][A-Za-z .']{1,60}?)\s*[,:]"
)


def _holder(text):
    """The greeting's name when the mail addresses a person ('Dear Customer'/'Dear Cardholder' name nobody)."""
    m = GREETING.search(text)
    return m[1].strip() if m else None


def identity(path) -> Identity:
    """The card as the alert prints it ('XX0000') and the greeting's name if it has one ('Dear Customer' has none).
    UNVERIFIED on real mail: no real alert files exist, only the invented fixtures built from the known templates."""
    _parse(path)  # refuses a mail that is not a transaction alert
    t = _text(path)
    m = re.search(r"Credit Card ((?:XX)?\d{4})", t)
    return Identity(holder_name=_holder(t), card_number=m and m[1])


def parse_with_report(path):
    """One alert per input. This checks output count only."""
    from indian_finance_parsers._coverage import checked

    return checked(parse, path, lambda *_: ("record_count_checked", 1, 0))
