# purchase-history-parsers

Parse store purchase histories into plain Python records: what you bought, when, for how much, and how you paid,
going as far back as each store's own history.

Part of [infinparse](https://github.com/vshikhar95/infinparse/blob/main/README.md). Each parser takes one file you exported from your own account and returns a
list of `Purchase` dataclasses. No parser logs in or makes network calls. For stores with no export button, the
[browser exporters](https://github.com/vshikhar95/infinparse/blob/main/collectors/browser) produce the file from your own logged-in browser session.

## Supported stores

| Store | File you need | How to get it | Parser | Runbook |
|---|---|---|---|---|
| Steam | purchase-history page, saved as HTML | [exporter](https://github.com/vshikhar95/infinparse/blob/main/collectors/browser/steam.user.js) | `steam` | [docs/sources/steam.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/steam.md) |
| Google Play | order-history page, saved as HTML | [exporter](https://github.com/vshikhar95/infinparse/blob/main/collectors/browser/google_play.user.js) | `google_play` | [docs/sources/google_play.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/google_play.md) |
| Humble Bundle | `humble-orders.PERSONAL.json` | [exporter](https://github.com/vshikhar95/infinparse/blob/main/collectors/browser/humble.user.js) | `humble` | [docs/sources/humble.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/humble.md) |
| Blinkit | `blinkit-orders.PERSONAL.json` | [exporter](https://github.com/vshikhar95/infinparse/blob/main/collectors/browser/blinkit.user.js) | `blinkit` | [docs/sources/blinkit.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/blinkit.md) |
| Amazon | `Your Orders.zip` | Amazon's data request | `amazon` | [docs/sources/amazon.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/amazon.md) |
| PlayStation Store | receipt email saved as `.html` | your mail client | `playstation` | [docs/sources/playstation.md](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/docs/sources/playstation.md) |

Any currency works; each row keeps the currency the store shows. Some parsers expect English-language pages; see each
runbook.

## Install and use

```bash
pip install ./packages/purchase-history-parsers
```

Dependencies include Pydantic and [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/), for reading saved HTML pages.

```python
from purchase_history_parsers import parser

rows = parser("steam").parse("steam-purchase-history.PERSONAL.html")   # list[Purchase]
```

`parser("mypkg.mystore")` loads your own parser by dotted path, so you don't need a fork.

## Exporters

The exporters are small JavaScript files that run in **your** browser, on the store's own page, while you're logged in.
Each loads your full history and downloads the file the matching parser reads. Install one in a userscript manager
(Tampermonkey, Violentmonkey) to get an "Export" button on the page, or paste it into the browser's developer console
to run it once. Your password never touches this package, and the Python parsers never go online.

What an exporter saves is only what its parser reads: the history rows, with no page scripts, session data, account
email or profile. It is still **your purchase history**, so the file name says `PERSONAL` and the page carries a
banner. Keep it private: never attach it to an issue. To report a parsing problem, describe the layout or share
masked structure instead.

## Typed extraction

Breaking candidate. Install both packages independently from a local checkout with Python 3.11.5 or later. Use keyword arguments when constructing records. Amounts use Decimal and identity is private. A blank is different from a reported zero. Call identity(path) only when needed and supported. Never log the records, validation details, source filenames or exceptions. The public record representation hides values. Explicit serialization still exposes them.

Use inspect_file(adapter.parse, path, expected=12) with an independent count of returned records. Omit expected when there is no independent count. The result contains counts and a status only. A count match does not establish field completeness. The reader runs again when you call parse(). Rewind in-memory streams between calls.

Purchase.items is a tuple of Item, payments is a tuple of Payment and adjustments is a tuple of Adjustment. Use status and store_type instead of refunded and raw_type. The consumer decides which rows count as spending. Preserve order keys separately from matching evidence. Dates, amounts and quantities may be unknown.

## Additional formats

- [amazon_email](docs/sources/amazon_email.md) (HTML)
- [amazon_subscriptions](docs/sources/amazon_subscriptions.md) (ZIP)
- [google_play_email](docs/sources/google_play_email.md) (HTML)
- [steam_email](docs/sources/steam_email.md) (HTML)
- [swiggy_email](docs/sources/swiggy_email.md) (HTML)

## Licence

MIT. See [LICENSE](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers/LICENSE).
