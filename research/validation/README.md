# External checks of proof of physical work

[Working paper (PDF)](paper.pdf) · [Results](results/summary.json) · [Original accounts](../depin) · [Source manifest](sources.csv)

The study asks whether software claims about absent physical work pass verification and show a positive balance. The original signed cases, external simulation and field observations answer different parts of that question. They have separate denominators.

## Main result

The location verifier's speed and acceleration checks were evaluated together on the reserved test partition of VeReMi NextGen. An independent implementation computed displacement directly from the source coordinates. No motion decision differed. The dataset creators provided the labels. The implementations and analysis in this repository come from the same project, with no separate laboratory replication.

| External label | Challenged | Passed | Total |
|---|---:|---:|---:|
| Positive | 296 | 588 | 884 |
| Negative | 7 | 3,537 | 3,544 |
| Total | 303 | 4,125 | 4,428 |

Sensitivity was 33.48% and the false alarm rate was 0.20% against these labels. An illustrative policy giving one unit per pass would allocate 588 of 4,125 units to positive windows. This describes the test mix only. The six historical net accounts use their original model costs. The audit recalculates all 24 balances across four cost conventions from eligibility, unit counts and the stated schedule using fractions.

## Reproduce the results

From the repository root, CPython 3.12.14 was used for the release. The first two commands require only the standard library.

```sh
python research/depin/verify_counts.py
python research/validation/report.py --verify
```

For a full rerun, use a fresh virtual environment and download the twelve files in [sources.csv](sources.csv) into a separate local folder named `data` using the filenames in the first column. Keep each archive intact. The source sizes and SHA256 digests identify the inputs. Plan for about 560 MB of compressed inputs and additional memory for the nested simulation logs. The evaluator reads only local files and checks each digest before parsing. No credentials or live endpoints are required.

```sh
python -m pip install -e ".[dev]" -r research/validation/requirements.txt
python -m pytest tests research/validation
python research/validation/evaluate.py data rerun
python research/validation/report.py rerun
python research/validation/report.py rerun --verify
```

The final check validates the six regenerated CSVs against the release digests and recalculates the summary before comparing it to the archived JSON. Core comparison environment used cryptography 50.0.2 and pytest 8.4.2. The optional reference dependencies are pinned in [requirements.txt](requirements.txt). Older Python versions may sum floats differently in the historical station comparison. The corrected check uses decimal temperatures.

## How to read the files

* **flow.csv** records received copies, unique transmissions, senders and eligible senders for each road, condition and window length. The same simulation is reused across conditions and lengths. Never sum the source counts over those rows.
* **senders.csv** contains one window per eligible sender per condition and length. Sender IDs refer to simulated vehicles. Duplicate receiver copies must agree on the position and label. The grouping key is road and sender ID across pseudonyms. The first contiguous block at one second intervals is chosen without using labels. A positive window has at least one message marked by the dataset. Zero can include deviations below the dataset threshold. Speed and acceleration columns are pass indicators. The Euclidean columns are separate calculations on the original plane. A challenge occurs when either check fails.
* **summary.json** gives confusion matrices by road and condition. The principal analysis uses six fixes. Three and twelve fixes change eligibility. A second check assigns one of the three sorted conditions per sender using the SHA256 integer of `road/sender` modulo three. Percentile intervals use 5,000 bootstrap samples of senders within each road, with all conditions kept together, seed 775. They describe variation across these senders, conditional on the two simulations. The evaluation was exploratory and used no label fitting.
* **drives.csv** pairs two receivers at whole GPS seconds. Complete disjoint six second blocks begin on a GPS second divisible by six. The distance columns count blocks with a maximum paired discrepancy above 10 or 50 m. These are descriptive cutoffs. Both receivers can have errors.
* **links.csv** summarises individual gateway receptions by unit and gateway. Zero RSSI and zero SNR together denote a missing link for this analysis. The column `both` uses distance and signal to noise. The column `all` includes received power using assumed parameters of 14 dBm and 868 MHz. **packets.csv** counts packets by observed and qualifying links. Three gateways cannot meet the model's four witness minimum. Timing, ownership and independence remain untested.
* **hours.csv** contains daily counts of complete paired hours, each with six ten minute observations. End stamps are shifted back one interval. Four checks on rooftop readings use the observed cadence. The separate temperature comparison uses the second station. Integer hundredths provide the comparison for the 3 °C inclusive limit. The original floating point expression disagreed once on 18 October 2025. The corrected single and fleet checks use decimal arithmetic. The same, day and week columns restrict all three comparisons to the same hours within a calendar year. Mismatched dates are negative controls for temporal association.
* **different** counts any disagreement between a component's pass indicators and the corresponding independent calculations. The archived data support selected physical predicates. A zero count cannot establish optimal thresholds or that the service took place. Tests of the complete local verifier use benign signed fixtures for acceptance, replay history and unregistered identity. The archives do not contain the credentials needed to run full proof decisions.

## Sources and reuse

The four data sources are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the original creators when reusing the derived tables. Changes include filtering, grouping, matching, coordinate conversion, component scoring and aggregation. The original archives are linked in the manifest and remain with the providers.

* A. Hermann, J. N. Remmers, D. Eisermann, B. Erb and F. Kargl. [VeReMi NextGen](https://doi.org/10.5281/zenodo.19665762), 2026. [Label definitions](https://veremi-dataset.github.io/veremi-nextgen). All three position conditions in the urban and highway low density 2 AM test partitions.
* ABM Musa, C. Baker, E. Eftelioglu and A. Roy Chowdhury. [High-accuracy GNSS Localization with Low-cost](https://github.com/amazon-science/precision-gnss/tree/264270abf9d48fb38068e250f504bed9abd48f40), Amazon Science, 2022. Four paired drives.
* J. J. López Escobar, P. Fondo-Ferreiro, F. J. González-Castaño and F. Gil-Castiñeira. [LoRa signal quality and GPS positioning time series dataset](https://doi.org/10.5281/zenodo.13835721), 2024. Sálvora Island.
* Max Planck Institute for Biogeochemistry. [Jena weather archives](https://www.bgc-jena.mpg.de/wetter/weather_data.html), rooftop and Saaleaue, 2024 and 2025.

The separate implementation uses [GeographicLib](https://geographiclib.sourceforge.io/html/python/), the wavelength form of [ITU R P.525](https://www.itu.int/rec/R-REC-P.525/en) and [PsychroLib](https://doi.org/10.21105/joss.01137). It imports no code from the target package. The adapters and selection rules are shared. Thresholds reproduce the historical model. External data do not establish the validity of every threshold.
