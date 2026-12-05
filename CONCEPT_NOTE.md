# Concept Note: NHAI DPR Guard

## Problem

DPR appraisal currently requires officers to review very large report, schedule, drawing and BOQ bundles manually. This makes exhaustive checking difficult and introduces inconsistency in observations, evidence references and severity.

## Proposed solution

NHAI DPR Guard combines document inventory, deterministic extraction, cross-document comparison and an officer-in-the-loop review workbench.

The system does not act as a general-purpose document chatbot. It produces structured findings only where a source value can be compared with an implemented requirement or another source document.

## Core workflow

1. Inventory the submitted DPR bundle.
2. Extract project-specific values using text, PDF layout, workbook and KMZ parsers.
3. Compare values against configured rule thresholds and related DPR sources.
4. Generate observations with severity, chainage, source reference, extracted value, requirement, suggested action and evidence confidence.
5. Present PDF or workbook evidence to a reviewing officer.
6. Append officer decisions to the local review log and export the appraisal matrix.

The current confidence field is **Uncalibrated**. No statistical reliability or time-savings claim is made without a labelled validation set.

## Current model status

The working prototype uses configured deterministic checks and document parsers; it does not train or run a machine-learning model, and it does not perform OCR. Do not describe the current demo as a trained AI model. The competition notice invites AI/ML and document-intelligence approaches, but does not explicitly require training a new model; the prototype's current emphasis is explainable cross-document checks and source-linked human review.

## Technology stack

- Python
- Streamlit
- PyMuPDF
- pandas/openpyxl
- Plotly
- PyYAML
- XML/KMZ parsing

## Innovation

- Evidence-first findings instead of generic summaries
- Chainage-geospatial dashboard for corridor review
- Cross-document structure and TCS consistency checks
- Machine findings that remain explicitly subject to officer review
- Source coverage score to make incomplete submissions visible
- Configurable rule thresholds for repeatable validation

## Intended application

The prototype is suitable for a pre-appraisal triage workbench:

- Identify high-risk discrepancies for priority review
- Standardize evidence and severity presentation
- Produce an exportable officer observation matrix
- Assist, not replace, Principal and Domain Experts

## Feasibility and scalability

The modular audit-engine design allows each document type or rule to be added independently. Production deployment would require a document-management integration, authenticated review roles, rule lifecycle/version control, OCR scaling and a controlled reference-library workflow.
