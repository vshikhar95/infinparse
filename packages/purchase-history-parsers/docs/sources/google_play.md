# Google Play order history

## Source and parser
Google Play purchases (apps, games, subscriptions). Parser `google_play` (`purchase_history_parsers.google_play`), no extras.

## Official site
<https://play.google.com/>. Profile → Payments & subscriptions → Budget & order history.

## How the file arrives
Run the exporter [`collectors/browser/google_play.user.js`](../../../../collectors/browser/google_play.user.js) on the order-history page while
logged in (as a userscript, or pasted into the browser console). It loads the whole history, then saves the page as
`google-play-order-history.PERSONAL.html`, keeping only the order lines (no
account email). Saving the page by hand after scrolling to the end works too.

## What to pick
The full order history page.

## Password
None.

## What you get

Title, status, date and rupee amount come from the saved page. The page has no order number. The generated key includes occurrence count. Account details require a page that retains the account chooser.

- **Identity** — `email`, `holder_name`
- **Item** — `name`
- **Purchase** — `amount`, `currency`, `date`, `items`, `kind`, `order_id`, `status`, `store`, `store_type`, `title`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
