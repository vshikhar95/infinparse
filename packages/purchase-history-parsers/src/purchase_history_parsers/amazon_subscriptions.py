"""Amazon: the 'Request your data' Subscriptions export (Subscriptions.zip), read in place.

`subscriptions(path)` returns every printed column of the files that describe subscriptions as typed records (purchase_models):
Subscriptions.csv, Billing Schedules.csv, Billing Schedule Items.csv, Subscription Periods.csv, Subscription Status History.csv,
Subscription Problems.csv, Billing and Refunds Data.csv (addresses and payment instruments as printed, split at commas) and the
Subscribe & Save json. One `_read` over the zip; the export has one Digital.Subscriptions.N folder per marketplace group, all merged.
"Not Applicable" / "Not Available" are the export's blanks and become None. Not captured: Beneficiaries.csv (no key to join it to a
subscription), CustomerCommunicationExperience.Preferences and Subscriptions.PrimeTransition (not purchase data).

`parse(path)` gives one Purchase per charged billing period (PeriodType Billing, ChargeCompleted Yes, a real OrderId), amount = the
Price of the period's Billing Schedule Item, kind "subscription". Charged periods the export gives no order id (placeholder
OrderId) are skipped: a Purchase needs a key, and the Billing and Refunds rows that may belong to them cannot be tied to a period."""

import csv
import io
import json
import re
import zipfile
from datetime import datetime
from decimal import Decimal
from typing import NamedTuple

from .models import (
    BillingSchedule,
    BillingScheduleItem,
    Item,
    OrderStatus,
    Purchase,
    SubscribeAndSave,
    Subscription,
    SubscriptionPeriod,
    SubscriptionProblem,
    SubscriptionStatusChange,
    SubscriptionTransaction,
)

MAX_MEMBER_BYTES = 200 * 1024 * 1024
BLANK = {"", "Not Applicable", "Not Available"}
MEMBER = re.compile(
    r"^(?:Digital\.Subscriptions\.\d+/(?P<csv>[^/]+)\.csv|Subscriptions\.Digital-Billing-And-Refunds\.\d+/(?P<bill>Billing and Refunds Data)\.csv"
    r"|SubscribeAndSave\.Subscriptions\.\d+/[^/]+\.(?P<json>json))$"
)


def _s(v):
    return None if v in BLANK else v


def _dt(v):
    return None if v in BLANK else datetime.fromisoformat(v)  # "...Z": aware


def _num(v):
    return None if v in BLANK else Decimal(v.replace(",", ""))


def _int(v):
    return None if v in BLANK else int(v)


def _yn(v):
    if v in BLANK:
        return None
    if v not in ("Yes", "No"):
        raise ValueError("expected Yes or No")
    return v == "Yes"


def _parts(v):
    return () if v in BLANK else tuple(p for x in v.split(",") if (p := x.strip()))


