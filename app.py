import os
import base64
import pymupdf as fitz
import zipfile
import pandas as pd
import plotly.express as px
import streamlit as st
from src.audit_engine import DPRValidator
from src.review_store import append_review_event, apply_review_events, load_review_events
from src.report_export import build_appraisal_report
from src.submissions import materialize_submission

CATEGORY_LABELS = {
    "BOQ_ARITHMETIC": "Cost estimate and quantities",
    "COMPLETENESS": "Document completeness",
    "DRAWING_DISCREPANCY": "Drawing consistency",
    "SCHEDULE_CONSISTENCY": "Schedule consistency",
    "TECHNICAL_IRC": "Design checks",
}


def display_svg(path, alt_text):
    with open(path, "rb") as svg_file:
        encoded_svg = base64.b64encode(svg_file.read()).decode("ascii")
    st.markdown(
        f'<img src="data:image/svg+xml;base64,{encoded_svg}" alt="{alt_text}" '
        'style="width:100%;height:auto;" />',
        unsafe_allow_html=True,
    )

st.set_page_config(page_title="NHAI DPR Guard — Evidence-First Appraisal Workbench", layout="wide")

st.title("NHAI DPR Guard — Evidence-First DPR Review Workbench")
st.caption("A guided assistant for finding possible issues in highway project documents.")

with st.container(border=True):
    st.markdown("### Start here")
    step_columns = st.columns(4)
    for column, step, description in zip(
        step_columns,
        ("1. Choose documents", "2. Check coverage", "3. Review items", "4. Export report"),
        (
            "Use the sample or upload a submission.",
            "See which expected document types were found.",
            "Open each possible issue and verify its evidence.",
            "Download the review matrix for follow-up.",
        ),
    ):
        with column:
            st.markdown(f"**{step}**")
            st.caption(description)
    st.info("The app flags possible issues; it does not approve a design. A qualified reviewer makes the final decision.")

# Clear cache button to force re-running the audit engine
if st.sidebar.button("Re-run analysis", help="Clear cached results and run the checks again."):
    st.cache_data.clear()
    if "review_df" in st.session_state:
        del st.session_state.review_df
    st.rerun()

st.sidebar.header("Step 1 · Choose project documents")
uploaded_files = st.sidebar.file_uploader(
    "Upload one ZIP bundle or select individual files",
    type=["pdf", "xlsx", "kmz", "zip"],
    accept_multiple_files=True,
    help="Supported files: PDF reports/drawings, Excel workbooks (.xlsx), and KMZ alignment files.",
)
uploaded_data_dir = None
if uploaded_files:
    try:
        uploaded_data_dir, upload_fingerprint = materialize_submission(
            [(uploaded.name, uploaded.getvalue()) for uploaded in uploaded_files],
            os.path.join("data", "uploads"),
        )
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, NotImplementedError) as error:
        st.sidebar.error(f"Submission upload rejected: {error}")
        st.stop()
    if st.session_state.get("last_upload_fingerprint") != upload_fingerprint:
        st.session_state["last_upload_fingerprint"] = upload_fingerprint
        st.cache_data.clear()
    if st.session_state.get("dataset_mode") != "Uploaded Submission":
        st.session_state["dataset_mode"] = "Uploaded Submission"

dataset_mode = st.sidebar.radio(
    "Choose the dataset to review",
    ["Bundled NH-753B Sample", "Uploaded Submission"],
    key="dataset_mode",
    help="Only the selected dataset is reviewed. Uploaded documents never mix with the bundled sample.",
)
if dataset_mode == "Uploaded Submission":
    if uploaded_data_dir is None:
        st.sidebar.warning("Upload at least one supported file above, or choose the bundled sample.")
        st.info("To review your own documents, upload supported files in the sidebar. Or select the bundled NH-753B sample.")
        st.stop()
    active_data_dir = uploaded_data_dir
else:
    active_data_dir = "data"

if dataset_mode == "Bundled NH-753B Sample":
    dataset_label = "Bundled NH-753B Sample"
    st.caption(
        "Dataset: bundled NH-753B (GJ/MH Border – Sagbara – Dediapada – Netrang) | "
        "Rule-based checks with source-linked findings for NHAI Officer Review"
    )
else:
    dataset_label = "Uploaded Submission"
    st.caption(
        "Dataset: uploaded submission | Rules remain configured for NH-753B; "
        "confirm project applicability before interpreting findings."
    )

