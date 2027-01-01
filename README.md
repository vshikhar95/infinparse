# infinparse

Parsers for personal finance data, as independent Python packages. Each one turns files you already have (statement
PDFs, Excel or CSV exports, saved pages, receipt emails) into plain dataclasses, checks them against the file's own
totals where it can, and never goes online.

| Package | What it parses | Install |
|---|---|---|
| [indian-finance-parsers](packages/indian-finance-parsers/) | Indian banks, credit cards, Zerodha, mutual-fund CAS, PPF, gold bonds, FDs | `pip install "indian-finance-parsers[all]"` |
| [purchase-history-parsers](packages/purchase-history-parsers/) | Store purchase histories: Steam, Google Play, Humble Bundle, Amazon, Blinkit, PlayStation and selected receipts | `pip install purchase-history-parsers` |

Each package has its own README, runbooks for every source, and changelog. Install only what you need.

## Collection and parsing

[collectors/browser/](collectors/browser/) holds browser scripts. [packages/](packages/) holds offline Python readers. The downloaded file connects them. See the [capture contract](collectors/README.md) and [offline boundary tests](tests/test_collectors.py). Browser scripts stay outside both published Python packages.

## Local release candidates

The checkout targets indian-finance-parsers 0.3 and purchase-history-parsers 0.2. The install links above refer to published versions. Read the [migration guide](docs/typed-extraction.md) before changing a consumer. For development use the local workspace.

## Development

One [uv](https://docs.astral.sh/uv/) workspace for both packages:

```bash
uv sync
uv run pytest -q -W error
scripts/pii_check.sh            # the PII gate CI runs; pass a private denylist file as an argument locally
```

Test fixtures are synthetic. Never commit a real statement, not even a redacted one. See
[CONTRIBUTING.md](CONTRIBUTING.md) for writing fixtures and opening PRs, [SECURITY.md](SECURITY.md) for reporting
vulnerabilities, and [docs/ci-cd.md](docs/ci-cd.md) for what CI checks.

Each package is released on its own: pushing the tag `<package>-v<version>` (on `main`) builds, tests and publishes
it to PyPI, with release notes on GitHub.

## Licence

MIT. See [LICENSE](LICENSE).
