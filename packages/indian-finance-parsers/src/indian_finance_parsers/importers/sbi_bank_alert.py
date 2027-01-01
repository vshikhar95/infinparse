"""SBI savings-account transaction alert email (HTML body saved by the mail exporter, save = "body").

Senders: the issuer ("CBSSBI ALERT") and the issuer ("NEFT Transaction").
Three layouts, one transaction each:
  old CBS  "Your A/C XXXXX<n> has a debit|credit by transfer|for <narration> of Rs 1,000.00 on dd/mm/yy. Avl Bal Rs 1.00.-SBI"
           (by-transfer form has no narration: bank SIP / mandate debits arrive this way; description is the phrase)
  new CBS  "Your A/C XXXXX<n> Debited|Credited INR 1,000.00 on dd/mm/yy -<narration>. Avl Bal[ance] INR 1,00.00-SBI"
  NEFT     "credited for NEFT received ... Credited to Your A/c: XX<n> Amount: INR .. UTR No.: .. Date: dd/mm/yyyy
            Sent by: <sender>" (no balance)
No alert prints a time. meta() returns the account's last 4 digits. Other mails from these senders raise ValueError."""

import html
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.models import Direction, Identity, Txn, TxnKind

OLD = re.compile(
    r"A/C (\S+) has (?:a )?(debit|credit)(?: by transfer| for (.+?))? of Rs ([\d,]+\.\d\d) on"
    r" (\d\d/\d\d/\d\d)\. Avl Bal Rs ([\d,]+\.\d\d)"
)
NEW = re.compile(
    r"A/C (\S+) (Debited|Credited) INR ([\d,]+\.\d\d) on (\d\d/\d\d/\d\d) ?-(.*?)\.? ?"
    r"Avl Bal(?:ance)? INR ([\d,]+\.\d\d)"
)
NEFT = re.compile(
    r"credited for (\w+) received.*?Credited to Your A/c: (\S+) Amount: INR ([\d,]+\.\d\d)"
    r" UTR No\.: (\S+) Date: (\d\d/\d\d/\d{4}) Sent by: (.*?) Sender Bank IFSC:\s*(\S+)"
)


def _text(path):
    s = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", Path(path).read_text(encoding="utf-8"))
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _num(s):
    return Decimal(s.replace(",", ""))


def _last4(acct):
    d = re.sub(r"\D", "", acct)
    return d[-4:]


def _row(last4, d, signed, narration, **kw):
    credit = signed > 0
    return last4, Txn(
        date=d,
        amount=signed,
        currency="INR",
        narration=narration,
        pending=True,
        account_last4=last4,
        direction=Direction.CREDIT if credit else Direction.DEBIT,
        kind=TxnKind.CREDIT if credit else TxnKind.DEBIT,
        **kw,
    )


def _parse(text):
    """(last4, Txn) from alert text, or raises."""
    if m := OLD.search(text):
        acct, kind, narr, amt, d, bal = m.groups()
        sign = 1 if kind == "credit" else -1
        return _row(
            _last4(acct),
            datetime.strptime(d, "%d/%m/%y").date(),
            sign * _num(amt),
            narr or f"{kind} by transfer",
            balance_after=_num(bal),
        )
    if m := NEW.search(text):
        acct, kind, amt, d, narr, bal = m.groups()
        sign = 1 if kind == "Credited" else -1
        return _row(
            _last4(acct),
            datetime.strptime(d, "%d/%m/%y").date(),
            sign * _num(amt),
            narr.strip(),
            balance_after=_num(bal),
        )
    if m := NEFT.search(text):
        kind, acct, amt, utr, d, sender, ifsc = m.groups()
        return _row(
            _last4(acct),
            datetime.strptime(d, "%d/%m/%Y").date(),
            _num(amt),
            sender.strip(),
            mode=kind.lower(),
            ref=utr,
            ref_kind="utr",
            counterparty=sender.strip(),
            counterparty_ifsc=ifsc,
        )
    raise ValueError("not an SBI account transaction alert (no known layout matched)")


def parse(path):
    return [_parse(_text(path))[1]]


def meta(path):
    return {"last4": _parse(_text(path))[0]}


GREETING = re.compile(
    r"\bDear\s+(?!(?:Customer|Cardholder|Card ?Member|Sir|Madam|Valued|Sir/Madam)\b)([A-Za-z][A-Za-z .']{1,60}?)\s*[,:]"
)


def _holder(text):
    """The greeting's name when the mail addresses a person ('Dear Customer'/'Dear Cardholder' name nobody)."""
    m = GREETING.search(text)
    return m[1].strip() if m else None


def identity(path) -> Identity:
    """The account as the alert prints it ('XXXXX000001234', 'XX1234' in the NEFT form) and the greeting's name if
    it has one ('Greetings from SBI !' / 'Dear Customer' name nobody). UNVERIFIED on real mail: invented fixtures only."""
    t = _text(path)
    _parse(t)  # refuses a mail that is not a transaction alert
    m = OLD.search(t) or NEW.search(t)
    neft = NEFT.search(t)
    acct = m[1] if m else neft[2] if neft else None
    return Identity(holder_name=_holder(t), account_number=acct)


def parse_with_report(path):
    """One alert per input. This checks output count only."""
    from indian_finance_parsers._coverage import checked

    return checked(parse, path, lambda *_: ("record_count_checked", 1, 0))
