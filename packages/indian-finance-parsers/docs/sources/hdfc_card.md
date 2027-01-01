# HDFC Bank credit card

## Source and parser
HDFC Bank credit cards, monthly PDF statement. Parser `importers/hdfc_card`, base install
(plus `decrypt` to open the password-protected PDF).

## Official site
<https://www.hdfcbank.com/>. Past statements are also in NetBanking, in the Cards section's statement view.

## How the file arrives
Monthly email attachment from the bank's card statements email. Filenames look like
`NNNNXXXXXXXXXXNN_DD-MM-YYYY.PDF` (masked card number + statement date).

## What to pick
The statement PDF as attached; keep the original filename, because `meta()` reads it.

## Password
Protected; the statement email states the convention. Decrypt with
`indian_finance_parsers.decrypt.decrypted(path, password)` (in memory; nothing is written to disk).

## What you get

The monthly statement provides card limits, period, summary box and transactions. EMI markers and NeuCoins stay on rows. Year-end summaries are rejected. The credit and debit totals must agree with the summary.

- **CardStatement** — `currency`, `due_date`, `finance_charges`, `payments`, `period_end`, `period_start`, `previous_balance`, `purchases`, `statement_date`
- **Identity** — `account_number`, `address`, `card_number`, `customer_id`, `email`, `holder_name`
- **Txn** — `amount`, `currency`, `date`, `direction`, `emi_eligible`, `narration`, `reward_points`, `time`

## Assumptions and quirks

The printed summary gives credit_limit, available_credit, available_cash and minimum_due. Optional reward figures include rewards_opening, rewards_earned, rewards_transferred, rewards_adjusted and rewards_closing. A lone EMI word remains narration.
