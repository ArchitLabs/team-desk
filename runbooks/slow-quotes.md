# Slow quotes

Keywords: slow, performance, large orders, lookup, profile

When a quote takes longer than a second:

1. Time it with the order that is slow, not a small one: `python -m cProfile -s cumtime quotes.py`.
2. Look for work done once per line that could be done once per SKU, such as a catalog lookup.
3. Fix the slowest thing first, and time it again with the same order.
4. Add a test with a large order that fails if the quote takes more than a second.
