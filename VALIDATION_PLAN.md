# Validation and Accuracy Plan

## Automated validation

The automated suite validates:

- Chainage parsing and formatting
- Structure normalization
- Span parsing
- Missing source detection
- Full-sample audit execution
- Observation-ID uniqueness
- Required evidence fields

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The automated checks exercise utility parsing, source inventory, sample-audit output shape, stable finding IDs, upload isolation, review history, and Excel report generation. They are regression checks, not engineering accuracy measurements.

## Current sample execution

Three sequential local runs of the bundled NH-753B sample each scanned 650 PDF pages, found 12/12 configured source classes, and produced 19 candidate observations. Elapsed times were 14.14, 15.25, and 15.16 seconds (14.1–15.3 seconds). This is a preliminary observation from one Windows/Python 3.13 environment; hardware details were not recorded, and it is not a formal performance benchmark.

The generated sample workbook was reopened and checked: it contains 19 observations with 19 unique IDs, the `Appraisal_Observations`, `Export_Summary`, and `Read_Me` sheets, and no executable Excel formula cells. These checks establish workbook structure and safe string handling, not correctness of the engineering observations.

## Officer-labelled benchmark

Before public or production use, an officer-marked benchmark should contain at least 30 findings and 30 confirmed non-findings across reports, schedules, drawings and BOQs.

Each benchmark record should include:

- Source document
- Page/sheet/row
- Gold status: True finding or Not a finding
- Severity
- Category
- Applicable requirement
- Officer rationale

## Create and evaluate a labelled benchmark

Generate a workbook for the current sample run:

```powershell
python -m src.benchmark --template outputs/officer_benchmark_template.xlsx
```

Have qualified reviewers complete every row in `Candidate_Reviews`, including a rationale and qualification. Independently inspect the complete source bundle and list all confirmed issues in `Gold_Findings`; enter the matching `obs_id` for a detected issue and leave it blank for an issue the system missed. Do not construct the gold list from the system's observations alone. Regenerate the template after changing the data, rules, or audit code.

Evaluate the completed workbook against that same dataset and rule set:

```powershell
python -m src.benchmark --labels outputs/officer_benchmark_completed.xlsx
```

The evaluator rejects unlabeled/stale candidates and inconsistent candidate-to-gold matches. It reports precision, recall and F1 only when it has complete candidate labels and an independently populated gold-finding list. These metrics describe that reviewed sample and do not establish production performance.

## Metrics

- Precision = confirmed findings / reported findings
- Recall = detected known findings / all known findings
- F1 = harmonic mean of precision and recall
- Source coverage = present required source classes / required source classes
- Processing time = elapsed seconds per DPR
- Officer agreement = accepted findings / reviewed findings

## Reporting rule

No officer-labelled benchmark is currently available, so precision, recall, false-positive rate, officer agreement, and time savings are **not measured**. The team should publish those metrics only after qualified reviewers label the benchmark and the results are independently checked. Do not describe sample-run counts, source coverage, or processing time as accuracy.
