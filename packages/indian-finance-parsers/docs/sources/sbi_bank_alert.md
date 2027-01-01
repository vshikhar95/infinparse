# Sbi Bank Alert

## Source and parser
Use `importers/sbi_bank_alert` for a saved HTML document.

## Official site
<https://www.onlinesbi.sbi/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One HTML file per call. Keep headers when the format requires them.

## Password
No password parameter.

## What you get

Parse the old and new account alert forms and NEFT notices. A printed UTR, sender and IFSC remain separate. A missing balance stays unknown.

- **Identity** — `account_number`, `holder_name`
- **Txn** — `account_last4`, `amount`, `currency`, `date`, `direction`, `kind`, `narration`, `pending`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
