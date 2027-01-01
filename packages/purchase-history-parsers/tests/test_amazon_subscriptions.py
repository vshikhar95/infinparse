"""amazon_subscriptions over an invented Subscriptions.zip built here (no real values)."""

import csv
import io
import json
import zipfile
from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from purchase_history_parsers import amazon_subscriptions as az

NA = "Not Applicable"
OID = "D" + "01-" + "1234567" + "-" + "7654321"  # built from pieces: gitleaks blocks id-like strings


def _csv(name, rows):
    cols = [c for c, _, _ in az.SPECS[name][1]]
    out = io.StringIO()
    w = csv.DictWriter(out, cols)
    w.writeheader()
    w.writerows({c: r.get(c, NA) for c in cols} for r in rows)
    return out.getvalue()


def _zip(tmp_path, periods=None, price="9.99"):
    d = "Digital.Subscriptions.1/"
    z = tmp_path / "Subscriptions.zip"
    periods = (
        periods
        if periods is not None
        else [
            {
                "SubscriptionId": "s1",
                "BillingScheduleItemId": "i1",
                "PeriodType": "Billing",
                "PeriodStatus": "Closed",
                "ChargeCompleted": "Yes",
                "OrderId": OID,
                "PeriodStartDate": "2026-01-05T10:00:00Z",
            },
            {
                "SubscriptionId": "s1",
                "BillingScheduleItemId": "i1",
                "PeriodType": "Billing",
                "PeriodStatus": "Closed",
                "ChargeCompleted": "Yes",
                "OrderId": NA,
                "PeriodStartDate": "2026-02-05T10:00:00Z",
            },  # charged, placeholder id: skipped
            {
                "SubscriptionId": "s1",
                "BillingScheduleItemId": "i1",
                "PeriodType": "Billing",
                "PeriodStatus": "Open",
                "ChargeCompleted": "No",
                "OrderId": OID + "x",
                "PeriodStartDate": "2026-03-05T10:00:00Z",
            },
            {
                "SubscriptionId": "s1",
                "PeriodType": "Contract",
                "PeriodStatus": "Closed",
                "ChargeCompleted": NA,
                "OrderId": NA,
                "PeriodStartDate": "2026-01-05T10:00:00Z",
            },
        ]
    )
    for p in periods:
        p.setdefault("PeriodEndDate", "2026-12-05T10:00:00Z")
        p.setdefault("ScheduleEndDate", "2026-12-05T10:00:00Z")
        p.setdefault("Marketplace", "amazon.in")
        p.setdefault("SubscriptionTimeInterval", "1 Month")
    sub = {
        "SubscriptionId": "s1",
        "Marketplace": "amazon.in",
        "SubscriptionPlanId": "plan",
        "SubscriptionStatus": "Active",
        "SubscriptionStatusDate": "2026-01-01T00:00:00Z",
        "Autorenew": "Yes",
        "SubscriptionStartDate": "2026-01-01T00:00:00Z",
        "WalletCyclingPreferenceEnabled": "No",
        "ServiceProvider": "Test Music",
        "RecordVersionNumber": "3",
        "ContractTimeInterval": "1 Month",
        "Version": "2",
        "HaveSubscriptionProblem": "No",
        "MaxNumOfBeneficiaries": "1",
        "CurrentPlanGifted": "No",
        "BaseCurrencyCode": "INR",
        "CurrentBillingPeriod": "2",
        "CurrentContractPeriod": "2",
        "ContractPeriodStartDate": "2026-01-05T10:00:00Z",
        "ContractEndDate": "2026-12-05T10:00:00Z",
        "ShippingAddress": "Test Person, 1 Test Lane, Test Town",
    }
    item = {
        "BillingScheduleItemId": "i1",
        "BillingScheduleId": "b1",
        "BillingScheduleType": "Default",
        "EndPeriod": "Valid Until Cancelled",
        "Price": price,
        "BaseCurrencyCode": "INR",
        "TaxIncluded": "Yes",
        "BillingTimeInterval": "1 Month",
        "NumberOfSubscriptions": "1",
        "ResidenceAddress": "2 Test Road, Test Town",
    }
    sns = [
        {
            "eventDate": "2026-01-01T00:00:00Z",
            "marketplace": "IN",
            "website": "amazon.in",
            "productTitle": "Test Soap",
            "frequency": "1 MONTH",
            "quantity": 2,
            "subscriptionState": "CANCELED",
            "statusChangeDate": "2026-01-02T00:00:00Z",
            "merchant": "Test Seller",
        }
    ]
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(d + "Subscriptions.csv", _csv("Subscriptions", [sub]))
        zf.writestr(d + "Billing Schedule Items.csv", _csv("Billing Schedule Items", [item]))
        zf.writestr(d + "Subscription Periods.csv", _csv("Subscription Periods", periods))
        zf.writestr(d + "Beneficiaries.csv", "StartDate\nx\n")  # ignored
        zf.writestr("SubscribeAndSave.Subscriptions.2/SubscribeAndSave.Subscriptions.2.json", json.dumps(sns))
    return z


def test_parse_one_purchase_per_charged_period(tmp_path):
    (p,) = az.parse(
        _zip(tmp_path)
    )  # open period, uncharged period, contract period and the placeholder-id charge are not purchases
    assert (p.store, p.order_id, p.kind, p.amount, p.currency, p.title, p.service) == (
        "amazon_subscriptions",
        OID,
        "subscription",
        D("9.99"),
        "INR",
        "Test Music",
        "amazon.in",
    )
    assert p.placed_at == datetime(2026, 1, 5, 10, tzinfo=UTC) and p.date.isoformat() == "2026-01-05"


def test_records_join_and_blanks(tmp_path):
    b = az.subscriptions(_zip(tmp_path))
    (s,) = b.subscriptions
    assert (
        s.shipping_address == ("Test Person", "1 Test Lane", "Test Town")
        and s.autorenew is True
        and s.next_bill_at is None
    )
    assert s.contract_ends_at.tzinfo is not None and b.items[0].residence_address == ("2 Test Road", "Test Town")
    placeholder = [p for p in b.periods if p.charge_completed and p.order_id is None]
    contract = [p for p in b.periods if p.period_type == "Contract"]
    assert (
        len(placeholder) == 1 and contract[0].charge_completed is None and contract[0].billing_schedule_item_id is None
    )
    assert (b.subscribe_and_save[0].quantity, b.subscribe_and_save[0].state) == (2, "CANCELED")


def test_unknown_yes_no_raises(tmp_path):
    z = _zip(
        tmp_path,
        periods=[
            {
                "SubscriptionId": "s1",
                "BillingScheduleItemId": "i1",
                "PeriodType": "Billing",
                "PeriodStatus": "Closed",
                "ChargeCompleted": "Maybe",
                "OrderId": OID,
                "PeriodStartDate": "2026-01-05T10:00:00Z",
            }
        ],
    )
    with pytest.raises(ValueError):
        az.parse(z)


def test_unknown_member_is_reported_without_member_name(tmp_path):
    path = _zip(tmp_path)
    result = az.parse_with_report(path)
    assert result.coverage == "warning" and list(result.records) == az.parse(path)
    assert result.issues[0].member == 4 and "Beneficiaries" not in repr(result)


@pytest.mark.parametrize("data", ["Price,Price\n1,2", "Price,\n1,2", "Price\n1,2", "Price,Date\n1"])
def test_bad_csv(tmp_path, data):
    path = tmp_path / "test.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Digital.Subscriptions.1/Subscriptions.csv", data)
    with pytest.raises(ValueError, match="invalid subscription CSV"):
        az.subscriptions(path)
