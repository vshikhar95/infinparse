# SBI Card

## Source and parser
SBI Card credit cards, transaction-history PDF. Parser `importers/sbi_card`, base install.

## Official site
<https://www.sbicard.com/>. After logging in, open the transaction history and download it as PDF. This is not the
monthly statement PDF (View Statement), which this parser doesn't read.

## How the file arrives
Portal download, named `Transaction_history.pdf`.

## What to pick
The longest range offered. SBI Card keeps 24 months online, so download at least once every two years to keep a
gapless history.

## Password
None for the transaction-history download.

## What you get

Use memos() for zero-value memo lines. Unstructured text remains in narration. link_memos() suggests links separately. Candidate indexes do not establish a match.

- **Identity** — `card_number`, `email`, `holder_name`, `phone`
- **Statement** — `currency`, `period_end`, `period_start`
- **Txn** — `amount`, `card_last4`, `currency`, `date`, `direction`, `narration`

## Assumptions and quirks

Each memo includes date, narration, printed_date, fx_amount, fx_currency, page, row and candidate indexes. Missing printed FX details are unknown.
