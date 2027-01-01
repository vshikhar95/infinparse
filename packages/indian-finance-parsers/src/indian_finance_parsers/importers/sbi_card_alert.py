"""SBI Card transaction ALERT email (body saved by [[mail_fetch]] save = "body"): one debit per mail.

Two templates, both a single debit: the card alert ("Rs. 44.00 spent on your ... Credit Card ending 1234 at SHOP on
18/10/26.", date only, always INR) and the recurring e-mandate debit ("Transaction of USD23.60 at SHOP against E-mandate
... debited to your SBI Credit Card ending 1234 on 10-08-26", any currency; kind mandate, ref = the mandate id in parentheses). A foreign amount has no INR
value in the mail: amount None, fx_amount/fx_currency (the statement carries the INR). Every other mail from the same
sender (OTP, pre-debit alert, registration, reminders, declines) matches neither template and raises; no row is made.
The declined / pre-debit / registered notices are read by notices() instead (CardNotice; parse() still raises on them, so alerts.py keeps skipping them)."""

import re
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from indian_finance_parsers.models import CardNotice, Direction, Identity, Txn, TxnKind

CARD = re.compile(
    r"(Rs\.?|INR|[A-Z]{3})\s*(\d[\d,]*(?:\.\d+)?|\.\d+)\s+spent on your .{0,60}?Card ending (\d{4}) at (.+?) on (\d\d/\d\d/\d\d)\b"
)
MANDATE = re.compile(
    r"Transaction of (Rs\.?|INR|[A-Z]{3})\s*([\d,]+(?:\.\d+)?) at (.+?) against E-?mandate\b(?: \((?P<ref>[^)]+)\))?.{0,200}?"
    r"debited to (?:your )?(?:SBI )?(?:Credit )?[Cc]ard ending (\d{4}) on (\d\d-\d\d-\d\d)\b",
    re.DOTALL,
)
NOFACTOR = re.compile(
    r"Trxn\.? of (Rs\.?|INR|[A-Z]{3})\s*(\d[\d,]*(?:\.\d+)?|\.\d+) done on your .{0,40}?card ending (\d{4})\b.{0,120}?, at (.+?) on (\d\d [A-Za-z]{3} \d\d)\s*\."
)  # foreign, no OTP step
DECLINED = re.compile(
    r"transaction at (.+?) for ([\d,]+(?:\.\d+)?) on (\d\d-\d\d-\d{4}) has been declined on your .{0,40}?Card ending(?: with)? (\d{2,4}) as (?:the )?(.+?)\.(?:\s|$)"
)
PREDEBIT = re.compile(
    r"payment of (Rs\.?|INR|[A-Z]{3}) ?([\d,]+(?:\.\d+)?) at (.+?) is due on (\d\d/\d\d/\d{4}).{0,80}?Card ending(?: with)? (\d{2,4})"
)
REGISTERED = re.compile(
    r"e-?Mandate \((?P<ref>[^)]+)\) for (?P<m>.+?) has been registered on your .{0,40}?Card ending(?: with)? (?P<l4>\d{2,4})\."
    r".{0,40}?(?P<ccy>Rs\.?|INR|[A-Z]{3}) ?(?P<amt>[\d,]+(?:\.\d+)?),? (?P<freq>[A-Za-z]+),? from (?P<s>\d\d/\d\d/\d{4}) to (?P<e>\d\d/\d\d/\d{4})"
)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _text(path):
    p = _Text()
    p.feed(Path(path).read_text(encoding="utf-8"))
    return re.sub(r"\s+", " ", " ".join(p.parts))


def _read(path):
    """-> (kind, ccy, amount, merchant, last4, date, mandate id) from the one template the mail matches, else ValueError."""
    text = _text(path)
    name = Path(getattr(path, "name", path)).name
    for rx, fmt in (
        (CARD, "%d/%m/%y"),
        (NOFACTOR, "%d %b %y"),
    ):  # NOFACTOR: "Trxn. of USD1.23 done on your credit card ending NNNN ..., at SHOP on 05 Oct 26 ."
        if m := rx.search(text):
            ccy, amt, last4, merchant, d = _nonzero(m.groups())
            return (
                "card",
                "INR" if ccy.startswith(("Rs", "INR")) else ccy,
                amt,
                merchant,
                last4,
                datetime.strptime(d, fmt).date(),
                None,
            )
    if m := MANDATE.search(text):
        ccy, amt, merchant, last4, d = m.group(1, 2, 3, 5, 6)
        return (
            "mandate",
            "INR" if ccy.startswith(("Rs", "INR")) else ccy,
            amt,
            merchant,
            last4,
            datetime.strptime(d, "%d-%m-%y").date(),
            (m["ref"] or "").strip() or None,
        )
    raise ValueError(
        f"{name}: not an SBI Card debit alert (OTP, pre-debit, registration, reminder or declined mail), so no row is made"
    )


