# NHAI DPR Guard

**Evidence-first highway DPR appraisal assistance for human reviewers.**

NHAI DPR Guard is a working prototype for the NHAI Innovation Hackathon 8.0 problem statement. It inventories a submission, runs a focused set of deterministic technical and consistency checks, shows source evidence, records an officer's decision, and exports an appraisal matrix.

> **Scope and safety:** this prototype is not a complete DPR checker, a substitute for an IRC/MoRTH expert, or an approval system. Findings are candidates for officer review. Confidence is marked **Uncalibrated** until assessed against an officer-labelled benchmark.

## What makes the approach useful

The central contribution is not another document chatbot. It connects extracted engineering facts to configured checks and cross-document comparisons, preserves the source location, and keeps officers in the decision loop.

- **Traceability:** observation fields include source document, extracted values, applicable requirement, suggested action, and page/sheet/row evidence when available.
- **Stable review links:** finding IDs derive from finding content and evidence, so a reordered audit cannot attach a saved officer decision to a different finding.
- **Submission isolation:** choose either the bundled NH-753B sample or one uploaded submission; uploaded sources and officer decisions are kept in a content-addressed workspace.
- **Highway context:** chainage and structure data can be displayed along the corridor rather than as an unstructured list.
- **Practical scope:** current checks cover source presence, TCS arithmetic/continuity, pavement conflict, drawing structures, geometry and BOQ workbook integrity.
- **Human control:** findings remain pending until an officer accepts, modifies, or dismisses them.
- **Honest uncertainty:** rule execution is deterministic, but extraction confidence and end-to-end accuracy have not yet been calibrated.
- **Model status:** the current prototype does not train or run a machine-learning model; it applies configured deterministic checks.
- **Coverage awareness:** pages with little extractable text are flagged for manual/OCR follow-up; this is not itself OCR.

## Product walkthrough

![Five-step product walkthrough from upload through export](docs/assets/product-workflow.svg)

1. **Upload** one ZIP bundle or supported PDF, XLSX, or KMZ files.
2. **Inventory** the source classes expected by the prototype.
3. **Validate** the extracted values with configured checks.
4. **Review** an observation against its source and record an officer decision.
5. **Export** an Excel observation matrix and summary.

The dashboard also offers chainage-oriented finding visualization, severity/category filters, search, a source-evidence review view, and technical details and limitations.

## System architecture

![System architecture from source bundle to officer-reviewed matrix](docs/assets/system-architecture.svg)

```mermaid
flowchart LR
    A[DPR bundle: PDF, XLSX, KMZ] --> A0[Validate and isolate one dataset]
    A0 --> B[Source inventory]
    B --> C[PyMuPDF / pandas / openpyxl / KMZ parsers]
    C --> D[Normalized evidence and source references]
    D --> E[Configured deterministic checks]
    R[Versioned YAML rules] --> E
    E --> F[Evidence-derived stable observation IDs]
    F --> G[Streamlit corridor dashboard]
    G --> H[Officer evidence review]
    H --> I[Append-only decision log]
    H --> J[Excel appraisal matrix]
```

### Technology

| Layer | Current implementation |
|---|---|
| App | Python and Streamlit |
| PDF parsing/evidence | PyMuPDF |
| Workbook parsing | pandas and openpyxl |
| Charts | Plotly |
| Rule configuration | YAML |
| Alignment | KMZ/KML with Python ZIP and XML parsers |
| Review and export | Streamlit forms, local JSON review log, xlsxwriter |

## Implemented checks

- Required-source inventory and coverage percentage
- PDF text coverage scan that flags pages needing manual or OCR review
- TCS schedule segment length arithmetic and chainage continuity
- BC thickness discrepancy between Schedule B requirement and TCS drawings
- Plan & Profile structure span completeness and classification/chainage comparisons
- Horizontal curve radius and vertical gradient checks
- Duplicate/misspelled cost estimate worksheet checks
- Cached spreadsheet error scan
- Road furniture and KMZ alignment inventory statistics

The rules are configurable in [`rules/irc_rules.yaml`](rules/irc_rules.yaml). Clauses and thresholds must be checked by a qualified reviewer before use beyond this prototype.

## Sample-run facts

On the supplied NH-753B sample bundle, the current audit engine reports:

- **12/12** configured source classes present
- **650** PDF pages scanned; **10 pages** fell below the 50-character extraction threshold (**98.5%** above threshold)
- **126** TCS segments, covering **56,230 m**
- **242** horizontal curves and **132** vertical records scanned
- **173** main-road and **43** service-road profile structures extracted
- **74** estimate workbook sheets inspected
- **19** candidate observations in the latest run, including a low-text coverage warning and a workbook formula-error candidate

These are execution counts, **not accuracy metrics**. They do not prove that every finding is correct or that all real issues were detected. The latest run found 1,321 cached formula cells with Excel error values; this count is not interpreted as 1,321 independent root causes. The first cited example is `Normative!A12`. All such cells need workbook-owner review and recalculation.

