# Zerodha funds ledger

## Source and parser
Zerodha trading account funds ledger, CSV. Parser `importers/zerodha_ledger`, base install.

## Official site
<https://console.zerodha.com/>. Funds → Statement → choose a date range → download CSV (XLSX is also offered;
the parser reads the CSV).

## How the file arrives
Portal download, named `ledger-<client id>-<fy>.csv`.

## What to pick
CSV, one date range per file (a financial year is a convenient unit). Files may overlap; dedupe when combining.

## Password
None.

## What you get

Opening and closing balance rows belong to statement(). Row particulars, voucher type, cost centre and running balance stay distinct. Client IDs in filenames are outside identity(). Currency requires account context.

- **Statement** — `closing_balance`, `currency`, `opening_balance`
- **Txn** — `amount`, `balance_after`, `booking_date`, `cost_center`, `currency`, `date`, `direction`, `narration`, `voucher_type`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
