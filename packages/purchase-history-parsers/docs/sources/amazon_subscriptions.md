# Amazon Subscriptions

## Source and parser
Use `amazon_subscriptions` for a saved ZIP document.

## Official site
<https://www.amazon.in/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One ZIP file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

subscriptions() is the detailed interface for schedules, periods, status history, issues, transactions and Subscribe & Save. parse() selects charged billing periods with order IDs. Beneficiary, preference and transition files are outside this adapter.

- **Item** — `name`
- **Purchase** — `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `placed_at`, `service`, `status`, `store`, `title`

## Assumptions and quirks

Each CSV column has a named conversion in the adapter’s SPECS table. The typed records are Subscription, BillingSchedule, BillingScheduleItem, SubscriptionPeriod, SubscriptionStatusChange, SubscriptionProblem, SubscriptionTransaction and SubscribeAndSave.
