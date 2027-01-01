# ICICI Bank credit card (CSV)

## Source and parser
ICICI Bank credit cards, CSV export. Parser `importers/icici_card`, base install.

## Official site
<https://www.icicibank.com/>. In Net Banking: Credit Cards → View Statement → download. Pick the CSV/Excel option
where offered; for the PDF statement use `icici_card_pdf` instead.

## How the file arrives
Portal download, named like `CreditCardStatement<...>.CSV`.

## What to pick
CSV, one statement period per file.

## Password
None; the CSV is not encrypted.

## What you get

Accountno and Customer Name → identity. Statement Date → statement_date. SerNo → serial_no, never ref. Reward Point Header → reward_points. Intl.Amount → fx_amount with no currency column. A blank differs from 0.00. Sign column or signed amount determines direction. Section masks stay on their own rows.

- **Identity** — `account_number`, `address`, `card_number`, `holder_name`
- **Statement** — `currency`, `statement_date`
- **Txn** — `amount`, `card_bin4`, `card_last4`, `card_mask`, `currency`, `date`, `direction`, `fx_amount`, `narration`, `reward_points`, `serial_no`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
