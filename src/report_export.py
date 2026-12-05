import io
import json
from datetime import datetime
from typing import Any, Mapping

import pandas as pd


EXPORT_COLUMNS = [
    "obs_id", "severity", "category", "chainage", "title", "description",
    "source_a", "extracted_a", "source_b", "extracted_b",
    "code_clause", "suggested_action", "evidence_status", "confidence",
    "pdf_file", "pdf_page", "evidence_refs", "workbook_sheet", "workbook_row",
    "review_status", "officer_remarks",
]


def build_appraisal_report(
    findings: pd.DataFrame,
    stats: Mapping[str, Any],
    dataset_label: str,
) -> bytes:
    if findings.empty:
        raise ValueError("There are no findings to export")

    export_df = findings[[column for column in EXPORT_COLUMNS if column in findings.columns]].copy()
    if "evidence_refs" in export_df.columns:
        export_df["evidence_refs"] = export_df["evidence_refs"].apply(
            lambda refs: json.dumps(refs, ensure_ascii=True)
        )

    missing_sources = stats.get("missing_sources", [])
    if isinstance(missing_sources, (list, tuple)):
        missing_sources = ", ".join(missing_sources) if missing_sources else "None"

    summary_rows = [
        ("Dataset", dataset_label),
        ("Exported at", datetime.now().astimezone().isoformat(timespec="seconds")),
        ("Candidate observations", len(findings)),
        ("Critical", int((findings["severity"] == "Critical").sum())),
        ("Major", int((findings["severity"] == "Major").sum())),
        ("Minor", int((findings["severity"] == "Minor").sum())),
        ("Advisory", int((findings["severity"] == "Advisory").sum())),
        ("Required source classes found", f"{stats.get('available_sources', 0)} / {stats.get('required_sources', 0)}"),
        ("Missing source classes", missing_sources),
        ("PDF pages scanned", stats.get("pdf_pages_scanned", 0)),
        ("Low-extractable-text pages", stats.get("pdf_low_text_pages", 0)),
        ("TCS segments scanned", stats.get("tcs_segments", 0)),
        ("TCS length (km)", round(stats.get("tcs_total_m", 0) / 1000, 3)),
        ("Horizontal curves scanned", stats.get("horizontal_curves", 0)),
        ("Vertical records scanned", stats.get("vertical_pvis", 0)),
        ("Cached formula-error cells", stats.get("boq_cached_errors", 0)),
        ("Accuracy assessment", "Not measured; findings are candidates for officer review."),
    ]

    readme_rows = [
        ("Purpose", "This report lists possible issues found by configured automated checks."),
        ("Decision authority", "A qualified officer must verify every finding; this report is not an approval."),
        ("Accuracy", "No officer-labelled precision/recall benchmark has been completed."),
        ("Severity", "Prototype triage labels only; they are not official NHAI severity definitions."),
        ("Critical", "Highest review priority in this prototype; confirm the source and rule before acting."),
        ("Major", "Important potential issue for officer verification."),
        ("Minor", "Lower-priority potential issue to verify."),
        ("Advisory", "Information or manual follow-up; not necessarily a non-compliance."),
        ("Evidence", "Use the source references, PDF page, workbook sheet/row and evidence_refs field where available."),
        ("Source coverage", "A source class being present does not prove that its contents are complete."),
        ("Formula errors", "Error-cell counts can share one root cause; do not treat each cell as an independent defect."),
    ]

    buffer = io.BytesIO()
    with pd.ExcelWriter(
        buffer,
        engine="xlsxwriter",
        engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}},
    ) as writer:
        export_df.to_excel(writer, index=False, sheet_name="Appraisal_Observations")
        pd.DataFrame(summary_rows, columns=["Item", "Value"]).to_excel(
            writer, index=False, sheet_name="Export_Summary"
        )
        pd.DataFrame(readme_rows, columns=["Topic", "Explanation"]).to_excel(
            writer, index=False, sheet_name="Read_Me"
        )

        workbook = writer.book
        header_format = workbook.add_format({
            "bold": True,
            "font_color": "#FFFFFF",
            "bg_color": "#17365D",
            "text_wrap": True,
            "valign": "top",
            "border": 0,
        })
        wrap_format = workbook.add_format({"text_wrap": True, "valign": "top"})
        critical_format = workbook.add_format({"bg_color": "#FCE4D6", "font_color": "#9C0006"})
        major_format = workbook.add_format({"bg_color": "#FCE4D6", "font_color": "#C65911"})
        minor_format = workbook.add_format({"bg_color": "#DDEBF7", "font_color": "#1F4E78"})
        advisory_format = workbook.add_format({"bg_color": "#E2F0D9", "font_color": "#385723"})

        observations_sheet = writer.sheets["Appraisal_Observations"]
        observations_sheet.freeze_panes(1, 0)
        observations_sheet.autofilter(0, 0, len(export_df), len(export_df.columns) - 1)
        observations_sheet.set_row(0, 32)
        widths = {
            "obs_id": 18,
            "severity": 13,
            "category": 24,
            "chainage": 17,
            "title": 52,
            "description": 68,
            "source_a": 48,
            "extracted_a": 32,
            "source_b": 48,
            "extracted_b": 32,
            "code_clause": 38,
            "suggested_action": 58,
            "evidence_status": 24,
            "confidence": 18,
            "pdf_file": 44,
            "pdf_page": 12,
            "evidence_refs": 54,
            "workbook_sheet": 26,
            "workbook_row": 14,
            "review_status": 24,
            "officer_remarks": 48,
        }
        for column_index, column_name in enumerate(export_df.columns):
            observations_sheet.write(0, column_index, column_name, header_format)
            observations_sheet.set_column(
                column_index,
                column_index,
                widths.get(column_name, 20),
                wrap_format,
            )
        if "severity" in export_df.columns:
            severity_column = export_df.columns.get_loc("severity")
            for label, style in (
                ("Critical", critical_format),
                ("Major", major_format),
                ("Minor", minor_format),
                ("Advisory", advisory_format),
            ):
                observations_sheet.conditional_format(
                    1,
                    severity_column,
                    len(export_df),
                    severity_column,
                    {"type": "text", "criteria": "containing", "value": label, "format": style},
                )

        for sheet_name, column_widths in (
            ("Export_Summary", (32, 96)),
            ("Read_Me", (24, 108)),
        ):
            worksheet = writer.sheets[sheet_name]
            worksheet.freeze_panes(1, 0)
            worksheet.set_row(0, 28)
            worksheet.set_column(0, 0, column_widths[0], wrap_format)
            worksheet.set_column(1, 1, column_widths[1], wrap_format)
            for column_index, column_name in enumerate(
                ("Item", "Value") if sheet_name == "Export_Summary" else ("Topic", "Explanation")
            ):
                worksheet.write(0, column_index, column_name, header_format)

        workbook.set_properties({
            "title": "NHAI DPR Guard Appraisal Report",
            "subject": "Automated review candidates for officer verification",
            "author": "NHAI DPR Guard",
        })

    return buffer.getvalue()