# record class -> csv file; per field (csv column, field, converter). A missing column raises: the export changed shape.
SPECS = {
    "Subscriptions": (
        Subscription,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("BaseSubscriptionId", "base_subscription_id", _s),
            ("ShippingAddress", "shipping_address", _parts),
            ("Marketplace", "marketplace", _s),
            ("SubscriptionPlanId", "plan_id", _s),
            ("SubscriptionStatus", "status", _s),
            ("SubscriptionStatusDate", "status_at", _dt),
            ("ActivePaymentPlanId", "active_payment_plan_id", _s),
            ("Autorenew", "autorenew", _yn),
            ("SubscriptionStartDate", "started_at", _dt),
            ("WalletCyclingPreferenceEnabled", "wallet_cycling_enabled", _yn),
            ("ServiceProvider", "service_provider", _s),
            ("RecordVersionNumber", "record_version", _int),
            ("ContractTimeInterval", "contract_interval", _s),
            ("Version", "version", _int),
            ("HaveSubscriptionProblem", "has_problem", _yn),
            ("MaxNumOfBeneficiaries", "max_beneficiaries", _int),
            ("ScheduledResumeDateForPausedSubscription", "scheduled_resume_at", _dt),
            ("CurrentPlanGifted", "plan_gifted", _yn),
            ("BillingScheduleId", "billing_schedule_id", _s),
            ("NextBillDate", "next_bill_at", _dt),
            ("NextBillAmount", "next_bill_amount", _num),
            ("BaseCurrencyCode", "currency", _s),
            ("CurrentBillingPeriod", "current_billing_period", _int),
            ("BillingPeriodStartDate", "billing_period_started_at", _dt),
            ("CurrentContractPeriod", "current_contract_period", _int),
            ("ContractPeriodStartDate", "contract_period_started_at", _dt),
            ("ContractEndDate", "contract_ends_at", _dt),
        ],
    ),
    "Billing Schedules": (
        BillingSchedule,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("BillingScheduleId", "billing_schedule_id", _s),
            ("SubscriptionPlanId", "plan_id", _s),
            ("PlanStartDate", "plan_started_at", _dt),
            ("PlanEndDate", "plan_ended_at", _dt),
            ("PlanSelectRequestDate", "plan_selected_at", _dt),
            ("IsPlanUnused", "plan_unused", _yn),
            ("RecordVersionNumber", "record_version", _int),
            ("ContractTimeInterval", "contract_interval", _s),
            ("CountryOfResidence", "country_of_residence", _s),
            ("IsPlanGifted", "plan_gifted", _yn),
            ("PlanType", "plan_type", _s),
            ("IsPrepaid", "prepaid", _yn),
            ("SubscriptionAcquiredChannel", "acquired_channel", _s),
            ("TaxRateClass", "tax_rate_class", _s),
            ("IsAudibleDescriptor", "audible_descriptor", _yn),
            ("SellerOfRecord", "seller_of_record", _s),
            ("Merchant", "merchant", _s),
        ],
    ),
    "Billing Schedule Items": (
        BillingScheduleItem,
        [
            ("BillingScheduleItemId", "item_id", _s),
            ("BillingScheduleId", "billing_schedule_id", _s),
            ("BillingScheduleType", "schedule_type", _s),
            ("StartPeriod", "start_period", _s),
            ("EndPeriod", "end_period", _s),
            ("Price", "price", _num),
            ("BaseCurrencyCode", "currency", _s),
            ("TaxIncluded", "tax_included", _yn),
            ("BillingTimeInterval", "billing_interval", _s),
            ("ResidenceAddress", "residence_address", _parts),
            ("BrasilTax", "brasil_tax", _s),
            ("NumberOfSubscriptions", "number_of_subscriptions", _int),
        ],
    ),
    "Subscription Periods": (
        SubscriptionPeriod,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("BillingScheduleItemId", "billing_schedule_item_id", _s),
            ("PeriodType", "period_type", _s),
            ("PeriodStatus", "status", _s),
            ("PeriodStartDate", "starts_at", _dt),
            ("PeriodEndDate", "ends_at", _dt),
            ("ScheduleEndDate", "schedule_ends_at", _dt),
            ("Marketplace", "marketplace", _s),
            ("SubscriptionTimeInterval", "interval", _s),
            ("ChargeCompleted", "charge_completed", _yn),
            ("OrderId", "order_id", _s),
        ],
    ),
    "Subscription Status History": (
        SubscriptionStatusChange,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("SubscriptionStatusStartDate", "starts_at", _dt),
            ("SubscriptionStatusEndDate", "ends_at", _dt),
            ("StatusTransitionReason", "reason", _s),
            ("SubscriptionStatus", "status", _s),
        ],
    ),
    "Subscription Problems": (
        SubscriptionProblem,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("SubscriptionProblem", "problem", _s),
            ("ProblemStatus", "status", _s),
            ("CustomerActionDueDate", "customer_action_due_at", _dt),
            ("BillingPeriodNumber", "billing_period_number", _int),
            ("FulfillmentPeriodNumber", "fulfillment_period_number", _int),
            ("ProblemType", "problem_type", _s),
        ],
    ),
    "Billing and Refunds Data": (
        SubscriptionTransaction,
        [
            ("SubscriptionId", "subscription_id", _s),
            ("Marketplace", "marketplace", _s),
            ("SubscriptionTransactionId", "transaction_id", _s),
            ("RelatedSubscriptionTransactionId", "related_transaction_id", _s),
            ("TransactionStatus", "status", _s),
            ("StatusLastUpdatedDate", "status_updated_at", _dt),
            ("TransactionCreationDate", "created_at", _dt),
            ("TotalTransactionAmount", "amount", _num),
            ("BaseCurrencyCode", "currency", _s),
            ("TransactionType", "transaction_type", _s),
            ("TransactionReason", "reason", _s),
            ("CancellationRequested", "cancellation_requested", _yn),
            ("BillingAddress", "billing_address", _parts),
            ("PaymentInstruments", "payment_instruments", _parts),
            ("RefundToGiftCard", "refund_to_gift_card", _yn),
            ("SubscriptionTransactionItemId", "item_id", _s),
            ("RelatedSubscriptionTransactionItemId", "related_item_id", _s),
            ("SubscriptionChargeType", "charge_type", _s),
            ("WhenToBill", "when_to_bill", _s),
            ("PaymentStatus", "payment_status", _s),
            ("RecordVersionNumber", "record_version", _s),
        ],
    ),
}
BUNDLE_FIELD = {
    "Subscriptions": "subscriptions",
    "Billing Schedules": "schedules",
    "Billing Schedule Items": "items",
    "Subscription Periods": "periods",
    "Subscription Status History": "status_changes",
    "Subscription Problems": "problems",
    "Billing and Refunds Data": "transactions",
}


