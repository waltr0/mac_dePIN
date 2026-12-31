# Motion checks across two traffic settings

[Results](summary.json) · [Window decisions](transfer.csv) · [Sample selection](flow.csv) · [Source files](sources.csv) · [Analysis plan](plan.md) · [Earlier paired results](../paired)

The first comparison used the low-density 02:00 simulation. This analysis repeats the checks on the 07:00 Test partitions without fitting any parameter. We kept both roads and all three position conditions. The short high-density simulations cover 300 seconds per road. The low-density runs cover 7,200 seconds. Changes between settings cannot be attributed to density alone.

## How the rules compare

The sample column shows positive / negative windows. Rule columns show the number of each class challenged. The last column uses the middle tolerance from a published simple speed check, adapted to the window level.

| Time | Sender groups | Sample | Speed | Joint | Agreement at 10 m/s |
|---|---:|---:|---:|---:|---:|
| 02:00 | 1,476 | 884 / 3,544 | 295 / 3 | 296 / 7 | 296 / 19 |
| 07:00 | 1,082 | 640 / 2,606 | 215 / 4 | 216 / 12 | 216 / 21 |

Adding acceleration to speed caught one extra positive window in each sample. It also raised four extra false alarms at 02:00 and eight at 07:00. Three sender groups account for the changes in each setting. The joint and 10 m/s agreement rules each detected the same number of positives within a setting, yet they disagreed on 18 individual windows at 02:00 and 11 at 07:00. Results for all seven tolerances, both roads, individual source conditions and 5,000-draw paired sender intervals are in [summary.json](summary.json).

Against speed alone, the joint check reduces the two-error loss when the relative cost of a missed positive exceeds four at 02:00 or eight at 07:00. Across the ten tested checks, a different rule always attains a lower loss in each sample. This comparison assumes that reported speed is available at no extra cost and that error costs are constant within each class.

The sender is grouped by road and simulation ID. Three conditions for one sender stay together. Position and time identify the selected trajectory within a condition. The first six consecutive one-second observations qualify. We select without labels and require agreement on position, speed and label across repeated receptions. The full group must be available in all three conditions and the timestamp sequences must agree. Mixed-label windows, if any, count as positive.

The reference model evaluates speed and scalar acceleration on recentered coordinates. The independent implementation uses the original plane. Both belong to this project. Agreement between the two is an implementation check. The dataset supplies labels for simulated deviations only. Field service and actual payouts are outside this benchmark. The [nine constructed scenarios](../depin) and their six cost accounts retain separate denominators.

## Verify offline

From the repository root, with Python 3.12 and assertions enabled, run the following. The archive checks use the standard library.

~~~sh
python research/transfer/audit.py
python research/transfer/audit.py --print
python research/paired/check.py
python research/validation/report.py --verify
python research/depin/verify_counts.py
~~~

The first command checks file digests, grouping, sample flow, monotonicity of the tolerance grid and paired implementation flags. It recomputes the headline 07:00 counts with SQLite and compares the two complete summaries with the archive. The second command prints the summaries. The other commands cover the earlier results. The test suite also evaluates all loss intersections, all intervals between them and the unbounded final interval by direct enumeration.

## Reconstruct from public inputs

1. Download the six outer ZIPs listed in [sources.csv](sources.csv) from the data provider. Each row identifies the inner Test member as well as its size, CRC32 and SHA256 checksum. Extract only that member from each outer archive and put all six inner ZIPs, with their original basenames, in an empty folder named data07. The outer and inner ZIP filenames match. The outer ZIPs will fail the checksum test if used as inputs.
2. In a fresh Python 3.12 environment at the repository root, run these commands. Allow several gigabytes of working space. The evaluator reads only local files.

~~~sh
python -m pip install -e . -r research/validation/requirements.txt
python research/transfer/evaluate_transfer.py data07 rebuilt07
python research/transfer/audit.py rebuilt07
~~~

The study used CPython 3.12.14 and cryptography 50.0.2. The final command checks both regenerated CSVs against the published bytes, then verifies the computed results. Instructions for the 02:00 data are in the [earlier paired release](../paired). No private keys or account credentials are needed.

## Reading the files

* **flow.csv** lists received copies, distinct transmissions, senders, six-fix eligible senders, senders matched across all three conditions and mixed-label windows. Within each road, counts from separate conditions can refer to the same underlying senders.
* **transfer.csv** has one row for each retained sender and condition at 07:00. The marked field counts messages with a source flag. The two pass fields are the reference speed and acceleration checks. The plane fields are the independent versions. The seven ssc fields are pass indicators for the discrepancies named in meters per second. The joint rule passes when both components pass.
* **summary.json** lists counts in the order positive then negative. A comparison records the challenges unique to each side. Intervals give the difference in percentage points for sensitivity and then for false alarm rate. The bootstrap preserves roads and samples whole sender groups with replacement within each road, seed 775. It uses order statistics 125 and 4,875 among 5,000 draws. The 02:00 rows are read directly from [the archived windows](../paired/outcomes.csv).
* **loss_regions** gives exact inclusive intervals for the ratio of the cost of a missed deviation to that of a false alarm. A null upper bound means infinity. Each interval solves all linear inequalities for that rule against the nine other checks and the two limiting actions. This descriptive comparison extends the internal plan. It holds error costs fixed and omits telemetry expense. It does not select or fit a rule for deployment.

## Attribution

The [VeReMi NextGen dataset](https://doi.org/10.5281/zenodo.19665762) was created by Artur Hermann, Jan-Niklas Remmers, Dennis Eisermann, Benjamin Erb and Frank Kargl (2026). See the [paper](https://doi.org/10.1109/VNC69225.2026.11629123) and [label definitions](https://veremi-dataset.github.io/veremi-nextgen). Derived data retain [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) attribution. Changes include grouping, deduplication, matching, coordinate conversion, decision scoring and aggregation. The raw data remain with the provider. The data creators have not assessed this analysis.

The agreement check uses the seven settings in Table 3 of [van der Heijden, Lukaseder and Kargl (2018)](https://arxiv.org/abs/1804.06701). It uses a reported speed field and aggregates decisions over windows. This is an adaptation of the message-level check.