@st.cache_data
def run_pipeline(data_dir):
    validator = DPRValidator(data_dir=data_dir, rules_path="rules/irc_rules.yaml")
    return validator.run_all()

df_raw, stats = run_pipeline(active_data_dir)

def load_saved_reviews():
    audit_path = os.path.join(active_data_dir, "officer_reviews.json")
    return load_review_events(audit_path)


saved_review_events = load_saved_reviews()
review_dataset_dir = os.path.abspath(active_data_dir)
if st.session_state.get("review_dataset_dir") != review_dataset_dir:
    st.session_state.review_df = apply_review_events(df_raw.copy(), saved_review_events)
    st.session_state.review_dataset_dir = review_dataset_dir
elif "review_df" not in st.session_state:
    st.session_state.review_df = apply_review_events(df_raw.copy(), saved_review_events)

df = st.session_state.review_df
current_observation_ids = set(df_raw["obs_id"]) if "obs_id" in df_raw.columns else set()
unmatched_review_events = [
    event for event in saved_review_events
    if event.get("obs_id") not in current_observation_ids
]
if unmatched_review_events:
    st.warning(
        f"{len(unmatched_review_events)} saved officer review event(s) do not match a finding "
        "in this audit. They were not reassigned; the original history remains in the local review log."
    )

def persist_officer_decision(obs_id, status, remarks, row):
    audit_path = os.path.join(active_data_dir, "officer_reviews.json")
    append_review_event(audit_path, obs_id, status, remarks, row)

# --- PLAIN-LANGUAGE SUMMARY ---
crit_count = int((df["severity"] == "Critical").sum()) if not df.empty and "severity" in df.columns else 0
maj_count = int((df["severity"] == "Major").sum()) if not df.empty and "severity" in df.columns else 0
st.subheader("Review overview")
metric_columns = st.columns(4)
metric_columns[0].metric(
    "Expected document types found",
    f"{stats.get('available_sources', 0)} / {stats.get('required_sources', 0)}",
)
metric_columns[1].metric("Possible issues to review", len(df))
metric_columns[2].metric("Highest-priority items", crit_count)
metric_columns[3].metric(
    "Road sections covered",
    f"{stats.get('tcs_total_m', 0) / 1000:.2f} km",
    help="Based on Technical Cross-Section schedule records found in this dataset.",
)

missing_sources = stats.get("missing_sources", [])
if missing_sources:
    st.warning(
        "Expected document types not found: "
        + ", ".join(missing_sources)
        + ". This checks file presence, not whether every document is complete."
    )
else:
    st.success(
        "All expected document types were found. This does not confirm that their contents are complete or correct."
    )

low_text_pages = int(stats.get("pdf_low_text_pages", 0))
if low_text_pages:
    st.info(
        f"{low_text_pages} PDF page(s) have very little extractable text. "
        "They may need a manual check; this prototype does not run OCR."
    )

detail_caption = (
    f"Additional checks: {stats.get('tcs_segments', 0)} road sections, "
    f"{stats.get('horizontal_curves', 0)} curves, "
    f"{stats.get('vertical_pvis', 0)} elevation records; "
    f"{stats.get('pdf_pages_scanned', 0)} PDF pages scanned. "
    f"{maj_count} items are marked Major."
)
st.caption(detail_caption)

with st.expander("How to understand the priority labels"):
    st.markdown(
        """
        These are **prototype triage labels**, not official NHAI severity definitions:
        - **Critical:** highest review priority in this prototype.
        - **Major:** important potential issue to verify.
        - **Minor:** lower-priority potential issue to verify.
        - **Advisory:** information or a prompt for manual follow-up.

        Every item is a candidate for expert review—not a confirmed defect or approval decision.
        """
    )

# --- SIDEBAR FILTERS ---
st.sidebar.header("Step 2 · Optional filters")
if not df.empty and "severity" in df.columns:
    sev_filter = st.sidebar.multiselect(
        "Severity", ["Critical", "Major", "Minor", "Advisory"],
        default=["Critical", "Major", "Minor", "Advisory"]
    )
    cat_filter = st.sidebar.multiselect(
        "Type of check",
        sorted(df["category"].unique().tolist()),
        default=sorted(df["category"].unique().tolist()),
        format_func=lambda category: CATEGORY_LABELS.get(category, category.replace("_", " ").title()),
    )
    search_text = st.sidebar.text_input("Search by issue, chainage or file")
    filtered = df[df["severity"].isin(sev_filter) & df["category"].isin(cat_filter)]
    if search_text.strip():
        needle = search_text.strip().lower()
        text_columns = ["obs_id", "title", "description", "chainage", "source_a", "source_b", "code_clause"]
        mask = pd.Series(False, index=filtered.index)
        for column in text_columns:
            if column in filtered.columns:
                mask |= filtered[column].fillna("").astype(str).str.lower().str.contains(needle, regex=False)
        filtered = filtered[mask]
