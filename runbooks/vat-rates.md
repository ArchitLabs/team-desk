# VAT for the EU catalog

Keywords: vat, tax, eu, eu catalog, country, finance

EU customers see prices with VAT included. The rate depends on the customer's country, and finance owns the rates:
engineering never picks one.

| Country | Standard rate | Status |
|---|---|---|
| Germany | 19% | confirmed by finance |
| France | 20% | confirmed by finance |
| Spain | 21% | waiting on finance |
| Italy | 22% | waiting on finance |

To add a country:

1. Ask finance for the rate, in writing, on the ticket.
2. Add the rate to the table above and to the catalog's rate table, in the same pull request.
3. Add a test: one SKU, the price before VAT, the price after.
4. A country still waiting on finance is not sold to: its quotes refuse with a clear message.

A release that adds EU customers needs every one of their countries confirmed first.
