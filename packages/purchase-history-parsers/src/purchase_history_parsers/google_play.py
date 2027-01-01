"""Google Play: saved 'Order history – Google Play' page (play.google.com/store/account/orderhistory).
Prints: title, date (no time), amount in rupees, and a status word (Refunded, Cancelled, Pending, Declined) between title and date.
No order number: the id hashes date|title|amount|nth (frozen).
identity() reads the account chooser: the account's name (holder_name) and e-mail address."""

import hashlib
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from .models import Identity, Item, OrderStatus, Purchase

DATE = re.compile(r"^(\d{1,2}) (\w{3})\w* (\d{4})$")  # "1 Oct 2026", "19 Sept 2026"
STATUSES = {
    "Refunded": OrderStatus.REFUNDED,
    "Cancelled": OrderStatus.CANCELLED,
    "Canceled": OrderStatus.CANCELLED,
    "Pending": OrderStatus.PENDING,
    "Declined": OrderStatus.DECLINED,
}  # sit between title and date


def parse(path):
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    lines = [line.strip() for line in (soup.body or soup).get_text("\n").splitlines() if line.strip()]
    lines = lines[lines.index("Order history") :]
    if DATE.match(lines[-1]) or (lines[-1].startswith("₹") and (len(lines) < 2 or not DATE.match(lines[-2]))):
        raise ValueError("incomplete final Google Play record")
    out: list[Purchase] = []
    seen: Counter[str] = Counter()
    for i in range(1, len(lines) - 1):
        m = DATE.match(lines[i])
        if m and not lines[i + 1].startswith("₹"):
            raise ValueError("unrecognised Google Play amount")
        if lines[i].startswith("₹") and not DATE.match(lines[i - 1]):
            raise ValueError("unrecognised Google Play date")
        if not (m and lines[i + 1].startswith("₹")):
            continue
        j, status = i - 1, ""
        while lines[j] in STATUSES:
            status, j = lines[j], j - 1
        d = datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%d %b %Y").date()
        amount, title = Decimal(lines[i + 1][1:].replace(",", "")), lines[j]
        key = f"{d}|{title}|{amount}"  # page has no order ids; nth-occurrence keeps repeat renewals distinct
        seen[key] += 1
        out.append(
            Purchase(
                store="google_play",
                order_id=hashlib.sha1(f"{key}|{seen[key]}".encode()).hexdigest()[:16],
                date=d,
                kind="purchase",
                status=STATUSES.get(status),
                amount=amount,
                currency="INR",
                title=title,
                items=(Item(name=title),),
                store_type=status or None,
            )
        )
    return out


def identity(path) -> Identity:
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")

    def text(sel):
        return (n.get_text(strip=True) or None) if (n := soup.select_one(sel)) else None

    mail = text(".JauZY")  # Google's generated class names: the first account row of the chooser (name above address)
    return Identity(holder_name=text(".ItxEje"), email=mail if mail and re.fullmatch(r"\S+@\S+", mail) else None)


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "google_play")
