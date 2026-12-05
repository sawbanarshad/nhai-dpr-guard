# Architecture, Validation and Limitations

![NHAI DPR Guard system architecture](docs/assets/system-architecture.svg)

## Architecture

```text
DPR Bundle
  -> Bounded ZIP validation / content-addressed staging
  -> One selected dataset (sample or upload)
  -> Source Inventory
  -> Document Parsers
       PDF / XLSX / KMZ
  -> Extracted values
  -> Rule Configuration (rules/irc_rules.yaml)
  -> Cross-document Audit Engine
  -> Structured Findings with evidence-derived stable IDs
  -> Streamlit Review Workbench
       Officer decision
       Highlighted evidence
       Excel export
```

## Validation logic

### Implemented checks

- Required source inventory
- Low-extractable-text page detection (readiness warning only; does not perform OCR)
- TCS segment length arithmetic
- TCS chainage continuity
- Pavement thickness conflict
- Plan & Profile structure span completeness
- Culvert/minor-bridge classification
- Main and service-road structure consistency
- Chainage drift
- Horizontal curve radius
- Vertical gradient
- Cost-estimate duplicate worksheet detection
- Alignment and road-furniture source inventory

### Evidence fields

Every observation carries a stable content-and-evidence-derived ID, category, severity, chainage when available, title, description, source references, extracted values, rule/standard reference, suggested action, evidence status and confidence status. Where a comparison uses two PDFs, both page references are available in the inspector and export. Confidence is currently marked **Uncalibrated**; the project does not claim statistical confidence until an officer-labelled benchmark is evaluated.

### Evidence principles

- Machine findings are not final approvals.
- PDF observations use page and bounding-box evidence where available.
- Excel observations identify sheet and source row where implemented.
- Unsupported claims should not be generated as observations.
- Officers can accept, modify or dismiss a finding and retain remarks.
- The bundled sample and an uploaded submission are audited separately; uploaded review logs are stored with their content-addressed submission.
- ZIP extraction rejects unsafe paths, ambiguous duplicate basenames, and submissions beyond configured entry/size limits.

## Performance assessment

The prototype should be validated against an officer-marked reference set before production use. Accuracy should be reported as:

- Precision: proportion of reported findings confirmed by an officer
- Recall: proportion of known findings detected
- Source coverage: proportion of required source classes present
- Processing time per DPR

At present, no production accuracy claim is made because an officer-marked reference set has not yet been supplied.

Three sequential local sample runs scanned 650 PDF pages and produced 19 candidate observations in 14.14–15.25 seconds each. This is a preliminary timing from one Windows/Python 3.13 environment, with no hardware profile; it is not a formal benchmark. The current prototype uses deterministic configured checks and does not train or run a machine-learning model.

## Limitations

- OCR is not the default for scanned PDFs.
- Pages with little extractable text are heuristically flagged for manual/OCR review; this is not a scan classifier.
- The rule set is intentionally limited and curated.
- Some PDF layout extraction is sensitive to document formatting.
- The evolving IRC/MoRTH/NHAI rule library is not fully digitized.
- Findings must be reviewed by competent NHAI personnel.
- BOQ validation is not a complete quantity and cost audit.
- Cached formula-error cell counts can reflect shared upstream causes or draft formulas; they are review signals, not independent defect counts.
