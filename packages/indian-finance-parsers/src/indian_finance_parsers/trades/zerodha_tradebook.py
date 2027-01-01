"""Zerodha Console tradebook CSV (tradebook-<client id>-EQ-<period>.csv). Every column it prints is a Trade field;
it prints no brokerage or net rate. order_execution_time is exchange time, so it is stamped IST."""

import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.models import Identity, Side, Trade

IST = timezone(timedelta(hours=5, minutes=30), "IST")
AUCTION = {"true": True, "false": False}


def _auction(v: str) -> bool | None:
    if not v.strip():
        return None
    return AUCTION[v.strip().lower()]  # KeyError (no value echoed) is turned into a ValueError by parse


def parse(path) -> list[Trade]:
    name = Path(path).name
    with open(path, newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames or []
        if (
            not header
            or len(set(header)) != len(header)
            or set(header)
            - {"symbol", "isin", "trade_date", "exchange", "segment", "series", "trade_type", "auction", "quantity", "price", "trade_id", "order_id", "order_execution_time"}
        ):
            raise ValueError("unknown or duplicate CSV columns")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("invalid CSV row width")
    bad = {r["trade_type"] for r in rows} - {"buy", "sell"}
    if bad:
        raise ValueError(f"{name}: unexpected trade_type")
    try:
        return [
            Trade(
                trade_id=r["trade_id"],
                date=date.fromisoformat(r["trade_date"]),
                symbol=r["symbol"],
                isin=r["isin"] or None,  # Zerodha leaves it blank for some BSE rows: the loader resolves it
                side=Side(r["trade_type"]),
                quantity=Decimal(r["quantity"]),
                price=Decimal(r["price"]),
                currency=None,
                series=r["series"] or None,
                segment=r["segment"] or None,
                exchange=r["exchange"] or None,
                order_id=r["order_id"] or None,
                auction=_auction(r["auction"]),
                order_time=datetime.fromisoformat(r["order_execution_time"]).replace(tzinfo=IST)
                if r["order_execution_time"]
                else None,
            )
            for r in rows
        ]
    except (KeyError, ValueError, ArithmeticError) as e:
        raise ValueError(f"{name}: a tradebook row is unreadable ({type(e).__name__})") from None  # never the value


def identity(path) -> Identity:
    """Filename hints are not printed identity."""
    return Identity()


def parse_with_report(path, **options):
    """Read with structural diagnostics. Failed batches contain no records."""
    from functools import partial

    from indian_finance_parsers._coverage import broker_csv, checked

    return checked(parse, path, partial(broker_csv, ledger=False), **options)