class Bundle(NamedTuple):
    subscriptions: tuple[Subscription, ...]
    schedules: tuple[BillingSchedule, ...]
    items: tuple[BillingScheduleItem, ...]
    periods: tuple[SubscriptionPeriod, ...]
    status_changes: tuple[SubscriptionStatusChange, ...]
    problems: tuple[SubscriptionProblem, ...]
    transactions: tuple[SubscriptionTransaction, ...]
    subscribe_and_save: tuple[SubscribeAndSave, ...]


def _read(path) -> Bundle:
    got: dict[str, list] = {f: [] for f in Bundle._fields}
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            m = MEMBER.match(info.filename)
            if not m:
                continue
            if info.file_size > MAX_MEMBER_BYTES:
                raise ValueError(f"{info.filename.rsplit('/', 1)[-1]} in the zip is too large to be an Amazon export")
            if m["json"]:
                got["subscribe_and_save"] += [
                    SubscribeAndSave(
                        event_at=datetime.fromisoformat(r["eventDate"]),
                        marketplace=r["marketplace"],
                        website=r["website"],
                        product_title=r["productTitle"],
                        frequency=r["frequency"],
                        quantity=r["quantity"],
                        state=r["subscriptionState"],
                        status_changed_at=datetime.fromisoformat(r["statusChangeDate"]),
                        merchant=_s(r["merchant"]),
                    )
                    for r in json.load(z.open(info))
                ]
                continue
            name = m["bill"] or m["csv"]
            if name not in SPECS:  # Beneficiaries, README ...
                continue
            cls, spec = SPECS[name]
            reader = csv.DictReader(io.TextIOWrapper(z.open(info), "utf-8-sig"), strict=True)
            header = reader.fieldnames
            if not header or any(not col.strip() for col in header) or len(set(header)) != len(header):
                raise ValueError("invalid subscription CSV header")
            for r in reader:
                if None in r or None in r.values():
                    raise ValueError("invalid subscription CSV row")
                got[BUNDLE_FIELD[name]].append(cls(**{f: conv(r[col]) for col, f, conv in spec}))
    if not any(got.values()):
        raise ValueError("no supported subscription data")
    return Bundle(**{k: tuple(v) for k, v in got.items()})


def subscriptions(path) -> Bundle:
    return _read(path)


def parse(path):
    b = _read(path)
    price = {i.item_id: i for i in b.items}
    subs = {s.subscription_id: s for s in b.subscriptions}
    out = []
    for p in b.periods:
        if p.period_type != "Billing" or not p.charge_completed or p.order_id is None:
            continue
        if p.billing_schedule_item_id is None:
            raise ValueError("missing schedule item ID")
        item, sub = price[p.billing_schedule_item_id], subs[p.subscription_id]
        out.append(
            Purchase(
                store="amazon_subscriptions",
                order_id=p.order_id,
                date=p.starts_at.date(),
                placed_at=p.starts_at,
                kind="subscription",
                status=OrderStatus.COMPLETED,
                amount=item.price,
                currency=item.currency,
                title=sub.service_provider,
                service=sub.marketplace,
                items=(Item(name=sub.service_provider),),
            )
        )
    return out


def parse_with_report(path):
    from ._coverage import checked

    return checked(parse, path, "amazon_subscriptions")
