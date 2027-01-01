# ICICI Bank credit card (PDF statement)

## Source and parser
ICICI Bank credit cards, monthly PDF statement. Parser `importers/icici_card_pdf`, base install
(plus `decrypt` to open the password-protected PDF).

## Official site
<https://www.icicibank.com/>. Statements are also in Net Banking (Credit Cards → View Statement → Download PDF) and
in the iMobile app (Cards & Forex → Manage → Statements).

## How the file arrives
Monthly email attachment from the bank's credit card statements email. The filename names the card product:
`<card>_<n>_Retail_<Product>_NORM.pdf`. Other attachments, such as EMI conversion schedules, are not statements.

## What to pick
The `_NORM.pdf` statement attachment.

## Password
Protected; the statement email and ICICI's credit-card statement help page state the convention. Decrypt with
`indian_finance_parsers.decrypt.decrypted(path, password)` (in memory; nothing is written to disk).

## What you get

SerNo → serial_no. Card sections → card_mask. Foreign currency and points are separate. A foreign refund can leave an equal shortfall on both sides of the printed totals. The check permits at most 5% of foreign credits. Use statement() for printed limits, dates and totals.

- **CardStatement** — `available_cash`, `available_credit`, `cash_advances`, `cash_limit`, `credit_limit`, `currency`, `due_date`, `minimum_due`, `payments`, `period_end`, `period_start`, `previous_balance`, `purchases`, `rewards_earned`, `statement_date`, `total_due`
- **Identity** — `address`, `card_number`, `holder_name`
- **Txn** — `amount`, `card_bin4`, `card_last4`, `card_mask`, `currency`, `date`, `direction`, `fx_amount`, `fx_currency`, `narration`, `reward_points`, `serial_no`

## Assumptions and quirks

Header layout varies. Account hints in the original filename stay separate from printed identity. A credit balance can be negative.
