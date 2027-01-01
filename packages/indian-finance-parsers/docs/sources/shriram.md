# Shriram Finance fixed deposit

## Source and parser
Shriram Finance fixed deposits, deposit receipt (deposit advice) PDFs. Parser `portfolio/shriram`, base install.

## Official site
<https://www.shriramfinance.in/>. Deposit receipts are also available from its customer portal.

## How the file arrives
An email attachment when a deposit is opened or renewed, or a portal download.

## What to pick
One receipt per deposit, for open and closed deposits alike.

## Password
Some receipts are protected, with the convention stated in the email. Decrypt first if needed.

## What you get

parse() returns deposit terms. A missing issuer or payout stays unknown. Nominee presence distinguishes explicit absence from a missing label. Check maturity, term and rate consistency. No current valuation.

- **Deposit** — `amount`, `cumulative`, `currency`, `deposit_no`, `deposited`, `issuer`, `matures`, `maturity_amount`, `nominee_present`, `nominees`, `payout`, `rate`, `renewed_from`, `scheme`, `tenure_months`, `yield_rate`
- **Identity** — `account_number`, `address`, `customer_id`, `email`, `holder_name`, `pan`, `phone`

## Assumptions and quirks

Labelled fields can include maturity_instructions, payout_ifsc, branch, guardian_name and identity fields birth_date, senior_citizen and residency.
