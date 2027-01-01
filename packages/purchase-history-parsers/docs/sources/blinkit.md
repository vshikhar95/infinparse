# Blinkit orders

## Source and parser
Blinkit grocery orders. Parser `blinkit` (`purchase_history_parsers.blinkit`), no extras.

## Official site
<https://blinkit.com/>. Your orders are listed under Account → My Orders.

## How the file arrives
Blinkit has no export button. Run the exporter [`collectors/browser/blinkit.user.js`](../../../../collectors/browser/blinkit.user.js) on
`blinkit.com/account/orders` while logged in (as a userscript, or pasted into the browser console). Click the "Export
orders" button it adds: Chrome drops downloads that a user click didn't trigger. It reads your orders from Blinkit's
own endpoints in your session, one call every ~1.5 s to stay under the rate limit, so a few hundred orders take about
10 minutes. It downloads `blinkit-orders.PERSONAL.json`. Contact widgets are excluded. Payment text is limited to known methods.

## What to pick
All orders.

## Password
None.

## What you get

cart_id → store_ref. Item price is a line total. Payment method, card suffix if available and invoice bill labels stay distinct. Missing prices, totals, quantities and dates remain unknown. The exporter omits personal contact details and card digits. Date text is retained for relative dates.

- **Item** — `line_total`, `list_price`, `name`, `quantity`
- **Payment** — `card_brand`, `card_suffix`, `method`
- **Purchase** — `amount`, `bill`, `currency`, `date`, `items`, `kind`, `order_id`, `payments`, `printed_date`, `status`, `store`, `store_ref`, `store_type`

## Assumptions and quirks

Use the v2 collector with purchase-history-parsers 0.2.0rc2 or newer. Update the parser first. The previous array format remains readable and reports unassessed coverage. Reinstall the browser script from its new location. Existing downloads need no conversion.

The collector retains display text for prices, quantities and dates. The offline reader interprets it. A yearless or relative date stays unresolved. Use `blinkit.parse_with_report(path)` to get records, coverage and all issues. Locations count from one, with zero meaning the finding applies more broadly. `parse(path)` warns for partial coverage and raises on a blocked batch. See the [capture contract](../../../../collectors/README.md).
