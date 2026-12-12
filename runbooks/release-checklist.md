# Release checklist

Keywords: release, release-blocker, ship, tag

Before demo-service ships a release:

1. Every ticket labelled `release-blocker` is closed, or the team agrees in writing to ship without it.
2. The tests pass on the release branch: `python -m pytest -q`.
3. Every price the release changes has a test with a worked example.
4. Every EU country in the catalog has a VAT rate that finance has confirmed (see the VAT runbook).
5. The changelog says what changed for customers, in their words.
6. Tag the release, then watch the first hour of quotes for errors.

If a release-blocker cannot be closed, say why on the ticket and move the release date. Do not drop the label to
make the list empty.
