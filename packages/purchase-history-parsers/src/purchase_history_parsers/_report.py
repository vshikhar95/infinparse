"""Value-free audit for one invocation. Never include exception text or a path."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ExtractionReport:
    records: int | None
    expected: int | None
    outcome: str


def inspect_file(
    reader: Callable[..., Iterable[Any]], path, *, expected: int | None = None, **kwargs
) -> ExtractionReport:
    """Read with the same adapter used for import. Supply an independent row count where available."""
    if expected is not None and (type(expected) is not int or expected < 0):
        raise ValueError("expected must be a nonnegative count")
    try:
        count = sum(1 for _ in reader(path, **kwargs))
    except Exception:  # noqa: BLE001 - sanitise third-party parser failures at this API boundary
        return ExtractionReport(None, expected, "rejected")
    if expected is None:
        return ExtractionReport(count, None, "uncounted" if count else "empty")
    return ExtractionReport(count, expected, "count matched" if count == expected else "count mismatch")


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    order: int = 0
    widget: int = 0
    blocking: bool = False
    member: int = 0
    row: int = 0
    column: int = 0


@dataclass(frozen=True, slots=True)
class ReadResult:
    records: tuple[Any, ...] = field(repr=False)
    coverage: str
    issues: tuple[Finding, ...] = ()
