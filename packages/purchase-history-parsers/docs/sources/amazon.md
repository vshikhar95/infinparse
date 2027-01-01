# Amazon order history

## Source and parser
Amazon orders and refunds, from Amazon's personal-data export. Parser `amazon` (`purchase_history_parsers.amazon`), no extras.

## Official site
<https://www.amazon.in/>. Account → Request your data (under privacy / data requests) → Your Orders.

## How the file arrives
Amazon emails a download link when the export is ready. Keep `Your Orders.zip` as is; it is read in place.

## What to pick
The "Your Orders" category. It covers all marketplaces from the account's first order.

## Password
None.

## What you get

Order and item states remain separate. Cancelled orders and incomplete refund events remain visible. Refund Date and Creation Date are distinct. Monetary totals for active lines are aggregated. The order ID of a refund is a generated event key, with the original ID in store_ref. Digital orders are included. Other ZIP members are outside this adapter.

- **Adjustment** — `amount`, `kind`
- **Item** — `discount`, `name`, `quantity`, `reported_total`, `shipment_subtotal`, `shipment_tax`, `shipped_on`, `shipping`, `sku`, `status`, `unit_price`, `unit_tax`
- **Payment** — `card_brand`, `card_suffix`, `is_store_credit`, `method`
- **Purchase** — `adjustments`, `amount`, `bill_to`, `created_on`, `currency`, `date`, `direct_debit_refund`, `is_gift`, `items`, `kind`, `order_id`, `payment_status`, `payments`, `placed_at`, `printed_date`, `refund_quantity`, `reversal_status`, `service`, `ship_to`, `status`, `store`, `store_ref`, `store_type`, `subtotal`

## Assumptions and quirks

Address and gift columns are private. The order object includes gift_message, gift_sender and gift_recipient. Review missing dates and totals before posting. The loader must keep refund events separate from purchases.
