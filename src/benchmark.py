import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from src.audit_engine import DPRValidator


CANDIDATE_COLUMNS = [
    "obs_id",
    "category",
    "severity",
    "title",
    "source_a",
    "source_b",
    "officer_label",
    "rationale",
    "reviewer_qualification",
]
GOLD_COLUMNS = [
    "gold_id",
    "matched_obs_id",
    "category",
    "severity",
    "source_reference",
    "rationale",
    "reviewer_qualification",
]


def build_benchmark_template(findings: pd.DataFrame) -> bytes:
    required = {"obs_id", "category", "severity", "title", "source_a", "source_b"}
    missing_columns = required - set(findings.columns)
    if missing_columns:
        raise ValueError(f"Findings are missing required columns: {', '.join(sorted(missing_columns))}")
    if findings.empty:
        raise ValueError("There are no findings to include in a benchmark template")
    if findings["obs_id"].isna().any() or findings["obs_id"].duplicated().any():
        raise ValueError("Finding IDs must be present and unique")

    candidate_reviews = findings[
        ["obs_id", "category", "severity", "title", "source_a", "source_b"]
    ].copy()
    candidate_reviews["officer_label"] = ""
    candidate_reviews["rationale"] = ""
    candidate_reviews["reviewer_qualification"] = ""
    gold_findings = pd.DataFrame(columns=GOLD_COLUMNS)
    instructions = pd.DataFrame(
        [
            ("Candidate_Reviews", "Label every generated observation as Confirmed or Not a finding. Do not leave any candidate unlabeled."),
            ("Gold_Findings", "Independently list every true issue found by qualified review, including issues the system did not detect."),
            ("Matched ID", "For each gold issue detected by the system, enter its exact obs_id. Leave matched_obs_id blank when the system missed that issue."),
            ("Evidence", "Enter a source page, table, drawing, workbook sheet/row, or other precise reference and explain the decision."),
            ("Reviewer", "Record reviewer qualification, not personal contact details. Labels require qualified human judgment."),
            ("Method", "Review the complete source bundle independently; do not treat this workbook or system findings as ground truth."),
            ("Accuracy", "The evaluator refuses incomplete or inconsistent labels. Results from a small or non-representative set are not production accuracy."),
        ],
        columns=["Sheet or field", "Instructions"],
    )

    buffer = io.BytesIO()
    with pd.ExcelWriter(
        buffer,
        engine="xlsxwriter",
        engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}},
    ) as writer:
        candidate_reviews[CANDIDATE_COLUMNS].to_excel(
            writer, index=False, sheet_name="Candidate_Reviews"
        )
        gold_findings.to_excel(writer, index=False, sheet_name="Gold_Findings")
        instructions.to_excel(writer, index=False, sheet_name="Instructions")
    return buffer.getvalue()


