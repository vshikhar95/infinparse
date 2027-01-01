import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from purchase_history_parsers import parser

FIX = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("source,name", [
    ("playstation", "psn/paid_card.html"),
    ("humble", "humble_orders.json"),
    ("google_play", "google_play.html"),
])
def test_report_keeps_records(source, name):
    reader = parser(source)
    report = reader.parse_with_report(FIX / name)
    assert not report.issues and list(report.records) == reader.parse(FIX / name)


def test_unknown_json_field_and_duplicates(tmp_path):
    path = tmp_path / "export.json"
    first = json.loads((FIX / "humble_orders.json").read_text())[0]
    path.write_text(json.dumps([dict(first, PRIVATE="secret")]))
    report = parser("humble").parse_with_report(path)
    assert report.coverage == "warning" and report.issues[0].order == 1
    assert "PRIVATE" not in repr(report) and "secret" not in repr(report)
    path.write_text(json.dumps([first, first]))
    assert parser("humble").parse_with_report(path).coverage == "failed"


@pytest.mark.parametrize("source", ["amazon", "amazon_subscriptions"])
def test_unknown_archive_member(tmp_path, source):
    path = tmp_path / "export.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("private.csv", "unrecognised")
    result = parser(source).parse_with_report(path)
    assert result.issues[0].member == 1 and result.coverage == "failed"
    assert "private" not in repr(result)


def test_unrecognised_steam_transaction(tmp_path):
    path = tmp_path / "export.html"
    path.write_text('<table class="wallet_history_table"><tr><td class="wht_total">₹50</td></tr></table>')
    report = parser("steam").parse_with_report(path)
    assert report.coverage == "failed" and report.issues[0].row == 1
