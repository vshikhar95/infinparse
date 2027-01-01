# CAMS / KFintech consolidated account statement (CAS)

## Source and parser
Mutual fund holdings across all fund houses, from the CAMS/KFintech consolidated account statement. Parser
`portfolio/cas`, extra `cas` (it uses casparser).

## Official site
<https://www.camsonline.com/> (Statements → CAS – CAMS+KFintech), <https://mfs.kfintech.com/>, or MFCentral.
AMFI explains the CAS at <https://www.amfiindia.com/>.

## How the file arrives
Requested on the site; the PDF arrives as an email attachment.

## What to pick
The detailed statement, for the period you need (for example from the earliest date to today).

## Password
The password you choose when you request the statement. Pass it as `parse(path, password=...)`.

## What you get

read() exposes holdings and movements. Investor information is available via identity(). Values come from casparser output. Its lookup-enriched attributes are outside the printed-field guarantee. No clamping of nonpositive holdings.

- **FundMovement** — `amount`, `balance_units`, `date`, `description`, `kind`, `nav`, `units`
- **Holding** — `account`, `advisor`, `as_of`, `cost`, `fund_house`, `holder_name`, `isin`, `kind`, `kyc`, `name`, `nominees`, `pan_kyc`, `price`, `registrar_code`, `source`, `units`, `value`
- **Identity** — `address`, `email`, `holder_name`, `pan`, `phone`

## Assumptions and quirks

Only the listed format is supported. A successful read without an independent count does not establish completeness.
