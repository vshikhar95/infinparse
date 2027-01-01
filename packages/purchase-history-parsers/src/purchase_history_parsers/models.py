"""Strict order, payment and subscription records."""

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, TypeVar, dataclass_transform

import pydantic.dataclasses
from pydantic import AwareDatetime, ConfigDict, Field, StringConstraints

T = TypeVar("T")


@dataclass_transform(frozen_default=True, kw_only_default=True)
def record(cls: type[T]) -> type[T]:
    """No field values in repr or validation messages. Reject unknown fields."""
    return pydantic.dataclasses.dataclass(
        cls,
        repr=False,
        frozen=True,
        slots=True,
        kw_only=True,
        config=ConfigDict(strict=True, hide_input_in_errors=True, extra="forbid"),
    )


NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
Money = Annotated[Decimal, Field(allow_inf_nan=False)]  # never float; scale is kept (the id hash uses str(Decimal))
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]  # ISO 4217
Last4 = Annotated[
    str, StringConstraints(min_length=1, max_length=4)
]  # max 4: header PII guard; digits-only not enforced (meta() placeholders)


class OrderStatus(StrEnum):
    COMPLETED = "completed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"
    PENDING = "pending"
    DECLINED = "declined"


@record
class Identity:
    """Private printed identity. Never log these values."""

    holder_name: NonEmptyStr | None = None
    address: tuple[NonEmptyStr, ...] = ()  # printed lines, in order
    account_number: NonEmptyStr | None = None  # as printed, masked or not
    card_number: NonEmptyStr | None = None  # as printed, masked or not
    customer_id: NonEmptyStr | None = None  # CRN / customer / client / folio-holder id as labelled
    pan: NonEmptyStr | None = None
    phone: NonEmptyStr | None = None
    email: NonEmptyStr | None = None


CardSuffix = Annotated[str, StringConstraints(pattern=r"^\d{1,4}$")]  # last digits only (Steam prints 2)


@record
class Item:
    name: NonEmptyStr  # as printed, no "xn"
    components: tuple[NonEmptyStr, ...] = ()
    printed_title: NonEmptyStr | None = None
    quantity: Money | None = None
    unit_price: Money | None = None
    list_price: Money | None = None
    discount: Money | None = None
    line_total: Money | None = None
    status: OrderStatus | None = None  # cancelled items are excluded from sums and amount
    sku: NonEmptyStr | None = None
    shipped_on: dt.date | None = None
    shipping: Money | None = None
    shipment_subtotal: Money | None = None
    shipment_tax: Money | None = None
    unit_tax: Money | None = None
    reported_total: Money | None = None
    developer: NonEmptyStr | None = None
    app: NonEmptyStr | None = None
    renews_on: dt.date | None = None
    recurring_price: Money | None = None
    truncated: bool = False


@record
class Payment:
    method: NonEmptyStr  # as printed
    amount: Money | None = None
    card_brand: NonEmptyStr | None = None
    card_suffix: CardSuffix | None = None
    is_store_credit: bool = False


@record
class Adjustment:
    kind: NonEmptyStr  # shipping, tax, discount, fee, tip ...
    amount: Money  # signed
    label: NonEmptyStr | None = None


@record
class BillLine:
    label: str
    amount: str | None = None


@record
class Purchase:
    bill: tuple[BillLine, ...] = ()
    store: NonEmptyStr
    order_id: NonEmptyStr
    date: dt.date | None
    kind: NonEmptyStr
    status: OrderStatus | None
    amount: Money | None  # spent-positive, in `currency` (documented exception to the sign rule)
    currency: Currency | None  # None: the document prints none (Humble freebies); never defaulted
    included_tax: Money | None = None
    sent_at: AwareDatetime | None = None
    claimed: bool | None = None
    printed_date: NonEmptyStr | None = None
    created_on: dt.date | None = None
    refund_quantity: Money | None = None
    direct_debit_refund: Money | None = None
    reversal_status: NonEmptyStr | None = None
    payment_status: NonEmptyStr | None = None
    store_ref: NonEmptyStr | None = None
    placed_at: AwareDatetime | None = None
    subtotal: Money | None = None
    list_total: Money | None = None  # pre-discount price of the whole order, row level (Steam)
    discount_pct: Money | None = None  # row-level discount percent as printed (Steam)
    wallet_change: Money | None = None  # store-wallet movement of this row, signed (Steam)
    wallet_balance: Money | None = None  # store-wallet balance printed on the document (Steam, PlayStation)
    title: NonEmptyStr | None = None
    service: NonEmptyStr | None = None
    store_type: NonEmptyStr | None = None
    is_gift: bool | None = None  # None: the document does not say
    ship_to: tuple[
        NonEmptyStr, ...
    ] = ()  # shipping address as printed, comma-separated parts in order (Amazon Order History)
    bill_to: tuple[NonEmptyStr, ...] = ()  # billing address, same shape
    gift_message: NonEmptyStr | None = None  # Amazon "Gift Message"; distinct values of one order joined with "; "
    gift_sender: NonEmptyStr | None = None  # Amazon "Gift Sender Name"
    gift_recipient: NonEmptyStr | None = None  # Amazon "Gift Recipient Contact"
    items: tuple[Item, ...] = ()  # tuples: hashable and immutable like the frozen record
    payments: tuple[Payment, ...] = ()
    adjustments: tuple[Adjustment, ...] = ()


# --- Amazon digital subscriptions (Subscriptions.zip). Purchase has no place for terms, schedules, status history or the
# renewal state, so each file of the export is its own record; Purchase rows (one per charged period) are derived from them. ---


