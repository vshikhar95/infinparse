# Zerodha holdings

## Source and parser
Zerodha demat holdings. Parser `portfolio/zerodha_holdings`, extra `excel`.

## Official site
<https://console.zerodha.com/>. Portfolio → Holdings → download XLSX.

## How the file arrives
Portal download: `holdings-<client id>.xlsx`.

## What to pick
The current snapshot.

## Password
None.

## What you get

Client ID and statement date come from the sheet. Without a date, as_of stays unknown unless explicitly supplied. No modification time fallback. Quantity columns remain separate and units is their sum. valuation(row) returns calculated value and cost separately. Read partial summary totals with read().

- **Holding** — `account`, `as_of`, `avg_price`, `cost`, `isin`, `kind`, `name`, `price`, `sector`, `source`, `symbol`, `units`, `value`
- **Identity** — `customer_id`

## Assumptions and quirks

Additional fields include qty_available, qty_discrepant, qty_long_term, qty_pledged_margin, qty_pledged_loan, unrealised_pnl and unrealised_pnl_pct. Invested and present values are checked against totals with rounding tolerance.
