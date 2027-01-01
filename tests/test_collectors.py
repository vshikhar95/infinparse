"""The browser exporters' data-shaping code, run in node, must produce what the parsers read."""

import json
import shutil
import subprocess
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from purchase_history_parsers import blinkit, google_play, humble, steam

EXPORTERS = Path(__file__).parent.parent / "collectors" / "browser"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# one /api/v1/order/<gamekey> response, trimmed to the fields the exporter reads (values invented)
API_ORDER = {
    "created": "2026-01-05T10:00:00",
    "amount_spent": 12.49,
    "total": 12.49,
    "currency": "USD",
    "product": {"human_name": "Humble Test Bundle", "category": "bundle"},
    "subproducts": [{"human_name": "Game One"}, {"human_name": "Game Two"}],
    "is_giftee": False,
    "claimed": True,
    "gamekey_secret_field": "never copied",
}


def node(script):
    return subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout


def test_humble_export_is_what_the_parser_reads(tmp_path):
    out = node(f"""
        const {{ orderId, toRecord }} = require({json.dumps(str(EXPORTERS / "humble.user.js"))});
        orderId("SECRETGAMEKEY").then(id => console.log(JSON.stringify([toRecord({json.dumps(API_ORDER)}, id)])));""")
    records = json.loads(out)
    assert "SECRETGAMEKEY" not in out and "never copied" not in out
    assert len(records[0]["id"]) == 16
    (tmp_path / "humble_orders.json").write_text(out)
    [p] = humble.parse(tmp_path / "humble_orders.json")
    assert (p.order_id, p.date, p.amount, p.currency, " | ".join(i.name for i in p.items)) == (
        records[0]["id"],
        date(2026, 1, 5),
        D("12.49"),
        "USD",
        "Game One | Game Two",
    )


def test_humble_order_ids_are_stable_hashes():
    script = f"""const {{ orderId }} = require({json.dumps(str(EXPORTERS / "humble.user.js"))});
        Promise.all([orderId("K1"), orderId("K1"), orderId("K2")]).then(ids => console.log(JSON.stringify(ids)));"""
    a, b, c = json.loads(node(script))
    assert a == b != c


@pytest.mark.parametrize("script", sorted(p.name for p in EXPORTERS.glob("*.user.js")))
def test_exporter_is_valid_javascript(script):
    subprocess.run(["node", "--check", str(EXPORTERS / script)], check=True)


STEAM_ROW = (
    '<tr class="wallet_table_row " onclick="location.href=\'x?transid=111\'"><td class="wht_date">1 Oct, 2026</td>'
    '<td class="wht_items "><div>Fake Game</div></td><td class="wht_type "><div>Purchase</div>'
    '<div class="wth_payment">Visa **11</div></td><td class="wht_total "> ₹ 1,500 </td>'
    '<td class="wht_wallet_change"></td></tr>'
)


def test_steam_export_keeps_only_history_rows(tmp_path):
    script = f"""const {{ buildExport }} = require({json.dumps(str(EXPORTERS / "steam.user.js"))});
        process.stdout.write(buildExport([{json.dumps(STEAM_ROW)}]));"""
    out = node(script)
    assert "PERSONAL DATA" in out and "<script" not in out
    (tmp_path / "steam.html").write_text(out)
    [p] = steam.parse(tmp_path / "steam.html")
    assert (p.order_id, " | ".join(i.name for i in p.items), p.amount) == ("111:purchase", "Fake Game", D(1500))


def test_google_play_export_keeps_only_order_lines(tmp_path):
    page_text = "Account\nsomeone@example.com\nOrder history\nFake Game Pass\n1 Oct 2026\n₹1,299.00\nDemo App Pro\nRefunded\n19 Sept 2026\n₹99.00\nHelp\nSigned in as x@example.com"
    script = f"""const {{ buildExport }} = require({json.dumps(str(EXPORTERS / "google_play.user.js"))});
        process.stdout.write(buildExport({json.dumps(page_text)}));"""
    out = node(script)
    assert "PERSONAL DATA" in out and "@" not in out and "<script" not in out
    (tmp_path / "play.html").write_text(out)
    rows = google_play.parse(tmp_path / "play.html")
    assert [(" | ".join(i.name for i in p.items), p.amount, p.status == "refunded") for p in rows] == [
        ("Fake Game Pass", D("1299.00"), False),
        ("Demo App Pro", D("99.00"), True),
    ]


# one order from /v1/layout/order_history and its /v1/layout/order_details_v2, trimmed to what the exporter reads (invented)
BLINKIT_LIST = {
    "data": {
        "items": [
            {
                "tracking": {
                    "common_attributes": {
                        "order_id": "ORD1",
                        "order_status": "DELIVERED",
                        "deeplink": "blinkit://order?cart_id=777",
                    }
                },
                "data": {"subtitle": {"text": "₹150 • 01 Mar 2024"}},
            }
        ]
    }
}
BLINKIT_DETAIL = {
    "response": {
        "snippets": [
            {
                "widget_type": "image_text_snippet_type_30",
                "data": {
                    "title": {"text": "Test Milk 500ml"},
                    "subtitle1": {"text": "500 ml x 2"},
                    "subtitle3": {"text": "~~₹60~~ ₹100"},
                },
            },
            {
                "widget_type": "cart_bill_item",
                "data": {"left_header": {"text": "Bill total"}, "right_header": {"text": "₹150"}},
            },
            {"widget_type": "text", "data": {"title": {"text": "Paid via Card (XXXX XXXX 4111)"}}},
            {
                "widget_type": "text",
                "data": {"title": {"text": "Deliver to"}, "subtitle1": {"text": "1 Fake Street, Nowhere 400001"}},
            },
        ]
    }
}


