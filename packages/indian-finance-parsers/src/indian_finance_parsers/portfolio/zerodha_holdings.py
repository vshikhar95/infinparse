"""Zerodha Console holdings export (holdings-<client id>.xlsx). Needs the `excel` extra (openpyxl)."""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from indian_finance_parsers.models import Holding, HoldingsSummary, Identity

QTY = ["Quantity Available", "Quantity Discrepant", "Quantity Pledged (Margin)", "Quantity Pledged (Loan)"]


def _dec(v) -> Decimal:
    return Decimal(str(v or 0).replace(",", "").strip() or 0)


SUMMARY = {
    "Invested Value": "invested",
    "Present Value": "present_value",
    "Unrealized P&L": "unrealised_pnl",
    "Unrealized P&L Pct.": "unrealised_pnl_pct",
}
EXTRA = {
    "Quantity Available": "qty_available",
    "Quantity Discrepant": "qty_discrepant",
    "Quantity Long Term": "qty_long_term",
    "Quantity Pledged (Margin)": "qty_pledged_margin",
    "Quantity Pledged (Loan)": "qty_pledged_loan",
    "Unrealized P&L": "unrealised_pnl",
    "Unrealized P&L Pct.": "unrealised_pnl_pct",
}  # printed columns kept as printed


def _text(r, ix, col):
    """A printed text cell, or None when the column is absent or the cell blank."""
    v = r[ix[col]] if col in ix else None
    return str(v).strip() or None if v is not None else None


def parse(path, as_of: date | None = None) -> list[Holding]:
    return read(path, as_of)[0]


def read(path, as_of: date | None = None) -> tuple[list[Holding], HoldingsSummary | None]:
    return _read(path, as_of)[:2]


def identity(path) -> Identity:
    """The sheet's preamble prints the Client ID and nothing else about the holder."""
    return Identity(customer_id=_read(path)[2].strip() or None)


def _read(path, as_of: date | None = None) -> tuple[list[Holding], HoldingsSummary | None, str]:
    """Preserve partial headers and leave unprinted fields unknown."""
    from openpyxl import load_workbook

    rows = iter(load_workbook(path, data_only=True).active.iter_rows(values_only=True))
    client, printed, totals = "", None, {}
    for hdr in rows:
        cells = [c for c in hdr or () if c is not None]  # the export starts in column B, so find labels anywhere
        if "Client ID" in cells[:-1]:
            client = str(cells[cells.index("Client ID") + 1])
        if m := next(
            (re.search(r"as on (\d{4}-\d\d-\d\d)", c) for c in cells if isinstance(c, str) and "as on" in c), None
        ):
            printed = date.fromisoformat(m[1])
        if "Symbol" in cells and "ISIN" in cells:
            break  # the header row also holds the P&L labels (as column names)
        for lab in SUMMARY:  # older exports don't print them
            if lab in cells[:-1]:
                totals[lab] = _dec(cells[cells.index(lab) + 1])
    else:
        raise ValueError(f"{Path(getattr(path, 'name', path)).name}: no Symbol/ISIN header row")
    as_of = printed or as_of
    ix = {h: i for i, h in enumerate(hdr)}
    out, invested, present, held = [], Decimal(0), Decimal(0), Decimal(0)
    for r in rows:
        if (not r[ix["Symbol"]] and "Total" in r) or str(r[ix["Symbol"]]).startswith("Notes:"):
            continue
        if not r[ix["Symbol"]]:
            if any(v not in (None, "") for v in r):
                raise ValueError("holdings row missing symbol")
            continue
        if not any(r[ix[q]] not in (None, "") for q in QTY):
            raise ValueError("missing holding quantities")
        units = sum((_dec(r[ix[q]]) for q in QTY), Decimal(0))
        if r[ix["Previous Closing Price"]] in (None, ""):
            raise ValueError("missing previous closing price")
        price = _dec(r[ix["Previous Closing Price"]])
        avg = _dec(r[ix["Average Price"]]) if "Average Price" in ix else Decimal(0)
        extra: dict[str, Any] = {
            f: _dec(r[ix[col]]) for col, f in EXTRA.items() if col in ix and r[ix[col]] not in (None, "")
        }
        invested += units * avg
        held += units
        present += units * price
        out.append(
            Holding(
                as_of=as_of,
                source="zerodha",
                account=client or None,
                kind=_text(r, ix, "Instrument Type"),
                name=r[ix["Symbol"]],
                symbol=r[ix["Symbol"]],
                isin=_text(r, ix, "ISIN"),
                units=units,
                price=price,
                value=None,
                cost=None,  # the sheet's average buy price x the units held
                avg_price=avg if "Average Price" in ix and r[ix["Average Price"]] not in ("", None) else None,
                sector=_text(r, ix, "Sector"),
                **extra,
            )
        )
    name = Path(getattr(path, "name", path)).name  # the sheet's own totals: a dropped or misread row rejects the file
    for field, printed_total, parsed, tol in (
        (
            "Invested Value",
            totals.get("Invested Value"),
            invested if "Average Price" in ix else None,
            held * Decimal("0.005") + 1,
        ),  # the sheet rounds each average price, so the error grows with the units held
        ("Present Value", totals.get("Present Value"), present, 1),
    ):
        if printed_total is not None and parsed is not None and abs(parsed - printed_total) > tol:
            raise ValueError(f"{name}: parsed {field} doesn't match the sheet's {field} (a row was missed or misread)")
    summary = HoldingsSummary(**{f: totals.get(lab) for lab, f in SUMMARY.items()}) if totals else None
    return out, summary, client


def valuation(row: Holding) -> tuple[Decimal | None, Decimal | None]:
    """Optional calculated market value and cost. Neither is a printed row total."""
    if row.units is None:
        return None, None
    return (
        row.units * row.price if row.price is not None else None,
        row.units * row.avg_price if row.avg_price is not None else None,
    )


def parse_with_report(path, **options):
    from indian_finance_parsers._coverage import checked, holdings_sheet

    return checked(parse, path, holdings_sheet, **options)
