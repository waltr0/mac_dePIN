# Paired evaluation of motion checks in DePIN

[Data](outcomes.csv) · [Results](summary.json) · [Earlier working paper](../validation/paper.pdf) · [Original simulation and field checks](../validation) · [Model accounts](../depin)

A signature identifies a signing key. How much do the motion checks tell us about a claim of physical work? This extension compares rules on the same vehicle windows, then examines how much a longer observation changes the result. It preserves the [original benchmark release](https://github.com/waltr0/mac_dePIN/tree/563b59843037654be341ec2deee6023d4b7ad336). The earlier PDF predates this comparison.

## What changed when the rule changed?

The primary analysis uses six position fixes per window. The VeReMi NextGen simulation supplies the labels. A challenge to a negative window counts as a false alarm.

| Rule | Positive windows challenged out of 884 | False alarms out of 3,544 |
|---|---:|---:|
| Speed alone | 295 | 3 |
| Speed and acceleration | 296 | 7 |
| Adapted simple speed check at 10 m/s | 296 | 19 |

Adding acceleration caught one more positive and produced four more false alarms. The last two rules flagged equal numbers of positives but disagreed on 18 windows from 10 sender groups. Each caught three positives the other missed. The adapted rule also challenged 12 more negative windows. [All seven settings and paired intervals](summary.json) are available.

## What changed with more observations?

For each of 1,371 sender groups, we used the same starting instant across all three conditions and window lengths. Each row below describes the same 4,113 windows truncated to a different number of fixes. The joint rule challenged a window if either component failed.

| Fixes | Positive windows challenged out of 817 | False alarms out of 3,296 |
|---|---:|---:|
| 3 | 264 | 5 |
| 6 | 271 | 7 |
| 12 | 273 | 10 |

These windows overlap the primary sample. The comparison tests motion plausibility. It cannot establish actual fraud, field accuracy or monetary returns. The [nine signed scenarios and six illustrative accounts](../depin) remain a separate experiment.

## Check the archived results

Run from the repository root with assertions enabled. The checks use the Python standard library. The release used CPython 3.12.14.

~~~sh
python research/paired/check.py
python research/paired/summarize.py
python research/depin/verify_counts.py
python research/validation/report.py --verify
~~~

The first command verifies file digests, recalculates all 40 confusion matrices with SQLite and reruns the sender bootstrap. The second prints the paired results. The final commands check the earlier model accounts and benchmark results. The SQL cross-check and the original calculations were both performed within this project.

## Read the outcomes

Each line of outcomes.csv is a simulated sender under one road setting and one position condition. The key within a sample is road, sender, condition and number of fixes. The values are derived outcomes, with no coordinates or keys. The primary sample has 4,428 six-fix windows from 1,476 sender groups. The nested sample has 4,113 windows from 1,371 groups at each of three lengths. These are the prefixes of the same twelve-fix run. There are 16,767 stored rows across all analyses. The records overlap and must never be added to claim a larger independent sample.

- **positive** equals one when the source labels a significant deviation. All labels within the retained windows agree. A negative message can include a deviation smaller than the source threshold.
- **speed_pass** and **accel_pass** equal one for a pass. The joint rule passes when both pass.
- **`ssc_*_pass`** records pass indicators for a window version of the simple speed check. The number in the column name is the maximum tolerated absolute discrepancy in metres per second. For each consecutive pair, the analysis compares displacement per second with the sender speed at the later fix. One discrepancy above the limit challenges the window. The check uses an extra reported field and does not exactly reproduce the original message-level evaluation. All settings from Table 3 of [van der Heijden, Lukaseder and Kargl (2018)](https://arxiv.org/abs/1804.06701) are reported. The middle value of 10 m/s is a descriptive reference. It was not selected for best performance.
- **original_start** records whether a prefix starts at the earliest available run of that length. In the nested analysis, 339 three-fix and 267 six-fix windows differ from that earlier selection. The reconstructed twelve-fix times match across the three conditions within each sender group.
- **summary.json** lists counts as [positive windows challenged, negative windows challenged]. The two comparison blocks also list the numbers challenged only by each rule and the count of distinct affected sender groups. Each pair of percentile intervals gives the change in sensitivity followed by the change in false alarm rate, in percentage points. Rows for one sender travel together in each of 5,000 bootstrap draws within each road. The random seed is 775. The lower and upper order statistics are 125 and 4,875. Results are descriptive and conditional on these simulations.

## Rebuild from the source data

In a fresh virtual environment, place the six unmodified InTAS archives in a local folder named data at the repository root. Use the filenames and URLs in the [source manifest](../validation/sources.csv). The program checks the SHA256 digests, combines identical receiver copies and checks the original six-fix decisions against the archive before evaluating matched prefixes.

~~~sh
python -m pip install -e . -r research/validation/requirements.txt
python research/paired/paired.py . data rebuilt.csv
python -c "from pathlib import Path as P; assert P('rebuilt.csv').read_bytes() == P('research/paired/outcomes.csv').read_bytes()"
~~~

See the [earlier study](../validation) to rerun all twelve source archives. The raw files remain with their providers.

## Attribution

Derived data retain [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) attribution. Filtering, timestamp alignment, grouping, conversion of coordinates, scoring and aggregation have been applied. The data creators have not assessed this analysis.

- A. Hermann, J. N. Remmers, D. Eisermann, B. Erb and F. Kargl (2026). [VeReMi NextGen](https://doi.org/10.5281/zenodo.19665762), low density urban and highway test partitions. [Source label definitions](https://veremi-dataset.github.io/veremi-nextgen).
- A. B. M. Musa, C. Baker, E. Eftelioglu and A. Roy Chowdhury (2022). [Amazon Science vehicle trajectories](https://github.com/amazon-science/precision-gnss/tree/264270abf9d48fb38068e250f504bed9abd48f40).
- J. J. López Escobar, P. Fondo-Ferreiro, F. J. González-Castaño and F. Gil-Castiñeira (2024). [Sálvora radio dataset](https://doi.org/10.5281/zenodo.13835721).
- Max Planck Institute for Biogeochemistry (2024 and 2025). [Jena weather archives](https://www.bgc-jena.mpg.de/wetter/weather_data.html), roof and Saaleaue.

The six original accounts use illustrative unit costs. No part of the simulated credit comparison is an observed reward or a realised net return.
