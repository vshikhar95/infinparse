# Moving to typed extraction

Use the packages independently. Both require Python 3.11.5+ and Pydantic 2.10+. Each adapter reads local inputs only. Original documents remain the authority. Keep them outside version control and retain the old environment through a successful replay.

## First run

From the repository root run `uv sync --locked`, then `uv run pytest -q -W error`. An example with the fictional ICICI export follows.

```python
from pathlib import Path
from indian_finance_parsers import inspect_file
from indian_finance_parsers.importers import icici_card

path = Path("packages/indian-finance-parsers/tests/fixtures/icici_card_a.csv")
report = inspect_file(icici_card.parse, path, expected=3)
assert report.outcome == "count matched"
rows = icici_card.parse(path)
assert rows[0].serial_no == "1000" and rows[0].ref is None
assert icici_card.statement(path).statement_date is not None
```

The optional report runs the reader, returns counts and suppresses exception text. Use an independently known count of output records. An Amazon order with two items counts as one order. A count match cannot prove that every field or layout was understood. Without an expected count the result is uncounted or empty. A rejected read never returns a partial list. Use synthetic inputs to debug exceptions. Treat original filenames, raw errors, explicit serialization and validation details as sensitive.

## Breaking changes

| Previous use | New use |
|---|---|
| Positional, mutable records | Frozen, strict keyword records. Preserve decimal scale and use explicit enums. |
| Empty strings or placeholder amounts | None for missing scalar values. An empty tuple holds no reported children. |
| Txn.notes | Specific fields such as emi_eligible, card_mask and voucher_type. narration is also available as description. |
| ICICI serial as a payment reference | serial_no. Only genuine references should participate in automatic matching. |
| summary() and deposit snapshots | statement() for headers. Deposit readers return terms directly. Calculate snapshots in the consumer. |
| Holding.value and cost on broker sheets | zerodha_holdings.valuation(row) calculates both separately. Check as_of and client before publishing. |
| Assumed first PPF credit | unsigned_amount holds the magnitude. Supply an independently verified opening_balance as Decimal to obtain a signed first row. |
| Joined items and estimated external charge | Item, Payment and Adjustment tuples. Inspect quantity, line_total, is_store_credit, status and store_type. |
| Email send date as order date | Amazon and Swiggy preserve sent_at. A missing purchase date requires review. |
| File ownership by filename | Check identity(path) when supported. meta(path) can include routing hints and cannot prove identity. |

Consumers should reject incomplete postings before writes. Keep alerts out of posted totals and handle cancellations and refunds separately. A generated order key, normalised sign, aggregate, enum classification or exchange time zone is a convention of the adapter. Do not present it as independently printed evidence. Keep the original source when a later extraction needs a new field.

## Structural reports

Every built-in reader exposes `parse_with_report(path)`. Pass supported options such as an opening balance by keyword. Existing `parse` calls keep their previous behaviour. Use the report API when deciding whether to import. Check `coverage` before consuming `records`. Failed reports contain no records. Warnings retain usable records. Findings carry fixed codes and one-based locations where known. Zero means unspecified. CSV positions count logical rows. Only findings and counts are suitable for logs. File access, missing dependencies and resource failures may raise.

| Inputs | What is checked |
|---|---|
| ICICI card CSV | Known seven-column layout, metadata, dated rows and unexpected sections. Headerless variants produce a warning. |
| SBI and ICICI sheets, Zerodha holdings | Header and populated column checks, additional sheets and source row counts. Supplemental sheets need review. |
| Zerodha ledger and tradebook | Column names, duplicates, row width and record count, excluding ledger opening and closing rows. |
| SBI PPF | Table headers when present, cell widths and transaction count. The holdings reader returns the latest balance. |
| Statement PDFs | Every page needs extractable text. More lines starting with a date and containing a decimal amount than posted records and recognised SBI Card memos triggers review. Summary lines can trigger this check. Rows without that pattern can escape it. |
| Other finance PDFs | Page text presence only, in addition to the reader's existing validations. |
| Bank and card alerts | One output per input. Combined messages require separate checking. |
| Blinkit and Humble | Selected capture slots or JSON fields, duplicate orders and structural checks. Legacy Blinkit arrays are unassessed. |
| Amazon archives | Recognised member names, duplicate members and skipped files. No complete column inventory. |
| Steam and Google Play histories | Transaction rows or price-line counts. |
| Receipt readers | Compare receipt markers with records. This cannot verify every line item. |

A reported scope such as `page_text_checked` identifies one check. It cannot certify complete extraction. A missing text layer can also indicate a blank page. Review these before importing. Keep the original intact and reprocess with an updated reader.

## Coverage limits

The source guides describe supported layouts. Currency symbols, issuer-specific conventions and English-language labels have limited coverage. HTML exporters retain selected fields and intentionally omit credentials and contact data. Relative Blinkit dates remain text. Saved email bodies require the layout specified by their adapter. A PDF needs a readable text layer. The CAS reader depends on the upstream extraction. Unrecognised prose, arbitrary new columns and unsupported ZIP members are not covered by a universal completeness check. Use synthetic fixtures to extend an adapter and compare original counts, totals, stable IDs and corrections in an isolated consumer before deploying a new version.

## Local candidate builds

```sh
SETUPTOOLS_SCM_PRETEND_VERSION=0.3.0rc2 uv build --package indian-finance-parsers
SETUPTOOLS_SCM_PRETEND_VERSION=0.2.0rc3 uv build --package purchase-history-parsers
python3 scripts/check_dist.py dist/*.whl dist/*.tar.gz
```

Install the two wheels explicitly into an isolated consumer environment. Public release versions are derived from tags. A local build does not publish anything.