def _money(ccy, amt):
    return Decimal(amt.replace(",", "")), "INR" if ccy.startswith(("Rs", "INR")) else ccy


def _d(s, fmt="%d/%m/%Y"):
    return datetime.strptime(s, fmt).date()


def _other_notices(path) -> list[CardNotice]:
    """The declined / pre-debit / e-mandate-registered mails as CardNotice (no money moved, so not Txn). Anything else
    (debit alerts, OTP, reminders) raises ValueError. The registered template is UNVERIFIED: no real mail seen, fixture invented."""
    text = _text(path)
    if m := DECLINED.search(text):
        merchant, amt, d, last4, reason = m.groups()
        return [
            CardNotice(
                kind="declined",
                card_last4=last4,
                merchant=merchant.strip(),
                amount=_money("INR", amt)[0],
                currency="INR",
                txn_date=_d(d, "%d-%m-%Y"),
                reason=reason.strip(),
            )
        ]
    if m := PREDEBIT.search(text):
        ccy, amt, merchant, d, last4 = m.groups()
        a, c = _money(ccy, amt)
        return [
            CardNotice(
                kind="pre_debit", card_last4=last4, merchant=merchant.strip(), amount=a, currency=c, due_date=_d(d)
            )
        ]
    if m := REGISTERED.search(text):
        a, c = _money(m["ccy"], m["amt"])
        return [
            CardNotice(
                kind="mandate_registered",
                card_last4=m["l4"],
                merchant=m["m"].strip(),
                amount=a,
                currency=c,
                mandate_ref=m["ref"].strip(),
                frequency=m["freq"],
                start_date=_d(m["s"]),
                end_date=_d(m["e"]),
            )
        ]
    raise ValueError(
        f"{Path(getattr(path, 'name', path)).name}: not an SBI Card notice (declined, pre-debit or mandate registered)"
    )


def parse(path):
    kind, ccy, amt, merchant, last4, d, mandate = _read(path)
    amount, merchant = Decimal(amt.replace(",", "")), merchant.strip()
    fx = (
        {"amount": None, "currency": "INR", "fx_amount": amount, "fx_currency": ccy}
        if ccy != "INR"
        else {"amount": -amount, "currency": "INR", "direction": Direction.DEBIT}
    )
    return [
        Txn(
            date=d,
            narration=merchant,
            merchant=merchant,
            pending=True,
            card_last4=last4,
            kind=TxnKind.MANDATE if kind == "mandate" else TxnKind.DEBIT,
            **({"ref": mandate, "ref_kind": "mandate"} if mandate else {}),
            **fx,
        )
    ]


def meta(path):
    return {"last4": _read(path)[4]}


GREETING = re.compile(
    r"\bDear\s+(?!(?:Customer|Cardholder|Card ?Member|Sir|Madam|Valued|Sir/Madam)\b)([A-Za-z][A-Za-z .']{1,60}?)\s*[,:]"
)


def _holder(text):
    """The greeting's name when the mail addresses a person ('Dear Customer'/'Dear Cardholder' name nobody)."""
    m = GREETING.search(text)
    return m[1].strip() if m else None


def identity(path) -> Identity:
    """The card digits as the alert prints them ('ending 1234') and the greeting's name if it has one ('Dear
    Cardholder' has none). UNVERIFIED on real mail: no real alert files exist, only the invented fixtures."""
    return Identity(holder_name=_holder(_text(path)), card_number=_read(path)[4])


def _nonzero(g):
    """The card-alert groups, or ValueError for a zero-amount authorization (e-mandate/card verification: 'USD.00', no money moved)."""
    if not Decimal(g[1].replace(",", "")):
        raise ValueError("zero-amount authorization notice (no money moved)")
    return g


def notices(path) -> list[CardNotice]:
    """Notices that moved no money as CardNotice: the zero-amount authorization (kind zero_auth: an alert whose amount is nil,
    sent when an e-mandate or card is verified) plus _other_notices (declined / pre-debit / e-mandate registered)."""
    text = _text(path)
    for rx, fmt in ((CARD, "%d/%m/%y"), (NOFACTOR, "%d %b %y")):
        if (m := rx.search(text)) and not Decimal(m[2].replace(",", "")):
            ccy, _, last4, merchant, d = m.groups()
            return [
                CardNotice(
                    kind="zero_auth",
                    card_last4=last4,
                    merchant=merchant.strip(),
                    amount=Decimal(0),
                    currency="INR" if ccy.startswith(("Rs", "INR")) else ccy,
                    txn_date=datetime.strptime(d, fmt).date(),
                )
            ]
    return _other_notices(path)


def parse_with_report(path):
    """One alert per input. This checks output count only."""
    from indian_finance_parsers._coverage import checked

    return checked(parse, path, lambda *_: ("record_count_checked", 1, 0))
