# Sbi Card Alert

## Source and parser
Use `importers/sbi_card_alert` for a saved HTML document.

## Official site
<https://www.onlinesbi.sbi/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Separate pending debits and recurring mandate activity from decline, registration and pre-debit notices via notices(). A foreign debit may have no INR equivalent.

- **CardNotice** — `amount`, `card_last4`, `currency`, `due_date`, `end_date`, `frequency`, `kind`, `mandate_ref`, `merchant`, `reason`, `start_date`, `txn_date`
- **Identity** — `card_number`, `holder_name`
- **Txn** — `card_last4`, `date`, `kind`, `merchant`, `narration`, `pending`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
