# Icici Bank Pdf

## Source and parser
Use `importers/icici_bank_pdf` for a saved PDF document.

## Official site
<https://www.icicibank.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One PDF file per call. Keep headers when the format requires them.

## Password
Pass the password separately to the PDF reader or decrypt in memory.

## What you get

Page totals, balance brought forward and statement balances must agree. Includes printed value dates where available. Wrapped narration follows table geometry. Text-layer PDFs only.

- **Statement** — `closing_balance`, `currency`, `opening_balance`, `total_credits`, `total_debits`
- **Txn** — `amount`, `balance_after`, `currency`, `date`, `direction`, `merchant`, `narration`

## Assumptions and quirks

Identity labels include account_number, customer_id, pan, phone and email. A failed page check rejects the entire statement.
