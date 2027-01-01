# Humble Bundle orders

## Source and parser
Humble Bundle bundles, store orders and Humble Choice. Parser `humble` (`purchase_history_parsers.humble`), no extras.

## Official site
<https://www.humblebundle.com/>. Your orders are listed under your account's Purchases page.

## How the file arrives
Humble has no export button. Run the exporter [`collectors/browser/humble.user.js`](../../../../collectors/browser/humble.user.js) on your
Purchases page while logged in (as a userscript, or pasted into the browser console). It reads your orders from
Humble's own order endpoints in your session and downloads `humble-orders.PERSONAL.json`. Each order's gamekey (which unlocks
its games) is replaced by a hash, so the file holds no keys.

## What to pick
All orders.

## Password
None.

## What you get

The exporter hashes game keys. The raw timestamp remains in printed_date. Keep bundle title, item names, gift and claimed flags separate. Amount and currency can be absent. Never export product keys.

- **Item** — `name`
- **Purchase** — `amount`, `claimed`, `currency`, `date`, `is_gift`, `items`, `kind`, `order_id`, `printed_date`, `status`, `store`, `store_type`, `subtotal`, `title`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