else:
    filtered = df

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Overview",
    "Review findings",
    "Export report",
    "How to use",
    "Technical details",
])

# --- TAB 1: CORRIDOR CHAINAGE HEATMAP ---
with tab1:
    st.subheader("Possible issues by road location")
    st.caption("The map only shows findings with a chainage. It does not show every issue in the report.")
    st.caption(f"Showing {len(filtered)} of {len(df)} possible issues after filters.")
    if not filtered.empty and "chainage_m" in filtered.columns:
        spatial = filtered[filtered["chainage_m"].notna()].copy()
        if not spatial.empty:
            spatial["km"] = spatial["chainage_m"] / 1000.0
            spatial["issue_type"] = spatial["category"].map(
                lambda category: CATEGORY_LABELS.get(category, category.replace("_", " ").title())
            )
            fig = px.scatter(
                spatial, x="km", y="issue_type", color="severity",
                hover_data=["obs_id", "chainage", "title", "source_a"],
                color_discrete_map={"Critical": "#d62728", "Major": "#ff7f0e", "Minor": "#1f77b4", "Advisory": "#2ca02c"},
                labels={"km": "Road chainage (km)", "issue_type": "Type of check"},
                height=360
            )
            fig.update_traces(marker=dict(size=13, line=dict(width=1, color="black")))
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No current findings have a road chainage to place on the map.")

    if not filtered.empty:
        overview_columns = {
            "severity": "Priority",
            "title": "Possible issue",
            "chainage": "Road location",
            "source_a": "Source document",
            "source_b": "Compared with",
            "review_status": "Officer review status",
        }
        st.dataframe(
            filtered[list(overview_columns)].rename(columns=overview_columns),
            width="stretch", hide_index=True
        )
    else:
        st.info("No items match these filters. Clear a filter or search term to see more.")

