# Zerodha tradebook

## Source and parser
Zerodha equity trades. Parser `trades/zerodha_tradebook`, base install.

## Official site
<https://console.zerodha.com/>. Reports → Tradebook → choose the equity segment and a date range (Console limits each
download to a year) → download CSV.

## How the file arrives
Portal download: `tradebook-<client id>-EQ-<period>.csv`.

## What to pick
Equity segment, up to a year per file. Ranges may overlap; dedupe on `trade_id` + `exchange`.

## Password
None.

## What you get

Order ID, auction, exchange, segment and series stay distinct. Order execution timestamps use exchange time. Blank ISIN stays unknown. Currency and client identity are not inferred from the filename.

- **Trade** — `auction`, `currency`, `date`, `exchange`, `isin`, `order_id`, `order_time`, `price`, `quantity`, `segment`, `series`, `side`, `symbol`, `trade_id`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
