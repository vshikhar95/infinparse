# Sovereign Gold Bond (RBI certificate)

## Source and parser
Sovereign Gold Bonds held in RBI/bank form (not in demat). Parser `portfolio/sgb`, base install.

## Official site
<https://www.rbi.org.in/>, which issues the bonds. The certificate comes from the bank or post office you bought
through.

## How the file arrives
The holding certificate PDF, usually emailed by the bank or downloadable from its internet banking after allotment.

## What to pick
The RBI certificate. A bank's own copy of the same bond is not parsed.

## Password
Usually none. If protected, follow the issuing bank's convention and decrypt first.

## What you get

Security Code → isin. Units, issue price, consideration paid, settlement and maturity dates are distinct. Calculate units × price downstream. No account is inferred from the ISIN.

- **Holding** — `account`, `acquired`, `as_of`, `cost`, `isin`, `kind`, `matures`, `name`, `nominees`, `price`, `source`, `units`, `value`
- **Identity** — `account_number`, `customer_id`, `holder_name`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
