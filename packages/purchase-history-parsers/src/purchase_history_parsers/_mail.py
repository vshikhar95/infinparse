"""Shared bits for the receipt-email parsers: body text, aware/IST dates, and the Purchase reconciliation."""

import re
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

from bs4 import BeautifulSoup

from .models import OrderStatus

IST = timezone(timedelta(hours=5, minutes=30))
_TZ = {
    "IST": IST,
    "PST": timezone(timedelta(hours=-8)),
    "PDT": timezone(timedelta(hours=-7)),
    "UTC": UTC,
    "GMT": UTC,
}


def lines(path) -> list[str]:
    """The email body (saved .html, or plain text) as non-empty stripped lines."""
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return [
        t
        for line in soup.get_text("\n").replace("\u202f", " ").replace("\xa0", " ").replace("\u200b", "").splitlines()
        if (t := line.strip())
    ]


def aware(day: str, time: str, tz: str, fmt: str) -> datetime:
    """'3 May, 2019' '6:08 pm' 'PDT' -> timezone-aware datetime in the zone the receipt printed.
    `tz` is IST/PST/PDT/UTC/GMT or 'GMT+5:30'; anything else raises."""
    m = re.fullmatch(r"GMT([+-])(\d{1,2}):(\d\d)", tz)
    zone = _TZ.get(tz) or (
        timezone(timedelta(hours=int(m[2]), minutes=int(m[3])) * (1 if m[1] == "+" else -1)) if m else None
    )
    if zone is None:
        raise ValueError("unknown time zone in receipt")
    try:
        return datetime.strptime(f"{day} {time.upper()}", fmt).replace(tzinfo=zone)
    except ValueError:
        raise ValueError("unreadable date in receipt") from None  # strptime's own message would quote the value


def ist_date(day: str, time: str, tz: str, fmt: str) -> date:
    """Same, as the date in India (the stores' histories show IST dates)."""
    return aware(day, time, tz, fmt).astimezone(IST).date()


def reconcile(file: str, amount, items, adjustments, payments) -> bool:
    """Validate totals when all components are present."""
    live = [i for i in items if i.status != OrderStatus.CANCELLED]
    bad = bool(
        live
        and all(i.line_total is not None for i in live)
        and abs(sum(i.line_total for i in live) + sum(a.amount for a in adjustments) - amount) > 1
    )
    bad |= bool(
        payments and all(p.amount is not None for p in payments) and abs(sum(p.amount for p in payments) - amount) > 1
    )
    if bad:
        raise ValueError("purchase components do not reconcile")
    return True