@record
class Subscription:
    """Subscriptions.csv: one row per subscription (Prime, Music, Audible ... as the export names the provider)."""

    subscription_id: NonEmptyStr
    base_subscription_id: NonEmptyStr | None
    shipping_address: tuple[NonEmptyStr, ...]  # as printed, comma-separated parts in order
    marketplace: NonEmptyStr
    plan_id: NonEmptyStr
    status: NonEmptyStr  # as printed (Active, Cancelled, Pending)
    status_at: AwareDatetime
    active_payment_plan_id: NonEmptyStr | None
    autorenew: bool
    started_at: AwareDatetime
    wallet_cycling_enabled: bool
    service_provider: NonEmptyStr
    record_version: int
    contract_interval: NonEmptyStr  # "N Unit" as printed
    version: int
    has_problem: bool
    max_beneficiaries: int
    scheduled_resume_at: AwareDatetime | None
    plan_gifted: bool
    billing_schedule_id: NonEmptyStr | None
    next_bill_at: AwareDatetime | None
    next_bill_amount: Money | None
    currency: Currency
    current_billing_period: int
    billing_period_started_at: AwareDatetime | None
    current_contract_period: int
    contract_period_started_at: AwareDatetime
    contract_ends_at: AwareDatetime


@record
class BillingSchedule:
    """Billing Schedules.csv: the plan (price terms live in BillingScheduleItem) a subscription was on over time."""

    subscription_id: NonEmptyStr
    billing_schedule_id: NonEmptyStr | None
    plan_id: NonEmptyStr
    plan_started_at: AwareDatetime
    plan_ended_at: AwareDatetime | None
    plan_selected_at: AwareDatetime
    plan_unused: bool
    record_version: int
    contract_interval: NonEmptyStr
    country_of_residence: NonEmptyStr | None
    plan_gifted: bool
    plan_type: NonEmptyStr  # as printed (ACTIVE, CONSUMED)
    prepaid: bool
    acquired_channel: NonEmptyStr
    tax_rate_class: NonEmptyStr | None
    audible_descriptor: bool
    seller_of_record: NonEmptyStr | None
    merchant: NonEmptyStr | None


@record
class BillingScheduleItem:
    """Billing Schedule Items.csv: the price of a billing schedule per billing interval."""

    item_id: NonEmptyStr
    billing_schedule_id: NonEmptyStr
    schedule_type: NonEmptyStr
    start_period: NonEmptyStr | None
    end_period: NonEmptyStr | None  # "Valid Until Cancelled" as printed
    price: Money
    currency: Currency
    tax_included: bool
    billing_interval: NonEmptyStr  # "N Unit" as printed
    residence_address: tuple[NonEmptyStr, ...]
    brasil_tax: NonEmptyStr | None
    number_of_subscriptions: int


@record
class SubscriptionPeriod:
    """Subscription Periods.csv: a billing or contract period; a charged billing period carries the order id."""

    subscription_id: NonEmptyStr
    billing_schedule_item_id: NonEmptyStr | None  # None on contract periods
    period_type: NonEmptyStr  # Billing | Contract
    status: NonEmptyStr  # Open | Closed
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    schedule_ends_at: AwareDatetime
    marketplace: NonEmptyStr
    interval: NonEmptyStr
    charge_completed: bool | None  # None: Not Applicable
    order_id: NonEmptyStr | None  # None: the export prints a placeholder


@record
class SubscriptionStatusChange:
    """Subscription Status History.csv."""

    subscription_id: NonEmptyStr
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None  # None: still current
    reason: NonEmptyStr
    status: NonEmptyStr


@record
class SubscriptionProblem:
    """Subscription Problems.csv (present for some marketplaces only)."""

    subscription_id: NonEmptyStr
    problem: NonEmptyStr
    status: NonEmptyStr
    customer_action_due_at: AwareDatetime | None
    billing_period_number: int | None
    fulfillment_period_number: int | None
    problem_type: NonEmptyStr


@record
class SubscriptionTransaction:
    """Billing and Refunds Data.csv: a charge or refund of a subscription."""

    subscription_id: NonEmptyStr
    marketplace: NonEmptyStr
    transaction_id: NonEmptyStr
    related_transaction_id: NonEmptyStr | None
    status: NonEmptyStr
    status_updated_at: AwareDatetime
    created_at: AwareDatetime
    amount: Money  # as printed (positive for a charge)
    currency: Currency
    transaction_type: NonEmptyStr  # Charge | Refund ...
    reason: NonEmptyStr
    cancellation_requested: bool | None
    billing_address: tuple[NonEmptyStr, ...]
    payment_instruments: tuple[NonEmptyStr, ...]  # as printed, comma-separated
    refund_to_gift_card: bool | None
    item_id: NonEmptyStr
    related_item_id: NonEmptyStr | None
    charge_type: NonEmptyStr
    when_to_bill: NonEmptyStr | None
    payment_status: NonEmptyStr
    record_version: NonEmptyStr | None  # printed as text ("Not Available" on the sample)


@record
class SubscribeAndSave:
    """SubscribeAndSave.Subscriptions.*.json: recurring product deliveries (no price or order id in the export)."""

    event_at: AwareDatetime
    marketplace: NonEmptyStr
    website: NonEmptyStr
    product_title: NonEmptyStr
    frequency: NonEmptyStr
    quantity: int
    state: NonEmptyStr
    status_changed_at: AwareDatetime
    merchant: NonEmptyStr | None
