# ICICI Bank savings account

## Source and parser
ICICI Bank savings or current account. Parser `importers/icici_bank`, extra `excel`.

## Official site
<https://www.icicibank.com/> (statements help: Personal Banking → Accounts → Savings Account → Statements). In Net
Banking: Bank Accounts → e-Statements → View Detailed Statement → choose the period → download as Excel (up to four
years back).

## How the file arrives
Portal download. The file is named `OpTransactionHistory<...>.xls`.

## What to pick
XLS format, any date range. For long histories, download several periods; keep each period's rows complete.

## Password
None; the XLS download is not encrypted.

## What you get

S No. → serial_no. Value Date → value_date. Cheque Number → ref. Wrapped remarks join the preceding line. Rows are ordered using balances.

- **Identity** — `account_number`
- **Statement** — `currency`, `period_end`, `period_start`
- **Txn** — `currency`, `direction`

## Assumptions and quirks

Rows also supply serial_no, date, value_date, narration, amount, ref, ref_kind and balance_after. Balances determine the order of same-day rows.
