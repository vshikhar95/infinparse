# Zerodha Contract Note

## Source and parser
Use `trades/zerodha_contract_note` for a saved PDF document.

## Official site
<https://console.zerodha.com/>

## How the file arrives
Save the original attachment or export locally. For email, use the decoded message body.

## What to pick
One PDF file per call. Keep headers when the format requires them.

## Password
Pass the password separately to the PDF reader or decrypt in memory.

## What you get

Equity rows preserve order and trade clocks, exchange, brokerage, net rate and total. Gross price is unknown. Use contract_note() for the printed settlement, obligation, tax and levy figures. Derivatives are outside scope.

- **ContractNote** — `contract_no`, `currency`, `settlement_date`, `settlement_no`, `trade_date`
- **Identity** — `address`
- **Trade** — `brokerage`, `closing_rate`, `currency`, `date`, `exchange`, `isin`, `net_rate`, `net_total`, `order_clock`, `order_id`, `price`, `quantity`, `segment`, `series`, `side`, `symbol`, `trade_clock`, `trade_id`

## Assumptions and quirks

contract_note() also retains pay_in_out, net_amount, brokerage, exchange_txn, clearing, cgst, sgst, igst, stt, sebi and stamp. Blank charges remain unknown.
