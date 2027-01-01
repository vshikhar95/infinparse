# Amazon Email

## Source and parser
Use `amazon_email` for a saved HTML document.

## Official site
<https://www.amazon.in/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Saved HTML needs the Date and Subject header comment. Preserve order IDs, totals including zero, quantity and subject truncation. The email date can differ from the order placement date.

- **Item** — `name`, `quantity`, `truncated`, `unit_price`
- **Purchase** — `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `status`, `store`

## Assumptions and quirks

The header format is `<!-- Date: Thu, 01 Jan 2026 10:00:00 +0530 | Subject: Example -->`. The email timestamp stays in sent_at. If no placement date is printed, date remains unknown.
