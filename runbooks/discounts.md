# The bulk discount

Keywords: discount, bulk, bulk discount, reprice, repriced, quote total

An order of 10 or more items of one SKU gets 10% off the whole order. The rule lives in `pricing.py`
(`BULK_MIN_ITEMS`, `BULK_DISCOUNT`).

- The discount is applied once, when the total is worked out from the price list.
- Repricing a quote works the total out again from the price list. It never starts from a total that already has
  the discount in it.
- A quote and a fresh quote for the same order must give the same total. Add a test for any change that could break
  this.

The README should state the rule with an example: 12 mugs at $2.50 is $30.00, less 10%, $27.00.
