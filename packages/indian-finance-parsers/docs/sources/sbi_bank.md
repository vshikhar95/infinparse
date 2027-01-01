# SBI savings account

## Source and parser
State Bank of India savings account. Parser `importers/sbi_bank`, extras `excel` and `decrypt`.

## Official site
<https://onlinesbi.sbi/>. In internet banking: My Accounts & Profile → Account Statement → choose the period →
download as Excel.

## How the file arrives
Portal download, named `AccountStatement_<...>.xlsx`.

## What to pick
Excel format. Exports seen so far stop at 2,000 transactions each, so download a long history as several shorter
periods.

## Password
The Excel file is password-protected; the download screen states the convention. Decrypt with
`indian_finance_parsers.decrypt.decrypted(path, password)` (in memory; nothing is written to disk).

## What you get

Details → narration. Ref No/Cheque No → ref. Wrapped details extend the preceding line. Check the running balances, summary totals and counts where printed. Older layouts without an explicit currency need account context.

- **Identity** — `account_number`, `address`, `customer_id`, `holder_name`
- **Txn** — `currency`, `direction`

## Assumptions and quirks

Statement fields include statement_date, period_start, period_end, opening_balance, closing_balance, debit_count, credit_count, total_credits and total_debits. Transactions include date, amount, narration, ref and balance_after. Recognised identity labels include branch, branch_code, ifsc, nominee and ckycr.
