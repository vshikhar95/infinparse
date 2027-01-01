"""Zerodha combined equity contract note PDF (emailed daily; password = PAN in capitals).
parse() gives the same Trade records as zerodha_tradebook (trade_id = exchange trade no.; price is None: the note prints net rate, net total and brokerage, and the loader derives the gross price with portfolio.gross_price), so a
note and a tradebook covering the same day produce the same movement refs. contract_note() gives the day's itemised levies (costs negative).
Reconciles or raises: trade values == pay-in/out obligation, obligation + levies == net amount payable/receivable."""

import re
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.models import ContractNote, Identity, Side, Trade

NUM = re.compile(r"^\(?[\d,]+\.\d\d\)?$")
# order no, order time, trade no, trade time, SYMBOL[-series]/ISIN, B|S, exchange, qty, brokerage/share, net rate (WAP after brokerage), [closing rate], total
ROW = re.compile(
    r"^\d+ \d\d:\d\d:\d\d (\d+) \d\d:\d\d:\d\d (\S+)/(INE\w{8}\d) ([BS]) ([A-Z]+) (\d+) ([\d.]+) ([\d.]+) .*?(\(?[\d,]+\.\d\d\)?)$"
)
TOL = Decimal("0.05")  # the note prints each levy rounded to the paisa
LEVIES = (
    ("brokerage", "Taxable value of Supply"),
    ("exchange_txn", "Exchange transaction charges"),
    ("clearing", "Clearing charges"),
    ("stt", "Securities transaction tax"),
    ("sebi", "SEBI turnover"),
    ("stamp", "Stamp duty"),
    ("net_amount", "Net amount receivable"),
    ("pay_in_out", "Pay in/Pay out"),
    ("cgst", "CGST (@"),
    ("sgst", "SGST (@"),
    ("igst", "IGST (@"),
)


def _num(tok):
    v = Decimal(tok.strip("()").replace(",", ""))
    return -v if tok.startswith("(") else v


def _lines(path, password):
    import pdfplumber

    with pdfplumber.open(path, password=password) as pdf:
        return [ln.strip() for p in pdf.pages for ln in (p.extract_text() or "").splitlines()]


def _date(lines, label, name, required=True):
    for ln in lines:
        if m := re.search(label + r":?\s+(\d\d/\d\d/\d{4})", ln):
            return datetime.strptime(m[1], "%d/%m/%Y").date()
    if required:
        raise ValueError(f"{name}: no {label}")


def _field(lines, pat, name, label, required=True):
    for ln in lines:
        if m := re.search(pat, ln):
            return m[1]
    if required:
        raise ValueError(f"{name}: no {label}")


def _read(lines, name="note"):
    """The one text read: (trades, ContractNote). Totals columns are NCL-Cash, NCL-F&O, NET TOTAL; levies come from NET TOTAL."""
    day = _date(lines, "Trade Date", name)
    contract_no = _field(lines, r"Contract Note No\.?:?\s*(\S+)", name, "Contract Note No")
    segment = (
        "Equity" if "Equity" in lines else None
    )  # section heading only; add NCL-F&O columns when a derivatives note exists
    trades, nets = [], []
    for ln in lines:
        if not (r := ROW.match(ln)):
            if re.match(r"^\d+ \d\d:", ln):
                raise ValueError("unknown contract line")
            continue
        tid, sym, isin, bs, exch, qty, brok, net_rate, total = r.groups()
        qty, brok, total = Decimal(qty), Decimal(brok), _num(total)
        side = Side.BUY if bs == "B" else Side.SELL
        order_id, order_clock, _, trade_clock = ln.split()[:4]
        tail = ln.split()[10:-1]
        if len(tail) > 1:
            raise ValueError("unexpected closing rate columns")
        trades.append(
            Trade(
                order_id=order_id,
                order_clock=time.fromisoformat(order_clock),
                trade_clock=time.fromisoformat(trade_clock),
                closing_rate=_num(tail[0]) if tail and tail[0] != "-" else None,
                series=sym.rsplit("-", 1)[1] if "-" in sym else None,
                trade_id=tid,
                date=day,
                symbol=sym.rsplit("-", 1)[0],
                isin=isin,
                side=side,
                quantity=qty,
                price=None,
                currency="INR",
                segment=segment,
                exchange=exch,
                brokerage=brok,
                net_rate=Decimal(net_rate),
                net_total=total,
            )
        )
        nets.append(total)
    if not trades:
        raise ValueError("no equity trades")
    levy = {}
    for ln in lines:
        key = next((k for k, pat in LEVIES if ln.startswith(pat)), None)
        nums = [_num(t) for t in ln.split() if NUM.match(t)]
        if key and nums:  # lines without figures (e.g. the unused CGST row) stay None
            levy[key] = nums[-1]
    for need in ("pay_in_out", "net_amount"):
        if need not in levy:
            raise ValueError(f"{name}: no {need} line")
    if abs(sum(nets) - levy["pay_in_out"]) > TOL:
        raise ValueError(f"{name}: trades total != pay-in/out obligation")
    paid = sum(
        levy.get(k, 0)
        for k in ("brokerage", "exchange_txn", "clearing", "cgst", "sgst", "igst", "stt", "sebi", "stamp")
    )
    if abs(levy["pay_in_out"] + paid - levy["net_amount"]) > TOL:
        raise ValueError(f"{name}: obligation + levies != net amount")
    # Trade row qty/ISIN only; per-ISIN summary table not cross-checked (pay-in check covers values)
    note = ContractNote(
        trade_date=day,
        contract_no=contract_no,
        currency="INR",
        settlement_no=_field(lines, r"Settlement No:?\s*(\S+)", name, "Settlement No", False),
        settlement_date=_date(lines, "Settlement Date", name, False),
        **levy,
    )
    return trades, note


# labels guessed from Zerodha's note layout; no real note is on file, so UNVERIFIED against a real document
IDENTITY = {
    "holder_name": r"Client Name\s*:?\s*(.+)",
    "customer_id": r"Client Code\s*:?\s*(\S+)",
    "pan": r"\bPAN(?: of the Client)?\s*:?\s*([A-Z]{5}\d{4}[A-Z])\b",
    "email": r"E-?mail(?: ID)?\s*:?\s*(\S+@\S+)",
    "phone": r"(?:Mobile|Phone|Tel)(?: No\.?)?\s*:?\s*(\+?\d[\d -]{8,}\d)",
}


def _identity(lines) -> Identity:
    """Client details the note's header prints, each from the first line that has its label (None when absent). The
    address is the one line after an "Address:" label (continuation lines are not guessed)."""
    found = {k: next((m[1].strip() for ln in lines if (m := re.search(pat, ln))), None) for k, pat in IDENTITY.items()}
    address = next((m[1].strip() for ln in lines if (m := re.match(r"(?:Client )?Address\s*:\s*(.+)", ln))), None)
    return Identity(address=(address,) if address else (), holder_name=found["holder_name"],
                    customer_id=found["customer_id"], pan=found["pan"], email=found["email"], phone=found["phone"])


def identity(path, password="") -> Identity:
    return _identity(_lines(path, password))


def parse(path, password="") -> list[Trade]:
    return _read(_lines(path, password), Path(path).name)[0]


def contract_note(path, password="") -> ContractNote:
    return _read(_lines(path, password), Path(path).name)[1]


def parse_with_report(path, **options):
    from functools import partial

    from indian_finance_parsers._coverage import checked, pdf_pages

    return checked(parse, path, partial(pdf_pages, password=options.get("password")), **options)