# --- TAB 2: EVIDENCE REVIEW ---
with tab2:
    st.subheader("Review a possible issue")
    if filtered.empty:
        st.info("No items match the current filters. Return to Overview and adjust the filters.")
    else:
        selected_id = st.selectbox(
            "Choose an item",
            filtered["obs_id"].tolist(),
            format_func=lambda oid: (
                f"{filtered.loc[filtered['obs_id'] == oid, 'severity'].values[0]} priority — "
                f"{filtered.loc[filtered['obs_id'] == oid, 'title'].values[0]} "
                f"({filtered.loc[filtered['obs_id'] == oid, 'chainage'].values[0]})"
            ),
        )
        idx = df[df["obs_id"] == selected_id].index[0]
        row = df.loc[idx]

        left, right = st.columns([1.2, 1])
        with left:
            st.markdown(f"### {row['title']}")
            st.caption(f"Item ID: {row['obs_id']} · Road location: {row['chainage']}")
            if row["severity"] == "Critical":
                st.error("Highest review priority in this prototype. Verify the source before acting.")
            elif row["severity"] == "Major":
                st.warning("Important potential issue. Please verify it against the source documents.")
            else:
                st.info(f"{row['severity']} review item. Check the source and decide whether follow-up is needed.")
            st.write(row["description"])
            st.table(pd.DataFrame([
                {"What was checked": "DPR source", "Document / location": row["source_a"], "Value found": row["extracted_a"]},
                {"What was checked": "Comparison source", "Document / location": row["source_b"], "Value / requirement": row["extracted_b"]},
            ]))
            st.markdown(f"**Suggested next step:** {row['suggested_action']}")
            with st.expander("Technical reference and confidence"):
                st.markdown(f"**Rule or reference:** `{row['code_clause']}`")
                st.caption(
                    f"Evidence status: {row.get('evidence_status', 'Not recorded')} · "
                    f"Confidence: {row.get('confidence', 'Uncalibrated')}"
                )
                st.caption("Confidence is not calibrated; an engineer must verify this item.")
            with st.expander("Officer decision history"):
                history = [
                    event for event in load_saved_reviews()
                    if event.get("obs_id") == selected_id
                ]
                if history:
                    st.dataframe(
                        pd.DataFrame(history)[["status", "remarks", "reviewed_at"]],
                        width="stretch",
                        hide_index=True,
                    )
                else:
                    st.caption("No saved officer decisions for this observation.")

            with st.form(key=f"review_{selected_id}"):
                new_status = st.selectbox(
                    "Your review decision",
                    ["Pending Officer Review", "Accepted", "Modified", "Dismissed"],
                    index=["Pending Officer Review", "Accepted", "Modified", "Dismissed"].index(row["review_status"])
                )
                remarks = st.text_area(
                    "Notes for the review record",
                    value=row["officer_remarks"],
                    help="Record why you accepted, changed, or dismissed this suggested issue.",
                )
                if st.form_submit_button("Save Officer Decision"):
                    st.session_state.review_df.loc[idx, "review_status"] = new_status
                    st.session_state.review_df.loc[idx, "officer_remarks"] = remarks
                    persist_officer_decision(
                        selected_id,
                        new_status,
                        remarks,
                        st.session_state.review_df.loc[idx],
                    )
                    st.success(f"Saved decision for {selected_id}.")
                    st.rerun()

        with right:
            st.markdown("#### Source page evidence")
            st.caption("Red outlines mark extracted text locations when available.")
            evidence_refs = row.get("evidence_refs")
            if not isinstance(evidence_refs, (list, tuple)):
                evidence_refs = []
            if not evidence_refs and pd.notna(row.get("pdf_file")) and pd.notna(row.get("pdf_page")):
                evidence_refs = [{
                    "pdf_file": row.get("pdf_file"),
                    "pdf_page": row.get("pdf_page"),
                    "bbox": row.get("bbox"),
                    "label": row.get("pdf_file"),
                }]

            rendered_evidence = 0
            for evidence in evidence_refs:
                if not isinstance(evidence, dict):
                    continue
                pdf_file_val = evidence.get("pdf_file")
                pdf_page_val = evidence.get("pdf_page")
                if not pdf_file_val or not pdf_page_val:
                    continue
                pdf_path = str(pdf_file_val)
                if not os.path.exists(pdf_path):
                    pdf_path = os.path.join("data/raw", pdf_path)
                if not os.path.exists(pdf_path):
                    st.info(f"Source PDF '{pdf_file_val}' not found.")
                    continue
                doc = fitz.open(pdf_path)
                page_number = int(pdf_page_val)
                if page_number < 1 or page_number > doc.page_count:
                    doc.close()
                    st.warning(f"Invalid evidence page {page_number} for '{pdf_file_val}'.")
                    continue
                page = doc[page_number - 1]
                bbox_val = evidence.get("bbox")
                if bbox_val:
                    rect = fitz.Rect(bbox_val)
                    page.draw_rect(rect, color=(1, 0, 0), width=2)
                    clip = fitz.Rect(
                        max(0, rect.x0 - 80), max(0, rect.y0 - 60),
                        min(page.rect.width, rect.x1 + 80), min(page.rect.height, rect.y1 + 60)
                    )
                    pix = page.get_pixmap(clip=clip, dpi=200)
                else:
                    pix = page.get_pixmap(dpi=120)
                caption = evidence.get("label") or f"{pdf_file_val} — Page {page_number}"
                st.image(pix.tobytes("png"), caption=caption, width="stretch")
                doc.close()
                rendered_evidence += 1
            if rendered_evidence == 0:
                workbook_sheet = row.get("workbook_sheet")
                if pd.notna(workbook_sheet) and str(workbook_sheet).strip():
                    row_reference = row.get("workbook_row")
                    row_text = f", row {int(row_reference)}" if pd.notna(row_reference) else ""
                    st.info(
                        f"Workbook source: {workbook_sheet}{row_text}. "
                        "Use the document/value references on the left."
                    )
                else:
                    st.info("No page image is available for this item. Use the source references on the left.")