def test_blinkit_export_masks_card_and_is_what_the_parser_reads(tmp_path):
    out = node(f"""
        const {{ captureOrder, envelope }} = require({json.dumps(str(EXPORTERS / "blinkit.user.js"))});
        console.log(JSON.stringify(envelope([captureOrder({json.dumps(BLINKIT_LIST)}, {json.dumps(BLINKIT_DETAIL)})], 0)));""")
    assert "4111" not in out and "Fake Street" not in out and "400001" not in out
    (tmp_path / "blinkit_orders.json").write_text(out)
    [p] = blinkit.parse(tmp_path / "blinkit_orders.json")
    assert p.items[0].quantity == 2
    assert (p.order_id, p.date, p.amount, p.payments[0].method, " | ".join(i.name for i in p.items)) == (
        "ORD1",
        date(2024, 3, 1),
        D(150),
        "Card",
        "Test Milk 500ml",
    )


@pytest.mark.parametrize(
    "script,host",
    [
        ("steam.user.js", "store.steampowered.com"),
        ("google_play.user.js", "play.google.com"),
        ("humble.user.js", "www.humblebundle.com"),
        ("blinkit.user.js", "blinkit.com"),
    ],
)
def test_exporter_header_stays_least_privilege(script, host):
    header = (EXPORTERS / script).read_text().split("// ==/UserScript==")[0]
    grants = [line.split(None, 2)[2].strip() for line in header.splitlines() if line.startswith("// @grant")]
    matches = [line.split(None, 2)[2].strip() for line in header.splitlines() if line.startswith("// @match")]
    assert grants == ["none"]  # no GM_xmlhttpRequest: it could send data to another site
    assert "@connect" not in header and "@require" not in header
    assert matches and all(m.startswith(f"https://{host}/") for m in matches)


def test_capture_replays_unknown_and_excluded_slots(tmp_path):
    detail = json.loads(json.dumps(BLINKIT_DETAIL))
    snippets = detail["response"]["snippets"]
    snippets.append({"widget_type": "future", "data": {"private": "SECRET"}})
    snippets[0]["data"]["new_field"] = {"text": "PRIVATE"}
    out = node(f"""
        const {{captureOrder,envelope}} = require({json.dumps(str(EXPORTERS / "blinkit.user.js"))});
        console.log(JSON.stringify(envelope([captureOrder({json.dumps(BLINKIT_LIST)}, {json.dumps(detail)})], 1)));""")
    assert not any(value in out for value in ("PRIVATE", "SECRET", "4111", "Fake Street", "deeplink"))
    assert "~~₹60~~ ₹100" in out and "500 ml x 2" in out
    assert not {"date", "items", "total", "currency"} & json.loads(out)["orders"][0].keys()
    path = tmp_path / "orders.json"
    path.write_text(out)
    report = blinkit.parse_with_report(path)
    assert report.coverage == "warning"
    assert [(f.code, f.widget) for f in report.issues] == [
        ("unknown_list", 0), ("unknown_fields", 1), ("unknown_widget", 5)
    ]
    assert report.records[0].items[0].line_total == D(100)
    assert report.records[0].items[0].list_price == D(60)
    assert report == blinkit.parse_with_report(path)
    with pytest.warns(UserWarning):
        assert blinkit.parse(path)[0].order_id == "ORD1"


def test_capture_rejects_unsafe_pagination_and_missing_detail():
    script = f"""
        const {{captureOrder,exportOrders}} = require({json.dumps(str(EXPORTERS / "blinkit.user.js"))});
        const assert = require("node:assert/strict");
        global.localStorage = {{}};
        global.sessionStorage = {{}};
        let calls = 0;
        global.fetch = async () => {{
          ++calls;
          return {{ok:true, json:async()=>({{response:{{snippets:[],pagination:{{next_url:"https://example.invalid/"}}}}}})}};
        }};
        assert.throws(()=>captureOrder({{}},{{}}));
        assert.rejects(exportOrders(), /Unexpected endpoint/).then(()=>assert.equal(calls,1));"""
    node(script)


def test_offline_browser_download_to_reader(tmp_path):
    page = {"response": {"snippets": [dict(BLINKIT_LIST, widget_type="order_history_container_vr")]}}
    out = node(f"""
        const {{exportOrders}} = require({json.dumps(str(EXPORTERS / "blinkit.user.js"))});
        const assert = require('node:assert/strict');
        global.localStorage = {{authKey:"never-save-this"}};
        global.sessionStorage = {{}};
        global.setTimeout = fn => fn();
        console.log = () => {{}};
        const responses = [{json.dumps(page)}, {json.dumps(BLINKIT_DETAIL)}];
        global.fetch = async (url, init) => {{
            assert.equal(url.origin, 'https://blinkit.com');
            assert.equal(init.redirect, 'error');
            return {{ok:true, json: async () => responses.shift()}};
        }};
        let file;
        URL.createObjectURL = blob => {{file = blob; return 'blob:test'}};
        global.document = {{ createElement: () => ({{click() {{}}}}) }};
        exportOrders().then(async n => {{
            assert.equal(n, 1);
            assert.equal(responses.length, 0);
            process.stdout.write(await file.text());
        }});""")
    assert "never-save-this" not in out and "Fake Street" not in out and "4111" not in out
    path = tmp_path / "orders.json"
    path.write_text(out)
    result = blinkit.parse_with_report(path)
    assert result.coverage == "captured_slots_checked"
    assert result.records[0].amount == D(150)