Three sequential local runs of the bundled sample took **14.1–15.3 seconds** each while scanning 650 PDF pages. This is preliminary timing from one Windows/Python 3.13 environment, not a formal benchmark or service-level guarantee. **Precision and recall remain unmeasured** because there is no officer-labelled benchmark.

## Run locally

### Requirements

- Windows, macOS, or Linux
- Python 3.10+
- Packages from `requirements.txt`

### Start the app

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.port 8510
```

Open `http://localhost:8510`.

The repository includes sample project inputs under `data/raw/`. The sample material is for the hackathon only; do not redistribute or publish it. Use **Dataset to audit** in the sidebar to select the bundled sample or the uploaded submission. The engine scans only the selected dataset, and officer decisions are stored separately for each.

Uploads accept PDF, XLSX, and KMZ files directly or inside ZIP archives. ZIP paths are checked before extraction, archive entries are bounded, unsupported file types are ignored, and duplicate source basenames are rejected rather than selected ambiguously. Compressed inputs and total extracted content are limited to 500 MiB; archives are staged before being made available to the audit.

### Generate the bundled sample report

```powershell
python -m src.generate_sample_report
```

This writes [`outputs/sample_audit_report.xlsx`](outputs/sample_audit_report.xlsx), an Excel workbook with the observation matrix, source references, summary, and plain-language review guide. It contains derived sample findings and is for the hackathon purpose only; do not publish it or the sample source material publicly.

To prepare the accuracy assessment, create a separate officer-label workbook with `python -m src.benchmark --template outputs/officer_benchmark_template.xlsx`. After qualified reviewers complete both review sheets against the full source bundle, run `python -m src.benchmark --labels outputs/officer_benchmark_completed.xlsx`. The evaluator refuses incomplete or inconsistent labels; do not report accuracy until the gold findings have been independently established. See [`VALIDATION_PLAN.md`](VALIDATION_PLAN.md).

### Run tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py src tests
```

## Review and exports

1. Select an observation in **Review findings**.
2. Inspect the extracted value, comparison requirement, source location, and PDF page where available.
3. Record **Accepted**, **Modified**, or **Dismissed**, with remarks.
4. Download the Excel review report. It includes observations, evidence references, an export summary, and a plain-language guide.

Officer decisions for the bundled sample are saved locally in `data/officer_reviews.json`; uploaded-submission decisions are saved alongside that content-addressed submission under `data/uploads/`. This prototype has no authentication or multi-user controls; do not treat these JSON files as a secure production audit log.

If a saved event no longer matches a current finding (for example, from an older sequential-ID version), the app warns and leaves it unapplied rather than risking a decision being attached to the wrong observation.

## Before submitting

The prototype and its documentation do not establish administrative eligibility. The notice reviewed for this project lists **7 December 2026 at 11:00 AM** as the deadline; recheck the official channel for updates. Confirm the team's registration, eligibility, and required submission format against the notice. Keep the sample DPR and derived sample report within the authorized hackathon purpose.

## Competition comparison

See [`COMPETITIVE_ANALYSIS.md`](COMPETITIVE_ANALYSIS.md) for a source-linked, qualitative comparison with adjacent document-intelligence and infrastructure-delivery products. In brief:

- Cloud document AI products provide powerful OCR, layout/table extraction, classification, or custom field extraction.
- Infrastructure delivery platforms provide governed document collaboration, model coordination, and civil workflows.
- DPR Guard's hackathon proposition is a narrower domain-specific layer: configure highway checks, compare values across DPR sources, locate findings by chainage, and route them to an officer.
- Public sources reviewed did not establish that these adjacent offerings provide this exact NHAI-specific workflow out of the box. That is a bounded research finding, **not proof that no competing solution exists**.

## Documentation

- [Concept note](CONCEPT_NOTE.md)
- [Competitive analysis](COMPETITIVE_ANALYSIS.md)
- [Architecture and validation](ARCHITECTURE.md)
- [Validation and accuracy plan](VALIDATION_PLAN.md)
- [Five-minute demo script](DEMO_SCRIPT.md)

## Known limitations and next work

- No default OCR path for scanned PDFs.
- A low-text threshold is only a heuristic; image-only drawings may be flagged, and text-heavy scanned pages may not be.
- Extraction depends on source layout and is not benchmarked on a labelled set.
- Rules are a small curated subset, not a complete or automatically updated IRC/MoRTH/NHAI library.
- BOQ checks detect workbook integrity signals but do not constitute a complete quantity/cost audit.
- Review persistence is local-file based and has no authentication, role separation, or tamper-evident store.
- Upload handling is bounded and isolated for a controlled prototype demo, not an internet-facing service.
- The app does not establish a measured precision, recall, or time-savings claim.

Priorities for a production pilot: OCR and drawing extraction, broader rule coverage, officer-labelled evaluation, rule versioning and approval, secure document storage, authenticated reviewer workflow, and independent engineering validation.
