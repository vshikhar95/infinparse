"""Report the last dated PPF balance. The page has no account number or ISIN."""

from indian_finance_parsers.importers import sbi_ppf
from indian_finance_parsers.models import Holding, Identity


def parse(path) -> list[Holding]:
    last = sbi_ppf.parse(path)[-1]
    assert last.balance_after is not None  # sbi_ppf.parse sets it on every row
    return [
        Holding(
            as_of=last.date,
            source="ppf",
            account=None,
            kind="ppf",
            name="SBI PPF",
            units=None,
            price=None,
            value=last.balance_after,
        )
    ]


def identity(path) -> Identity:
    """The page prints no name, address or account number, so this is empty."""
    return sbi_ppf.identity(path)


def parse_with_report(path):
    from indian_finance_parsers._coverage import ReadResult

    source = sbi_ppf.parse_with_report(path)
    if not source.records:
        return source
    return ReadResult(tuple(parse(path)), source.coverage, source.issues)
