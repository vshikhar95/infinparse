# PlayStation Store receipts

## Source and parser
PlayStation Store purchases. Parser `playstation` (`purchase_history_parsers.playstation`), no extras.

## Official site
<https://store.playstation.com/>. Transaction history (two years by default) is also under Account Management →
Transaction History on the PlayStation site; it doesn't replace the receipts, which carry the items and payment split.

## How the file arrives
A receipt email ("Thank You For Your Purchase") for each order. Save the email body as `.html`; most mail clients can
"Save as" or "Download message". One order per file.

## What to pick
The purchase receipts. Pre-order confirmations carry no order details; the charge later sends a normal receipt.

## Password
None.

## What you get

Receipt order number, items, taxes, card payments, wallet and recurring terms remain distinct. A zero amount has no inferred subscription explanation.

- **Adjustment** — `amount`, `kind`
- **Identity** — `customer_id`, `holder_name`
- **Payment** — `amount`, `card_brand`, `card_suffix`, `method`
- **Purchase** — `adjustments`, `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `payments`, `status`, `store`, `subtotal`, `wallet_balance`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
