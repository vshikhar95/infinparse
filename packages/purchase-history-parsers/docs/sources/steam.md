# Steam purchase history

## Source and parser
Steam store purchases, refunds and Community Market activity. Parser `steam` (`purchase_history_parsers.steam`), no extras.

## Official site
<https://store.steampowered.com/>. Account details → Store & Purchase History → View purchase history.

## How the file arrives
Run the exporter [`collectors/browser/steam.user.js`](../../../../collectors/browser/steam.user.js) on the purchase-history page while logged
in (as a Tampermonkey/Violentmonkey userscript, or pasted into the browser console). It clicks "Load more" until the
whole history shows, then saves only the history rows as `steam-purchase-history.PERSONAL.html`. Saving the page by hand after loading everything
works too.

## What to pick
The full history page.

## Password
None.

## What you get

The history includes purchases, refunds and market entries. Keys may be generated from row text. Wallet movements, discounts and split payments are separate. A bare dollar sign does not identify a currency.

- **Adjustment** — `amount`, `kind`
- **Identity** — `customer_id`, `holder_name`
- **Item** — `name`
- **Payment** — `amount`, `card_brand`, `card_suffix`, `is_store_credit`, `method`
- **Purchase** — `adjustments`, `amount`, `currency`, `date`, `discount_pct`, `is_gift`, `items`, `kind`, `list_total`, `order_id`, `payments`, `status`, `store`, `store_ref`, `store_type`, `subtotal`, `wallet_balance`, `wallet_change`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
