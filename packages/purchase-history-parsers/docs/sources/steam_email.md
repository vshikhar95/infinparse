# Steam Email

## Source and parser
Use `steam_email` for a saved HTML document.

## Official site
<https://store.steampowered.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Invoice and timestamp, items, bundle components, discounts, taxes and payments. Reported totals must reconcile with item lines when complete.

- **Adjustment** — `amount`, `kind`, `label`
- **Identity** — `customer_id`
- **Item** — `components`, `line_total`, `name`, `unit_price`
- **Payment** — `is_store_credit`, `method`
- **Purchase** — `adjustments`, `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `payments`, `placed_at`, `status`, `store`, `subtotal`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
