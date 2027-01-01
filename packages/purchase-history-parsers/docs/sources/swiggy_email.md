# Swiggy Email

## Source and parser
Use `swiggy_email` for a saved HTML document.

## Official site
<https://www.swiggy.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Food and Instamart bills require the Date and Subject header comment. Keep fee labels and line totals. Inline add-ons already included in the line price are not separate charges.

- **Adjustment** — `amount`, `kind`, `label`
- **Item** — `line_total`, `name`, `quantity`
- **Payment** — `amount`, `method`
- **Purchase** — `adjustments`, `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `payments`, `service`, `status`, `store`, `subtotal`

## Assumptions and quirks

Use a header such as `<!-- Date: Thu, 01 Jan 2026 10:00:00 +0530 | Subject: Example -->`. sent_at is the email timestamp. Bill labels alone do not establish a purchase date.
