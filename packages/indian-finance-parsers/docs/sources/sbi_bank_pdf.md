# Sbi Bank Pdf

## Source and parser
Use `importers/sbi_bank_pdf` for a saved PDF document.

## Official site
<https://www.onlinesbi.sbi/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One PDF file per call. Keep headers when the format requires them.

## Password
Pass the password separately to the PDF reader or decrypt in memory.

## What you get

Running balances and opening and closing figures must agree. Preserve wrapped references. A date next to a balance alone is not a statement period.

- **Identity** — `account_number`, `address`, `customer_id`, `email`, `holder_name`, `pan`, `phone`
- **Statement** — `closing_balance`, `currency`, `opening_balance`
- **Txn** — `amount`, `balance_after`, `currency`, `date`, `direction`, `narration`, `ref`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
