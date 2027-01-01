# Google Play Email

## Source and parser
Use `google_play_email` for a saved HTML document.

## Official site
<https://play.google.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

The printed receipt number is both `order_id` and `store_ref`. Rebuild older email imports before combining versions. Review matches with history exports before summing both sources. Identical same-day purchases can have distinct receipt numbers. Only an explicit (App: ...) label separates an app from the title. Preserve original title alongside parsed components, timestamp, renewal, payment and included tax. One item per supported receipt.

- **Adjustment** — `amount`, `kind`, `label`
- **Identity** — `email`
- **Item** — `app`, `developer`, `line_total`, `name`, `printed_title`, `recurring_price`, `renews_on`, `unit_price`
- **Payment** — `method`
- **Purchase** — `adjustments`, `amount`, `currency`, `date`, `included_tax`, `items`, `kind`, `order_id`, `payments`, `placed_at`, `status`, `store`, `store_ref`, `subtotal`, `title`

## Assumptions and quirks

included_tax is part of the printed total. Separate additive tax stays in adjustments. Additional item prices require review.
