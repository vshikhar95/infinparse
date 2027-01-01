# indian-finance-parsers

Parse Indian bank, card, broker and fund statements into plain Python records.

Part of [infinparse](https://github.com/vshikhar95/infinparse/blob/main/README.md); store purchase histories live in its sibling package [purchase-history-parsers](https://github.com/vshikhar95/infinparse/blob/main/packages/purchase-history-parsers).

Each parser takes one file you downloaded or were emailed (a statement PDF, an Excel or CSV export, a saved web page,
a statement saved from a web page) and returns a list of dataclasses. Where a file carries its own totals, row counts or running
balances, the parser checks the rows against them and raises `ValueError` on a mismatch, so a dropped row or a
flipped sign fails loudly instead of slipping through.

## Supported sources

| Source | File you need | How it arrives | Parser | Extra | Runbook |
|---|---|---|---|---|---|
| ICICI Bank savings | `OpTransactionHistory*.xls` | download | `importers/icici_bank` | `excel` | [docs/sources/icici_bank.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/icici_bank.md) |
| ICICI credit card | `CreditCardStatement*.csv` | download | `importers/icici_card` | – | [docs/sources/icici_card.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/icici_card.md) |
| ICICI credit card | statement PDF | monthly email | `importers/icici_card_pdf` | `decrypt` | [docs/sources/icici_card_pdf.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/icici_card_pdf.md) |
| HDFC credit card | statement PDF | monthly email | `importers/hdfc_card` | `decrypt` | [docs/sources/hdfc_card.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/hdfc_card.md) |
| SBI savings | `AccountStatement_*.xlsx` | download | `importers/sbi_bank` | `excel`, `decrypt` | [docs/sources/sbi_bank.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/sbi_bank.md) |
| SBI Card | `Transaction_history.pdf` | download | `importers/sbi_card` | – | [docs/sources/sbi_card.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/sbi_card.md) |
| SBI PPF | saved transactions page | saved page | `importers/sbi_ppf`, `portfolio/sbi_ppf` | – | [docs/sources/sbi_ppf.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/sbi_ppf.md) |
| Zerodha funds ledger | `ledger-*.csv` | download | `importers/zerodha_ledger` | – | [docs/sources/zerodha_ledger.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/zerodha_ledger.md) |
| Zerodha holdings | `holdings-*.xlsx` | download | `portfolio/zerodha_holdings` | `excel` | [docs/sources/zerodha_holdings.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/zerodha_holdings.md) |
| Zerodha tradebook | `tradebook-*.csv` | download | `trades/zerodha_tradebook` | – | [docs/sources/zerodha_tradebook.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/zerodha_tradebook.md) |
| Mutual funds (CAMS/KFintech CAS) | CAS PDF | email on request | `portfolio/cas` | `cas` | [docs/sources/cas.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/cas.md) |
| Sovereign Gold Bonds | RBI certificate PDF | email / download | `portfolio/sgb` | – | [docs/sources/sgb.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/sgb.md) |
| Shriram Finance FD | deposit receipt PDF | email / download | `portfolio/shriram` | `decrypt` | [docs/sources/shriram.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/shriram.md) |
| Bajaj Finance FD | deposit receipt PDF | email / download | `portfolio/bajaj_fd` | `decrypt` | [docs/sources/bajaj_fd.md](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/docs/sources/bajaj_fd.md) |

The `decrypt` extra is needed only to open password-protected files; the parser itself reads the decrypted copy.

## Install and use

```bash
pip install "./packages/indian-finance-parsers[all]"
```

The base install uses Pydantic, Beautiful Soup and pdfplumber. The extras are `excel` (pandas, xlrd, openpyxl), `cas` (casparser),
`decrypt` (pikepdf, msoffcrypto-tool) and `all`.

```python
from indian_finance_parsers import adapter, meta
from indian_finance_parsers.decrypt import decrypted

hdfc = adapter("importers", "hdfc_card")
src = decrypted("statement.PDF", password="...")  # password=None if the file isn't protected
rows = hdfc.parse(src)        # list[Txn]
info = meta(hdfc, src)        # {"bin4": "..."}: which card this statement is for
```

`decrypted()` decrypts in memory: it returns an in-memory file (named like the original) that every PDF and Excel
parser accepts, so the plaintext never touches disk. It returns the path unchanged when there's no password or the
file isn't actually encrypted. Its errors name only the file, never the full path.

For your own adapters, `indian_finance_parsers.checks` has the reconciliation helpers the built-in bank parsers use:
`check_balance_chain(rows)` (raises at the first row whose running balance doesn't chain; returns the opening balance)
and `order_by_balance(rows)` (re-orders same-day rows a bank printed out of order).

To see a file's structure without seeing its contents: `python -m indian_finance_parsers.peek FILE` (needs the
`excel` extra).

## Typed extraction

Breaking candidate. Install both packages independently from a local checkout with Python 3.11.5 or later. Use keyword arguments when constructing records. Amounts use Decimal and identity is private. A blank is different from a reported zero. Call identity(path) only when needed and supported. Never log the records, validation details, source filenames or exceptions. The public record representation hides values. Explicit serialization still exposes them.

Use inspect_file(adapter.parse, path, expected=12) with an independent count of returned records. Omit expected when there is no independent count. The result contains counts and a status only. A count match does not establish field completeness. The reader runs again when you call parse(). Rewind in-memory streams between calls.

Txn uses narration, serial_no, ref, card_mask, reward_points and foreign fields instead of notes. The description property preserves the narration used in posting IDs. Use statement() for typed headers. Deposit parsers return Deposit directly. Do not treat alerts as posted amounts, trust filename hints for ownership, or invent a holding date. Make account currency policy explicit in the loader.

## Additional formats

- [icici_bank_pdf](docs/sources/icici_bank_pdf.md) (PDF)
- [sbi_bank_pdf](docs/sources/sbi_bank_pdf.md) (PDF)
- [zerodha_contract_note](docs/sources/zerodha_contract_note.md) (PDF)
- [hdfc_card_alert](docs/sources/hdfc_card_alert.md) (HTML)
- [icici_card_alert](docs/sources/icici_card_alert.md) (HTML)
- [sbi_card_alert](docs/sources/sbi_card_alert.md) (HTML)
- [sbi_bank_alert](docs/sources/sbi_bank_alert.md) (HTML)

## Licence

MIT. See [LICENSE](https://github.com/vshikhar95/infinparse/blob/main/packages/indian-finance-parsers/LICENSE).
