"""Humble Bundle: humble_orders.json exported from the logged-in /api/v1/order endpoints
(order metadata only; gamekeys hashed into `id`, no game keys). Old orders are USD, newer may be INR.
Prints: id, created (naive timestamp, zone not printed: placed_at stays None), amount_spent, total (pre-discount: subtotal),
currency (absent on freebies), product (title), category (store_type), item names, is_giftee, claimed.
No name, address or e-mail is printed, so identity() is empty."""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from .models import Identity, Item, Purchase


def parse(path):
    out = []
    for o in json.loads(Path(path).read_text(), parse_float=Decimal):
        amount = Decimal(str(o["amount_spent"])) if o["amount_spent"] is not None else None
        out.append(
            Purchase(
                store="humble",
                claimed=o.get("claimed"),
                printed_date=o["created"],
                order_id=o["id"],
                date=datetime.fromisoformat(o["created"]).date(),
                kind="purchase" if amount is not None and amount > 0 else "other",
                status=None,
                amount=amount,
                currency=o["currency"] or None,  # freebies: null
                subtotal=None if o["total"] is None else Decimal(str(o["total"])),
                title=o["product"] or None,
                items=tuple(Item(name=n) for n in o["items"] if n),
                store_type=o["category"] or None,
                is_gift=o["is_giftee"],
            )
        )
    return out


def identity(path) -> Identity:
    return Identity()


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "humble")
