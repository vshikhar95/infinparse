"""CAMS/KFintech CAS PDF -> mutual fund holdings and fund movements. Needs the `cas` extra (casparser).
A scheme's `type`, `amfi` and `rta` come from casparser's own ISIN lookup, not from the page, so they are not captured.
identity() returns the investor block (name, e-mail, mobile, address lines) and the PAN printed on the folios.
Folio and scheme details depend on the fields made available by casparser."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from indian_finance_parsers.models import FundMovement, Holding, Identity


def _dec(x) -> Decimal | None:
    return None if x is None else Decimal(str(x))


def _day(x) -> date:
    """A date, an ISO string, or casparser's statement_period "01-Jan-2012"."""
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(str(x))
    except ValueError:
        return datetime.strptime(str(x), "%d-%b-%Y").date()


def holdings_from_cas(data: dict) -> list[Holding]:
    """One Holding per scheme (including redeemed positions exactly as supplied),
    valued at the statement's valuation date. nominees are the names casparser lists for the scheme, () when it lists none (the
    statement does not say there are none)."""
    out = []
    for folio in data["folios"]:
        for s in folio["schemes"]:
            units = Decimal(str(s["close"]))
            v = s["valuation"]
            out.append(
                Holding(
                    as_of=_day(v["date"]),
                    source="cas",
                    account=folio["folio"],
                    kind="mutual_fund",
                    name=s["scheme"],
                    fund_house=folio.get("amc") or None,
                    holder_name=folio.get("name") or None,
                    kyc=folio.get("KYC") or None,
                    pan_kyc=folio.get("PANKYC") or None,
                    advisor=s.get("advisor") or None,
                    registrar_code=s.get("rta_code") or None,
                    isin=s["isin"],
                    units=units,
                    price=Decimal(str(v["nav"])),
                    value=Decimal(str(v["value"])),
                    nominees=tuple(s.get("nominees") or ()),
                    cost=_dec(v.get("cost")),
                )
            )  # some RTAs omit it
    return out


def movements_from_cas(data: dict) -> list[FundMovement]:
    """Every row of every scheme, in statement order: the scheme's opening unit balance (kind "opening", dated at the
    statement period's start, only when it is above zero) then each transaction as casparser typed it (`kind` is its
    TransactionType value, e.g. "PURCHASE_SIP", "MISC"). units are signed as printed; amount is as printed (the loader
    takes the gross); nav and balance_units are None on rows that print none (stamp duty, tax, notes)."""
    out = []
    for f in data["folios"]:
        for s in f["schemes"]:
            head = {"folio": f["folio"], "isin": s["isin"], "scheme": s["scheme"]}
            if Decimal(str(s.get("open") or 0)) > 0:
                out.append(
                    FundMovement(
                        **head,
                        date=_day(data["statement_period"]["from_"]),
                        kind="opening",
                        units=Decimal(str(s["open"])),
                        amount=None,
                        balance_units=Decimal(str(s["open"])),
                    )
                )
            for t in s.get("transactions") or []:
                out.append(
                    FundMovement(
                        **head,
                        date=_day(t["date"]),
                        kind=getattr(t["type"], "value", t["type"]),
                        units=_dec(t.get("units")),
                        amount=_dec(t.get("amount")),
                        description=t.get("description") or None,
                        nav=_dec(t.get("nav")),
                        balance_units=_dec(t.get("balance")),
                    )
                )
    return out


def _read(path, password: str | None = None) -> dict:
    """casparser opens the encrypted PDF itself, so the password comes here rather than through decrypt. A wrong password
    raises ValueError naming only the file; so does a scheme without an ISIN."""
    import casparser
    from casparser.exceptions import IncorrectPasswordError

    try:
        data = casparser.read_cas_pdf(str(path), password).model_dump()  # carries PAN and folio numbers: never print it
    except IncorrectPasswordError:  # its message carries the full path; from None keeps it out of tracebacks
        raise ValueError(f"{Path(path).name}: wrong or missing password") from None
    if any(not s.get("isin") for f in data["folios"] for s in f["schemes"]):
        raise ValueError("scheme without ISIN")
    return data


def identity_from_cas(data: dict) -> Identity:
    """The investor block as printed; the PAN is the first folio's (all folios of one statement carry the investor's)."""
    info = data.get("investor_info") or {}
    lines = [ln.strip() for ln in (info.get("address") or "").splitlines()]
    return Identity(
        holder_name=info.get("name") or None,
        address=tuple(ln for ln in lines if ln),
        email=info.get("email") or None,
        phone=info.get("mobile") or None,
        pan=next((f["PAN"] for f in data["folios"] if f.get("PAN")), None),
    )


def read(path, password: str | None = None) -> tuple[list[Holding], list[FundMovement]]:
    data = _read(path, password)
    return holdings_from_cas(data), movements_from_cas(data)


def identity(path, password: str | None = None) -> Identity:
    return identity_from_cas(_read(path, password))


def parse(path, password: str | None = None) -> list[Holding]:
    return read(path, password)[0]


def parse_with_report(path, **options):
    from functools import partial

    from indian_finance_parsers._coverage import checked, pdf_pages

    return checked(parse, path, partial(pdf_pages, password=options.get("password")), **options)
