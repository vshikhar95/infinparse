# SBI PPF account

## Source and parser
State Bank of India Public Provident Fund account. Two parsers read the same saved page:
`importers/sbi_ppf` (the transactions, as a statement) and `portfolio/sbi_ppf` (the current balance, as a holding).
Base install.

## Official site
<https://onlinesbi.sbi/> or the YONO app. Open the PPF account → transactions / mini statement.

## How the file arrives
Save the transaction table page from your browser as HTML (File → Save Page As). The table markup on that page is
escaped text, which the parser reads as is.

## What to pick
The full transaction list for the account, newest first as the page shows it.

## Password
None.

## What you get

Saved transaction page → postings with balances. Amount signs after the first row follow balance changes. The first direction cannot be verified from changes alone. No interest classification. The portfolio reader provides the last reported balance, without a made-up account or ISIN.

- **Holding** — `account`, `as_of`, `kind`, `name`, `price`, `source`, `units`, `value`
- **Txn** — `amount`, `balance_after`, `currency`, `date`, `direction`, `narration`

## Assumptions and quirks

The first unsigned_amount stays separate from amount. Supply a verified opening_balance to sign it. The helper verifies the difference against the first printed balance.