def _text(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def evaluate_benchmark(
    findings: pd.DataFrame,
    candidate_reviews: pd.DataFrame,
    gold_findings: pd.DataFrame,
) -> dict[str, Any]:
    required_finding_columns = {"obs_id"}
    if required_finding_columns - set(findings.columns):
        raise ValueError("Current findings must contain an obs_id column")
    if findings["obs_id"].isna().any():
        raise ValueError("Current finding IDs must be present and unique")
    candidate_ids = findings["obs_id"].astype(str).str.strip()
    if candidate_ids.empty or candidate_ids.eq("").any() or candidate_ids.duplicated().any():
        raise ValueError("Current finding IDs must be present and unique")
    expected_ids = set(candidate_ids)

    required_candidate_columns = {"obs_id", "officer_label", "rationale", "reviewer_qualification"}
    if required_candidate_columns - set(candidate_reviews.columns):
        raise ValueError("Candidate_Reviews is missing required columns")
    reviewed = candidate_reviews.copy()
    reviewed["obs_id"] = reviewed["obs_id"].map(_text)
    if (reviewed["obs_id"] == "").any() or reviewed["obs_id"].duplicated().any():
        raise ValueError("Candidate review IDs must be present and unique")
    reviewed_ids = set(reviewed["obs_id"])
    missing_ids = expected_ids - reviewed_ids
    unknown_ids = reviewed_ids - expected_ids
    if missing_ids or unknown_ids:
        details = []
        if missing_ids:
            details.append(f"unlabeled current findings: {', '.join(sorted(missing_ids))}")
        if unknown_ids:
            details.append(f"stale or unknown finding IDs: {', '.join(sorted(unknown_ids))}")
        raise ValueError("; ".join(details))

    normalized_labels = reviewed["officer_label"].map(_text).str.casefold()
    allowed_labels = {"confirmed", "not a finding"}
    invalid_labels = sorted(set(normalized_labels) - allowed_labels)
    if invalid_labels:
        raise ValueError("Every candidate must be labeled Confirmed or Not a finding")
    for column in ("rationale", "reviewer_qualification"):
        if reviewed[column].map(_text).eq("").any():
            raise ValueError(f"Every candidate review needs {column.replace('_', ' ')}")

    required_gold_columns = {
        "gold_id",
        "matched_obs_id",
        "category",
        "severity",
        "source_reference",
        "rationale",
        "reviewer_qualification",
    }
    if required_gold_columns - set(gold_findings.columns):
        raise ValueError("Gold_Findings is missing required columns")
    gold = gold_findings.copy()
    if gold.empty:
        raise ValueError("Gold_Findings must contain independently reviewed true findings")
    for column in (
        "gold_id",
        "category",
        "severity",
        "source_reference",
        "rationale",
        "reviewer_qualification",
    ):
        gold[column] = gold[column].map(_text)
        if gold[column].eq("").any():
            raise ValueError(f"Every gold finding needs {column.replace('_', ' ')}")
    if gold["gold_id"].duplicated().any():
        raise ValueError("Gold finding IDs must be unique")

    gold["matched_obs_id"] = gold["matched_obs_id"].map(_text)
    matched_ids = [obs_id for obs_id in gold["matched_obs_id"] if obs_id]
    if len(matched_ids) != len(set(matched_ids)):
        raise ValueError("A system observation cannot match more than one gold finding")
    unknown_matches = set(matched_ids) - expected_ids
    if unknown_matches:
        raise ValueError(f"Gold findings contain unknown matched IDs: {', '.join(sorted(unknown_matches))}")

    confirmed_ids = set(
        reviewed.loc[normalized_labels.eq("confirmed"), "obs_id"]
    )
    if set(matched_ids) != confirmed_ids:
        raise ValueError(
            "Confirmed candidate labels must match the Gold_Findings matched_obs_id values exactly"
        )

    true_positives = len(matched_ids)
    false_positives = int(normalized_labels.eq("not a finding").sum())
    false_negatives = len(gold) - true_positives
    precision = true_positives / (true_positives + false_positives)
    recall = true_positives / (true_positives + false_negatives)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "candidate_observations": len(reviewed),
        "independently_reviewed_gold_findings": len(gold),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "interpretation": "Human-labelled benchmark result; not a production guarantee.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create an officer-label template or evaluate a completed benchmark workbook."
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--template", type=Path, help="Write a candidate and gold-finding workbook template.")
    action.add_argument("--labels", type=Path, help="Evaluate a completed benchmark workbook.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--rules", type=Path, default=Path("rules/irc_rules.yaml"))
    args = parser.parse_args()

    try:
        findings, _ = DPRValidator(
            data_dir=str(args.data_dir),
            rules_path=str(args.rules),
        ).run_all()
        if args.template:
            args.template.parent.mkdir(parents=True, exist_ok=True)
            args.template.write_bytes(build_benchmark_template(findings))
            print(f"Wrote blank human-label template: {args.template}")
            print("Do not report accuracy until qualified reviewers complete both sheets.")
            return 0

        candidate_reviews = pd.read_excel(args.labels, sheet_name="Candidate_Reviews")
        gold_findings = pd.read_excel(args.labels, sheet_name="Gold_Findings")
        result = evaluate_benchmark(findings, candidate_reviews, gold_findings)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, ImportError) as error:
        print(f"Benchmark evaluation failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
