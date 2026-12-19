# Software Forgery and the Economics of Proof of Physical Work in DePIN

A verification decision and an economic incentive answer different questions. This study reports both using synthetic scenarios in three reference models. No live network, transaction history or market price data entered the experiment.

[Reference models at the study revision](https://github.com/waltr0/mac_dePIN/tree/13c8a48fd4da5598f0613d73fe750e4af7430471)

## Reading the tables

- **decisions.csv** (Table 1) covers four sensing, three coverage and two location scenarios. Five passed the initial check. A cross-device comparison flagged one of those five for review. A flag leaves the final decision open.
- **controls.csv** (Table 2) contains eight checks on the four remaining cases. The same scenarios appear twice.
- **profiles.csv** (Table 3) contains the six scenarios with economic assumptions. Three had positive net balances under the assigned costs.
- **accounting.csv** compares total balances across cost assumptions. Three, four, three and zero profiles were positive under assigned, replacement, floor and physical costs respectively.
- **participation.csv** compares one unit for a single 90-day period. With a setup charge of 250, operating expenses of 4.5 and receipts of 216, each party lost 38.5 model units. The other rows spread setup costs across two or four periods.
- **provenance.csv** records the paths and hashes of the source files in the original supplement.

These records come from Supplement S1. All amounts use illustrative units. An unprofitable false claim alone tells us little about deterrence if an honest participant would incur the same loss.

## Check the reported results

From this folder, use Python 3.10 or newer. The script reads the included CSV files with the standard library and requires no network access.

    python verify_counts.py

Expected output

    9 cases | 5 initial acceptances | 4 unflagged | 3 of 6 positive balances | -38.5 units each

The check verifies the table digests and recomputes the selected counts or means. It does not rerun the original experiment.
