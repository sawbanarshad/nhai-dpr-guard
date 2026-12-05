# Competitive Analysis

**Research snapshot:** 5 December 2026  
**Purpose:** position NHAI DPR Guard honestly against public adjacent products and common review workflows.

## Executive view

The reviewed products show that document OCR/layout extraction and infrastructure project data collaboration are established capabilities. The hackathon opportunity is to combine those capabilities with the narrower highway-DPR appraisal loop: extract engineering values, compare them across submitted sources and versioned requirements, locate discrepancies by document and chainage, and keep an officer responsible for the decision.

We found no public product evidence in the reviewed sources establishing a like-for-like, out-of-the-box automated NHAI DPR compliance appraisal product. This is **not proof that no such product exists**; procurement-specific, private, or unpublished solutions may exist.

## Qualitative comparison

| Capability | NHAI DPR Guard prototype | Azure Document Intelligence | Google Document AI | Bentley ProjectWise | Manual appraisal |
|---|---|---|---|---|---|
| Document OCR/layout/table extraction | Parses text/layout from the provided PDFs and workbooks; no default OCR for scanned pages | Public docs describe OCR, layout/tables, prebuilt and custom models | Public docs describe OCR, layout, extraction, classification and processors | Product page describes engineering project data/document workflows, not a general OCR platform | Human extraction |
| Highway-specific rule checks | Yes, for a limited configured set | Not established by the general document-processing overview; can be used as an extraction component in a custom solution | Not established by the general platform overview; can be used as an extraction component in a custom solution | Civil design validation and infrastructure delivery workflows are described; NHAI DPR rule appraisal not established by cited page | Domain experts can apply all relevant judgement, but processes vary |
| Cross-document DPR consistency | Implemented for selected TCS/drawing/pavement/geometry cases | Requires application-specific comparison and rule logic | Requires application-specific comparison and rule logic | ProjectWise manages connected project data and engineering workflows; exact DPR checks not established by cited page | Possible but manual and dependent on reviewer time |
| Chainage-oriented finding view | Yes, for observations with parsed chainage | Not a stated core capability in the overview | Not a stated core capability in the overview | Geospatial project views are described, but this prototype's observation-by-chainage workflow is not established by cited page | Can be maintained manually |
| Source-linked observation matrix | Structured fields, including file/page/sheet/row where currently captured | Structured extraction output; application must define the compliance finding | Structured processors and outputs; application must define the compliance finding | Document collaboration, issue and review capabilities; a comparable generated DPR matrix is not established by cited page | Can be authored manually |
| Human approval | Officer accepts/modifies/dismisses a finding in the prototype | Depends on the solution built around the service | Depends on the solution built around the service | Review/approval workflows are product capabilities | Inherent |
| Evidence of accuracy | Not measured yet; confidence uncalibrated | Product-level extraction claims are not a benchmark of this application | Product-level extraction claims are not a benchmark of this application | Product marketing is not a benchmark of this application | Depends on audit protocol and reviewer |
| Deployment maturity | Hackathon proof of concept | Commercial cloud service | Commercial cloud service | Commercial infrastructure platform | Existing organizational process |

This table compares documented product scope and the current code, not independently measured performance. A check marked as “not established” means the cited public overview does not establish it; it does not claim the product cannot be customized to provide it.

## What we do better for this problem

### 1. Appraisal-specific output rather than extraction alone

Document AI services return OCR, structure, tables, fields or entities. DPR Guard adds a domain-specific check stage and formats a finding with source values, comparison requirement, severity and a suggested follow-up.

### 2. Corridor context

Findings with chainage are plotted against the project corridor. That can help an officer prioritize geographically clustered issues instead of reviewing only a flat spreadsheet.

### 3. Mixed-source cross-checks

The current engine can compare values or classifications from selected schedules, technical drawings, geometry workbooks and estimates. This is a more direct fit to the hackathon's cross-document-validation requirement than a generic OCR pipeline alone.

### 4. Review remains explicit

Machine-generated items remain officer-review candidates. The UI captures a decision and remarks, and the export distinguishes the app's output from the human decision.

## Where existing products are stronger

- **Document AI:** mature OCR/layout/custom extraction pathways and broader document-type handling.
- **ProjectWise:** enterprise-scale infrastructure collaboration, design integrations, controlled workspaces, model formats and lifecycle workflows.
- **Manual expert appraisal:** contextual engineering interpretation and accountability, especially for exceptions not captured by a rule.
- **DPR Guard prototype:** not yet benchmarked, not OCR-complete, not production secure, and not a comprehensive engineering audit.

## Best product strategy

Do not pitch DPR Guard as a replacement for these products. Pitch it as an **appraisal intelligence layer** that can sit above a document repository or OCR service:

1. Reuse an approved OCR/document-intelligence component for scanned and heterogeneous inputs.
2. Keep highway-specific rule logic in a versioned, reviewable layer.
3. Preserve provenance from extracted value to file/page/table/row.
4. Use chainage and structure identifiers to connect documents.
5. Let the competent officer approve every finding.
6. Measure precision, recall, review time and acceptance rate on an officer-labelled benchmark.

## Sources

1. Microsoft Learn, [Azure Document Intelligence overview](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/overview?view=doc-intel-4.0.0) — documents OCR, layout, tables, prebuilt/custom models and extraction capabilities.
2. Google Cloud, [Document AI overview](https://cloud.google.com/document-ai/docs/overview) — describes OCR, layout, extraction, classification, splitting and processor workflows.
3. Bentley, [ProjectWise product page](https://www.bentley.com/en/products/projectwise/) — describes infrastructure project delivery, collaboration, review workflows, design integration, AI-enhanced search and civil validation capabilities.
4. NHAI Innovation Hackathon 8.0, notice supplied with this project — specifies automated information extraction, technical and schedule validation, consistency, evidence-linked observations, severity and officer review.

The comparison is limited to these public product pages and the supplied notice. It is not a procurement scan, security assessment, or independent product test.
