# Hdfc Card Alert

## Source and parser
Use `importers/hdfc_card_alert` for a saved HTML document.

## Official site
<https://www.hdfcbank.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Transaction time, printed merchant, amount, masked suffix and authorization code where available. Alerts are pending. No amount is booked by this parser.

- **Identity** — `card_number`, `holder_name`
- **Txn** — `amount`, `card_last4`, `currency`, `date`, `direction`, `kind`, `merchant`, `narration`, `pending`, `ref`, `ref_kind`, `time`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
