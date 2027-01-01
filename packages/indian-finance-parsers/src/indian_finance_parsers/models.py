"""Strict financial records. Keep identity and account details private."""

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, TypeVar, dataclass_transform

import pydantic.dataclasses
from pydantic import AwareDatetime, ConfigDict, Field, StringConstraints, model_validator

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


class Direction(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class TxnKind(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"
    MANDATE = "mandate"


class OrderStatus(StrEnum):
    COMPLETED = "completed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"
    PENDING = "pending"
    DECLINED = "declined"


def _sign_direction(amount: Decimal | None) -> Direction | None:
    if not amount:
        return None
    return Direction.CREDIT if amount > 0 else Direction.DEBIT


@record
class Txn:
    """One flat row: bank, card, ledger and alert rows. Money in `+`, out `-` (account holder's side)."""

    date: dt.date  # transaction date as labelled; the id key
    amount: Money | None  # Unknown for FX-only alerts or an unsigned first PPF row
    currency: Currency | None
    narration: NonEmptyStr  # whitespace-normalised, byte-identical to today's description (feeds the row id)
    unsigned_amount: Money | None = None
    direction: Direction | None = None  # derived from sign; None only when amount is 0 or None
    booking_date: dt.date | None = None
    value_date: dt.date | None = None
    time: dt.time | None = None
    merchant: NonEmptyStr | None = None
    counterparty: NonEmptyStr | None = None
    counterparty_ifsc: NonEmptyStr | None = None
    ref: NonEmptyStr | None = None
    ref_kind: NonEmptyStr | None = None
    serial_no: NonEmptyStr | None = None
    balance_after: Money | None = None
    reward_points: int | None = None  # signed, reversals negative
    fx_amount: Money | None = None
    fx_currency: Currency | None = None
    mode: NonEmptyStr | None = None
    card_last4: Last4 | None = None
    card_mask: NonEmptyStr | None = (
        None  # the row's card text as printed (masked as the bank prints it); never print it
    )
    card_bin4: Annotated[str, StringConstraints(pattern=r"^\d{4}$")] | None = (
        None  # first 4 digits of the row's card as printed (card BIN: tells apart same-last4 cards, e.g. Amex vs Visa twins)
    )
    account_last4: Last4 | None = None
    available_credit: Money | None = None
    total_credit_limit: Money | None = None
    voucher_type: NonEmptyStr | None = None
    cost_center: NonEmptyStr | None = None
    pending: bool = False
    kind: TxnKind | None = None
    emi_eligible: bool | None = (
        None  # hc prints a per-row EMI marker (2026-10-27: spec's "statement-level only" was wrong)
    )

    @property
    def description(self) -> str:
        return self.narration

    @model_validator(mode="after")
    def _consistent(self):
        if self.unsigned_amount is not None:
            if self.unsigned_amount < 0 or self.amount is not None or self.direction is not None:
                raise ValueError("unsigned amount must have unknown direction")
        elif self.amount is None and not (self.pending and self.fx_amount is not None):
            raise ValueError("missing amount")
        want = _sign_direction(self.amount)
        if want is not None and self.direction != want:
            raise ValueError("Txn.direction missing or disagrees with the sign of amount")
        if self.fx_currency is not None and self.fx_amount is None:
            raise ValueError("Txn.fx_currency without fx_amount")
        if (
            self.kind in (TxnKind.DEBIT, TxnKind.CREDIT)
            and self.direction is not None
            and self.kind.value != self.direction.value
        ):
            raise ValueError("Txn.kind disagrees with direction")
        return self


@record
class FxMemo:
    """A foreign-currency memo line printed as its own 0.00 row (SBI Card). Describes, does not link: `candidates`
    are indexes of same-date Debit rows in the parser's row list, a fact for a linker to weigh, not a pick."""

    date: dt.date  # the memo row's own date
    narration: NonEmptyStr
    fx_amount: Money | None
    fx_currency: Currency | None
    printed_date: dt.date | None  # the mm/dd/yy in its text
    page: int  # 1-based
    row: int  # position among dated lines in reading order
    candidates: tuple[int, ...]


@record
class Identity:
    """Private printed identity. Never log these values."""

    birth_date: dt.date | None = None
    residency: NonEmptyStr | None = None
    senior_citizen: NonEmptyStr | None = None
    branch: NonEmptyStr | None = None
    branch_code: NonEmptyStr | None = None
    ifsc: NonEmptyStr | None = None
    ckycr: NonEmptyStr | None = None
    nominee: NonEmptyStr | None = None
    holder_name: NonEmptyStr | None = None
    address: tuple[NonEmptyStr, ...] = ()  # printed lines, in order
    account_number: NonEmptyStr | None = None  # as printed, masked or not
    card_number: NonEmptyStr | None = None  # as printed, masked or not
    customer_id: NonEmptyStr | None = None  # CRN / customer / client / folio-holder id as labelled
    pan: NonEmptyStr | None = None
    phone: NonEmptyStr | None = None
    email: NonEmptyStr | None = None


@record
class Statement:
    """Bank/ledger statement header. Check-only: never loaded as rows."""

    currency: Currency | None
    statement_date: dt.date | None = None
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    opening_balance: Money | None = None
    closing_balance: Money | None = None
    total_credits: Money | None = None
    total_debits: Money | None = None
    credit_count: int | None = None
    debit_count: int | None = None
    account_last4: Last4 | None = None
    product: NonEmptyStr | None = None


@record
class CardStatement(Statement):
    statement_date: dt.date
    due_date: dt.date
    total_due: Money  # negative for a credit balance
    minimum_due: Money
    previous_balance: Money
    purchases: Money
    payments: Money  # payments and credits, positive
    credit_limit: Money
    available_credit: Money
    cash_advances: Money | None = None
    finance_charges: Money | None = None
    cash_limit: Money | None = None
    available_cash: Money | None = None
    past_dues: Money | None = None
    rewards_opening: int | None = None
    rewards_earned: int | None = None
    rewards_transferred: int | None = None
    rewards_adjusted: int | None = None
    rewards_closing: int | None = None
    emi_eligible_count: int | None = None
    emi_eligible_total: Money | None = None


@record
class Trade:
    trade_id: NonEmptyStr
    date: dt.date
    symbol: NonEmptyStr
    isin: (
        NonEmptyStr | None
    )  # None when the tradebook leaves it blank for a row (some BSE rows): the loader resolves it
    side: Side
    quantity: Money
    price: (
        Money | None
    )  # gross; None for zcn (prints net rate/total/brokerage only: derived by the loader, portfolio.gross_price)
    currency: Currency | None
    series: NonEmptyStr | None = None
    segment: NonEmptyStr | None = None  # as printed
    exchange: NonEmptyStr | None = None
    order_id: NonEmptyStr | None = None
    order_time: AwareDatetime | None = None
    order_clock: dt.time | None = None
    trade_clock: dt.time | None = None
    closing_rate: Money | None = None
    auction: bool | None = None
    brokerage: Money | None = None
    net_rate: Money | None = None
    net_total: Money | None = None  # zcn: signed, account holder's side (buy negative)

    @model_validator(mode="after")
    def _net_total_sign(self):
        if self.net_total and (self.side is Side.BUY) != (self.net_total < 0):
            raise ValueError("Trade.net_total sign disagrees with side")
        return self


@record
class ContractNote:
    """Zerodha contract-note header (NET TOTAL column). Check-only: never loaded as rows. Costs negative."""

    trade_date: dt.date
    contract_no: NonEmptyStr
    currency: Currency | None
    settlement_no: NonEmptyStr | None = None
    settlement_date: dt.date | None = None
    brokerage: Money | None = None
    exchange_txn: Money | None = None
    clearing: Money | None = None
    cgst: Money | None = None
    sgst: Money | None = None
    igst: Money | None = None
    stt: Money | None = None
    sebi: Money | None = None
    stamp: Money | None = None
    pay_in_out: Money | None = None
    net_amount: Money | None = None


@record
class Holding:
    as_of: dt.date | None
    source: NonEmptyStr
    account: NonEmptyStr | None
    kind: NonEmptyStr | None  # as printed
    name: NonEmptyStr
    units: Money | None
    price: Money | None
    value: Money | None
    symbol: NonEmptyStr | None = None
    isin: NonEmptyStr | None = None  # None for FD/PPF
    cost: Money | None = None
    avg_price: Money | None = None
    matures: dt.date | None = None
    acquired: dt.date | None = None
    nominees: tuple[NonEmptyStr, ...] = ()  # names as printed; () when the document prints none
    sector: NonEmptyStr | None = None
    fund_house: NonEmptyStr | None = None
    advisor: NonEmptyStr | None = None
    registrar_code: NonEmptyStr | None = None
    holder_name: NonEmptyStr | None = None
    kyc: NonEmptyStr | None = None
    pan_kyc: NonEmptyStr | None = None
    qty_available: Money | None = None
    qty_discrepant: Money | None = None
    qty_long_term: Money | None = None
    qty_pledged_margin: Money | None = None
    qty_pledged_loan: Money | None = None
    unrealised_pnl: Money | None = None
    unrealised_pnl_pct: Money | None = None


@record
class HoldingsSummary:
    """zerodha_holdings header totals. Check-only."""

    invested: Money | None = None
    present_value: Money | None = None
    unrealised_pnl: Money | None = None
    unrealised_pnl_pct: Money | None = None


@record
class Deposit:
    deposit_no: NonEmptyStr
    issuer: NonEmptyStr | None
    deposited: dt.date
    amount: Money
    matures: dt.date
    maturity_amount: Money
    scheme: NonEmptyStr  # as printed
    currency: Currency | None
    rate: Money | None = None
    yield_rate: Money | None = None
    tenure_months: int | None = None
    tenure_days: int | None = None
    cumulative: bool | None = None
    payout: NonEmptyStr | None = None  # as printed
    interest_amount: Money | None = None
    first_interest_date: dt.date | None = None
    nominees: tuple[NonEmptyStr, ...] = ()  # names as printed; () when the receipt says NA or prints none
    nominee_present: bool | None = (
        None  # False: the receipt says NA (a statement of none); None: it prints no nominee line
    )
    nominee_type: NonEmptyStr | None = None  # as printed ("Simultaneous")
    guardian_name: NonEmptyStr | None = None  # None when not printed or printed NA
    renewal_no: int | None = (
        None  # how many times this deposit was renewed; 0 = the first deposit (Bajaj "FDR NO.: N*")
    )
    maturity_instructions: NonEmptyStr | None = None
    branch: NonEmptyStr | None = None
    channel: NonEmptyStr | None = None
    manager_code: NonEmptyStr | None = None
    payout_bank: NonEmptyStr | None = None  # bank the maturity / interest is paid to, as printed
    payout_ifsc: NonEmptyStr | None = None
    renewed_from: NonEmptyStr | None = (
        None  # the prior deposit this one renews, as printed (Shriram "Renewal Details"); None when "-" or not printed
    )
    tds_waiver: bool | None = None  # "TDS Waiver Opted": Yes/No; None when not printed or NA


@record
class FundMovement:
    folio: NonEmptyStr
    isin: NonEmptyStr
    scheme: NonEmptyStr
    date: dt.date
    kind: NonEmptyStr  # casparser's value, as printed
    units: (
        Money | None
    )  # signed as printed; None on a row that prints none (tax, a dividend payout, a transmission note)
    amount: Money | None  # as printed, gross; None on a row that prints none (the opening balance, a transmission note)
    description: NonEmptyStr | None = None
    nav: Money | None = None  # None on non-unit rows (stamp duty, tax)
    balance_units: Money | None = None  # part of movement.ref today; None on non-unit rows


@record
class CardNotice:
    """A card-issuer notice that moved no money (sbi_card_alert: declined, pre-debit, e-mandate registered), so not a Txn.
    Fields are what the mail prints; each kind leaves the others' fields None."""

    kind: NonEmptyStr  # "declined" | "pre_debit" | "mandate_registered": derived from the template, not an enum (the loader does not branch yet)
    card_last4: Last4
    merchant: NonEmptyStr | None
    amount: Money | None = None  # the notice's amount (declined: attempted; pre_debit: due; mandate: maximum per debit)
    currency: Currency | None = None
    txn_date: dt.date | None = None  # declined: the attempted transaction's date
    due_date: dt.date | None = None  # pre_debit: when the debit will be processed
    reason: NonEmptyStr | None = None  # declined: as printed
    mandate_ref: NonEmptyStr | None = None  # mandate_registered
    frequency: NonEmptyStr | None = None  # mandate_registered, as printed
    start_date: dt.date | None = None  # mandate_registered
    end_date: dt.date | None = None  # mandate_registered
