# Bajaj Finance fixed deposit

## Source and parser
Bajaj Finance fixed deposits, deposit receipt PDFs. Parser `portfolio/bajaj_fd`, base install.

## Official site
<https://www.bajajfinserv.in/>. Receipts are also available from the customer portal's fixed deposit section.

## How the file arrives
An email attachment when a deposit is opened or renewed, or a portal download.

## What to pick
One receipt per deposit, for open and closed deposits alike.

## Password
Some receipts are protected, with the convention stated in the email. Decrypt first if needed.

## What you get

parse() returns deposit terms including printed interest and renewal information. Principal plus interest must agree with maturity. Empty nominee slots and duplicate amounts in words are omitted.

- **Deposit** — `amount`, `cumulative`, `currency`, `deposit_no`, `deposited`, `first_interest_date`, `guardian_name`, `interest_amount`, `issuer`, `matures`, `maturity_amount`, `nominee_present`, `nominee_type`, `nominees`, `payout`, `payout_bank`, `payout_ifsc`, `rate`, `renewal_no`, `scheme`, `tds_waiver`, `tenure_days`, `tenure_months`
- **Identity** — `account_number`, `address`, `customer_id`, `email`, `holder_name`, `pan`, `phone`

## Assumptions and quirks

The labelled channel and manager_code fields are optional. Deposit amount in words is a duplicate representation.
