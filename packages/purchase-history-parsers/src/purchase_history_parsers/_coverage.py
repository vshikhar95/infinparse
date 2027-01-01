"""Structural evidence separate from document content. Never expose source text in findings."""

import json
import re
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup

from ._report import Finding, ReadResult


def archive(path, issues, source):
    from . import amazon, amazon_subscriptions

    with ZipFile(path) as file:
        seen = set()
        for index, info in enumerate(file.infolist(), 1):
            if info.is_dir():
                continue
            name = info.filename
            if name in seen:
                issues.append(Finding("duplicate_member", blocking=True, member=index))
            seen.add(name)
            if source == "amazon":
                known = name in {amazon.ORDERS, amazon.DIGITAL, amazon.REFUNDS}
            else:
                match = amazon_subscriptions.MEMBER.match(name)
                known = bool(match and (match["json"] or (match["bill"] or match["csv"]) in amazon_subscriptions.SPECS))
            if not known:
                issues.append(Finding("unknown_member", member=index))
    return "archive_members_checked", None


def inventory(path, source, issues):
    if source in {"amazon", "amazon_subscriptions"}:
        return archive(path, issues, source)
    text = Path(path).read_text(encoding="utf-8")
    if source == "humble":
        allowed = {"id", "created", "amount_spent", "total", "currency", "product", "category", "items", "is_giftee", "claimed"}
        orders = json.loads(text)
        seen = set()
        for n, order in enumerate(orders, 1):
            if order.keys() - allowed:
                issues.append(Finding("unknown_fields", order=n))
            if order["id"] in seen:
                issues.append(Finding("duplicate_order", order=n, blocking=True))
            seen.add(order["id"])
        return "rows_and_columns_checked", len(orders)
    soup = BeautifulSoup(text, "html.parser")
    if source == "steam":
        rows = soup.select("table.wallet_history_table tr")
        expected = 0
        for n, row in enumerate(rows, 1):
            if not row.find("td") or not row.get_text(strip=True):
                continue
            if not row.select_one(".wht_total"):
                issues.append(Finding("unknown_section", row=n))
                continue
            expected += 1
            if "wallet_table_row" not in row.get("class", []) or not row.select_one(".wht_type"):
                issues.append(Finding("unreadable_row", row=n, blocking=True))
        return "table_rows_checked", expected
    for node in soup(["script", "style"]):
        node.decompose()
    if source == "google_play":
        lines = [line.strip() for line in (soup.body or soup).get_text("\n").splitlines() if line.strip()]
        start = lines.index("Order history") + 1
        return "record_count_checked", sum(line.startswith("₹") for line in lines[start:])
    if source == "amazon_email":
        from .amazon_email import ORDER_ID, _Text

        body = _Text()
        body.feed(text)
        ids = set()
        for pos, line in enumerate(body.lines):
            if line == "Order #":
                if pos + 1 >= len(body.lines) or not ORDER_ID.fullmatch(body.lines[pos + 1]):
                    raise ValueError("invalid Amazon order marker")
                ids.add(body.lines[pos + 1])
        return "receipt_markers_checked", len(ids)
    patterns = {
        "steam_email": r"Invoice:\s*\d+",
        "google_play_email": r"Order number:\s*[A-Z]{3,4}\.",
        "playstation": r"Order Number:\s*\d+",
        "swiggy_email": r"BILL DETAILS|Order Summary",
    }
    return "receipt_markers_checked", len(re.findall(patterns[source], soup.get_text(" ", strip=True)))


def checked(reader, path, source) -> ReadResult:
    issues: list[Finding] = []
    try:
        scope, expected = inventory(path, source, issues)
        if not any(f.blocking for f in issues):
            records = tuple(reader(path))
            if expected is not None and len(records) != expected:
                issues.append(Finding("row_count_mismatch", blocking=True))
            elif not records and source != "amazon_subscriptions":
                issues.append(Finding("no_records", blocking=True))
            else:
                return ReadResult(records, "warning" if issues else scope, tuple(issues))
    except (OSError, MemoryError, ImportError):
        raise
    except Exception:  # noqa: BLE001 - sanitise third-party parser failures at this API boundary
        issues.append(Finding("invalid_layout_or_values", blocking=True))
    return ReadResult((), "failed", tuple(issues))
