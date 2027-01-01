# Icici Card Alert

## Source and parser
Use `importers/icici_card_alert` for a saved HTML document.

## Official site
<https://www.icicibank.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Card use and standing instructions are pending. Foreign amounts can lack a domestic amount. Use notices() for supported declines. Printed limits are separate from transaction amounts.

- **CardNotice** — `amount`, `card_last4`, `currency`, `kind`, `merchant`, `reason`, `txn_date`
- **Identity** — `card_number`, `holder_name`
- **Txn** — `amount`, `card_last4`, `currency`, `date`, `direction`, `fx_amount`, `fx_currency`, `kind`, `merchant`, `narration`, `pending`, `ref`, `ref_kind`

## Assumptions and quirks

The debit also exposes merchant, time, narration, available_credit and total_credit_limit where the template provides them.