# --- TAB 3: EXPORT COMPLIANCE MATRIX ---
with tab3:
    st.subheader("Export a review report")
    st.write(
        "The Excel report contains the possible issues, supporting source references, "
        "officer decisions, a summary, and a plain-language guide."
    )
    if not df.empty:
        report_bytes = build_appraisal_report(df, stats, dataset_label)
        report_filename = (
            "NH753B_Sample_Appraisal_Report.xlsx"
            if dataset_mode == "Bundled NH-753B Sample"
            else "Uploaded_DPR_Appraisal_Report.xlsx"
        )
        st.download_button(
            label="Download Excel review report",
            data=report_bytes,
            file_name=report_filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        st.warning("There are no items to export for this dataset.")

with tab4:
    st.subheader("How to use the review workbench")
    st.caption("No engineering software skills are needed to navigate the review steps.")
    walkthrough_steps = [
        ("1 · CHOOSE", "Pick a dataset", "Start with the bundled sample, or upload one ZIP bundle or supported files."),
        ("2 · CHECK", "Read the overview", "See which expected document types were found and how many items need review."),
        ("3 · REVIEW", "Open an item", "Read the plain-language description, compare the cited sources, then record your decision."),
        ("4 · EXPORT", "Save the report", "Download the Excel report for your follow-up or hackathon demonstration."),
    ]
    cards = st.columns(4)
    for column, (step, title, description) in zip(cards, walkthrough_steps):
        with column:
            st.markdown(f"### {step}")
            st.markdown(f"**{title}**")
            st.write(description)
    st.info("A finding is a suggested check, not a confirmed defect. The officer or engineer has the final say.")
    st.markdown("#### Severity guide")
    st.markdown(
        """
        - **Critical:** highest review priority in this prototype.
        - **Major:** important potential issue to verify.
        - **Minor:** lower-priority potential issue to verify.
        - **Advisory:** information or a prompt for manual follow-up.

        These are prototype triage labels, not official NHAI severity definitions.
        """
    )
    st.markdown("#### Workflow diagram")
    workflow_path = os.path.join("docs", "assets", "product-workflow.svg")
    if os.path.exists(workflow_path):
        display_svg(workflow_path, "Five-stage product workflow diagram")
    else:
        st.info("See docs/assets/product-workflow.svg in the repository.")
    st.info("Machine-generated observations are review candidates, not engineering approvals.")

with tab5:
    st.subheader("Technical details and limitations")
    st.markdown(
        """
        **Pipeline**
        1. Select either the bundled NH-753B sample or one isolated uploaded submission; inventory only that dataset.
        2. Extract chainages, spans, structures, curve geometry, pavement thickness and BOQ sheet metadata.
        3. Compare extracted values with configured IRC/MoRTH/NHAI rules and across source documents.
        4. Produce a structured observation with source, extracted value, requirement, severity and suggested action.
        5. Preserve findings for officer review; no machine result is treated as a final approval decision.

        **Explainability**
        - PDF findings include the source file and page; cross-document PDF comparisons expose both source pages where available.
        - Excel findings include the workbook sheet and source row where implemented.
        - Finding IDs are derived from finding content and evidence so audit ordering cannot shift a saved review to another finding.
        - All findings preserve evidence status. Confidence is explicitly marked uncalibrated until tested against officer-labelled cases.

        **Current limitations**
        - Configured rules are NH-753B-specific; verify project applicability before auditing another corridor.
        - Uploads are staged with path, size, entry-count, and duplicate-name checks, but this prototype is not a production document service.
        - PDF text is extracted, but OCR and computer-vision drawing recognition are not implemented.
        - The prototype uses a curated rule configuration and does not automatically ingest the full evolving IRC/MoRTH library.
        - A small set of detected conditions is implemented; it is not a complete DPR appraisal system.
        - No officer-labelled benchmark has measured precision or recall; confidence remains uncalibrated.
        - Officer review is required before any finding is accepted or used as a contractual decision.
        """
    )
    st.subheader("System Architecture")
    architecture_path = os.path.join("docs", "assets", "system-architecture.svg")
    if os.path.exists(architecture_path):
        display_svg(architecture_path, "System architecture diagram")
    st.subheader("How this complements existing products")
    st.markdown(
        """
        - [Azure Document Intelligence](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/overview?view=doc-intel-4.0.0)
          and [Google Document AI](https://cloud.google.com/document-ai/docs/overview) provide document OCR, layout and extraction building blocks.
        - [Bentley ProjectWise](https://www.bentley.com/en/products/projectwise/) provides infrastructure project delivery and engineering collaboration capabilities.
        - DPR Guard's prototype focus is the highway-appraisal layer: selected rule checks, cross-document observations, chainage context and officer review.

        This is a qualitative scope comparison, not a feature-by-feature product test. The prototype is not a replacement for these systems or for domain experts.
        See `COMPETITIVE_ANALYSIS.md` for sources, caveats, and the full comparison matrix.
        """
    )