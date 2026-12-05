import io
import os
import tempfile
import unittest
import zipfile
from openpyxl import load_workbook
import pandas as pd

from src.benchmark import build_benchmark_template, evaluate_benchmark
from src.audit_engine import DPRValidator
from src.review_store import append_review_event, apply_review_events, load_review_events
from src.report_export import build_appraisal_report
from src.submissions import materialize_submission
from src.utils import format_chainage, normalize_structure, parse_chainage, parse_span


class CoreUtilityTests(unittest.TestCase):
    def test_chainage_conversion(self):
        self.assertEqual(parse_chainage("126+133"), 126133.0)
        self.assertEqual(parse_chainage("126+133.50m"), 126133.5)
        self.assertEqual(format_chainage(126133.5), "126+133.50")

    def test_span_and_structure_parsing(self):
        self.assertEqual(parse_span("3X7m"), (3, 7.0))
        self.assertEqual(normalize_structure("LUVP"), "LVUP")
        self.assertEqual(normalize_structure("BOX CULVERT"), "BOX_CULVERT")


class CompletenessTests(unittest.TestCase):
    def test_file_lookup_accepts_uppercase_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "Road Drawing.PDF")
            with open(path, "wb") as source_file:
                source_file.write(b"")
            validator = DPRValidator(data_dir=directory)
            self.assertEqual(validator._find_file("drawing", ".pdf"), path)

    def test_missing_source_audit_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            validator = DPRValidator(data_dir=directory)
            validator.audit_source_completeness()
            self.assertEqual(validator.stats["available_sources"], 0)
            self.assertEqual(validator.stats["source_coverage_pct"], 0.0)
            self.assertEqual(len(validator.observations), 1)
            finding = validator.observations[0]
            self.assertEqual(finding["severity"], "Critical")
            self.assertEqual(finding["category"], "COMPLETENESS")

    def test_full_sample_audit_shape(self):
        validator = DPRValidator(data_dir="data")
        findings, stats = validator.run_all()
        self.assertGreater(len(findings), 0)
        self.assertGreater(stats["source_coverage_pct"], 90)
        self.assertGreater(stats["pdf_pages_scanned"], 0)
        self.assertGreaterEqual(stats["pdf_low_text_pages"], 0)
        self.assertEqual(findings["obs_id"].is_unique, True)
        boq = findings[findings["title"].str.startswith("Cached Formula Errors Need Review")].iloc[0]
        self.assertEqual(boq["severity"], "Major")
        self.assertEqual(boq["workbook_sheet"], "Normative")
        self.assertEqual(boq["workbook_row"], 12)
        self.assertGreater(stats["boq_cached_errors"], 0)
        self.assertIn("not necessarily", boq["description"])
        pavement = findings[
            findings["title"].str.startswith("Bituminous Concrete (BC) Thickness Conflict")
        ].iloc[0]
        self.assertIn("Page 27", pavement["source_a"])
        self.assertEqual(pavement["evidence_refs"][0]["pdf_page"], 27)
        self.assertEqual(len(pavement["evidence_refs"]), 2)
        for required in (
            "severity",
            "category",
            "chainage",
            "title",
            "description",
            "source_a",
            "source_b",
            "code_clause",
            "suggested_action",
            "evidence_status",
            "confidence",
        ):
            self.assertIn(required, findings.columns)

    def test_observation_ids_do_not_depend_on_audit_order(self):
        with tempfile.TemporaryDirectory() as directory:
            def identifiers(titles, value="same evidence"):
                validator = DPRValidator(data_dir=directory)
                for title in titles:
                    validator._add_obs(
                        category="TEST",
                        severity="Minor",
                        title=title,
                        description="Finding tied to source evidence",
                        source_a="Schedule.pdf, Page 2",
                        val_a=value,
                        source_b="Rule",
                    )
                return {row["title"]: row["obs_id"] for row in validator.observations}

            forward = identifiers(["Finding A", "Finding B"])
            reversed_order = identifiers(["Finding B", "Finding A"])
            changed_evidence = identifiers(["Finding A"], value="updated evidence")
            self.assertEqual(forward, reversed_order)
            self.assertNotEqual(forward["Finding A"], changed_evidence["Finding A"])

    def test_sample_audit_excludes_legacy_upload_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            sample_dir = os.path.join(directory, "raw")
            upload_dir = os.path.join(directory, "uploads")
            os.makedirs(sample_dir)
            os.makedirs(upload_dir)
            with open(os.path.join(sample_dir, "Schedule B.pdf"), "wb") as source_file:
                source_file.write(b"sample")
            with open(os.path.join(upload_dir, "Schedule B unrelated.pdf"), "wb") as source_file:
                source_file.write(b"upload")

            validator = DPRValidator(data_dir=directory)
            self.assertEqual(validator._find_file("Schedule B", ".pdf"), os.path.join(sample_dir, "Schedule B.pdf"))
            self.assertEqual(len(validator.all_files), 1)


class SubmissionTests(unittest.TestCase):
    def test_zip_sources_are_preserved_inside_content_addressed_submission(self):
        archive_bytes = io.BytesIO()
        with zipfile.ZipFile(archive_bytes, "w") as archive:
            archive.writestr("reports/Cost Estimate.xlsx", b"workbook")
            archive.writestr("notes/readme.txt", b"ignored")

        with tempfile.TemporaryDirectory() as directory:
            submission_dir, fingerprint = materialize_submission(
                [("DPR bundle.zip", archive_bytes.getvalue())],
                directory,
            )
            source_path = os.path.join(
                submission_dir, "archive-001", "reports", "Cost Estimate.xlsx"
            )
            with open(source_path, "rb") as source_file:
                self.assertEqual(source_file.read(), b"workbook")
            self.assertTrue(os.path.basename(submission_dir).endswith(fingerprint[:20]))

    def test_zip_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            unsafe_names = [
                "../outside.pdf",
                r"..\outside.pdf",
                r"C:\outside.pdf",
                "reports/file.pdf:stream",
            ]
            for index, name in enumerate(unsafe_names):
                archive_bytes = io.BytesIO()
                with zipfile.ZipFile(archive_bytes, "w") as archive:
                    archive.writestr(name, b"not extracted")
                with self.assertRaisesRegex(ValueError, "Unsafe path"):
                    materialize_submission(
                        [(f"unsafe-{index}.zip", archive_bytes.getvalue())],
                        directory,
                    )
            self.assertFalse(os.path.exists(os.path.join(directory, "outside.pdf")))

    def test_distinct_uploads_never_share_a_source_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            first_dir, _ = materialize_submission([("Plan.pdf", b"project one")], directory)
            second_dir, _ = materialize_submission([("Plan.pdf", b"project two")], directory)
            self.assertNotEqual(first_dir, second_dir)
            with open(os.path.join(first_dir, "file-001", "Plan.pdf"), "rb") as source_file:
                self.assertEqual(source_file.read(), b"project one")
            with open(os.path.join(second_dir, "file-001", "Plan.pdf"), "rb") as source_file:
                self.assertEqual(source_file.read(), b"project two")


class ReviewStoreTests(unittest.TestCase):
    def test_decisions_are_append_only_and_latest_is_restored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "officer_reviews.json")
            row = {
                "severity": "Major",
                "category": "COMPLETENESS",
                "chainage": "126+133",
                "source_a": "Schedule.pdf",
                "source_b": "Rule",
            }
            append_review_event(path, "OBS-001", "Accepted", "Verified", row)
            append_review_event(path, "OBS-001", "Modified", "Please revise", row)

            events = load_review_events(path)
            self.assertEqual(len(events), 2)
            observations = pd.DataFrame([{
                "obs_id": "OBS-001",
                "review_status": "Pending Officer Review",
                "officer_remarks": "",
            }])
            restored = apply_review_events(observations, events)
            self.assertEqual(restored.iloc[0]["review_status"], "Modified")
            self.assertEqual(restored.iloc[0]["officer_remarks"], "Please revise")
            unmatched = pd.DataFrame([{
                "obs_id": "OBS-STABLE-NEW",
                "review_status": "Pending Officer Review",
                "officer_remarks": "",
            }])
            unchanged = apply_review_events(unmatched, events)
            self.assertEqual(unchanged.iloc[0]["review_status"], "Pending Officer Review")


class ReportExportTests(unittest.TestCase):
    def test_report_contains_evidence_summary_and_plain_language_guide(self):
        findings = pd.DataFrame([{
            "obs_id": "OBS-ABC123",
            "severity": "Major",
            "category": "TEST",
            "chainage": "126+133",
            "title": '=HYPERLINK("https://example.invalid","Issue")',
            "description": "Review this candidate finding.",
            "source_a": "Schedule.pdf, Page 2",
            "extracted_a": "40 mm",
            "source_b": "Requirement",
            "extracted_b": "50 mm",
            "code_clause": "Test clause",
            "suggested_action": "Verify the source.",
            "evidence_status": "Extracted",
            "confidence": "Uncalibrated",
            "evidence_refs": [{"pdf_file": "Schedule.pdf", "pdf_page": 2}],
            "workbook_sheet": "",
            "workbook_row": None,
            "review_status": "Pending Officer Review",
            "officer_remarks": "",
        }])
        report_bytes = build_appraisal_report(
            findings,
            {"available_sources": 3, "required_sources": 12, "missing_sources": ["TCS Schedule"]},
            "Test submission",
        )
        workbook = load_workbook(io.BytesIO(report_bytes), data_only=False)
        self.assertEqual(
            workbook.sheetnames,
            ["Appraisal_Observations", "Export_Summary", "Read_Me"],
        )
        observations = workbook["Appraisal_Observations"]
        self.assertEqual(observations["E2"].value, '=HYPERLINK("https://example.invalid","Issue")')
        self.assertNotEqual(observations["E2"].data_type, "f")
        observation_headers = {cell.value: cell.column for cell in observations[1]}
        evidence_value = observations.cell(
            row=2, column=observation_headers["evidence_refs"]
        ).value
        self.assertIn('"pdf_page": 2', evidence_value)
        summary_text = [cell.value for row in workbook["Export_Summary"].iter_rows() for cell in row]
        self.assertTrue(any("Not measured" in str(value) for value in summary_text))
        guide_text = [cell.value for row in workbook["Read_Me"].iter_rows() for cell in row]
        self.assertTrue(any("not an approval" in str(value) for value in guide_text))
        workbook.close()


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.findings = pd.DataFrame([
            {"obs_id": "OBS-1", "category": "DESIGN", "severity": "Major", "title": '=HYPERLINK("https://example.invalid","Issue")', "source_a": "A.pdf p.1", "source_b": "Rule A"},
            {"obs_id": "OBS-2", "category": "SCHEDULE", "severity": "Minor", "title": "Issue two", "source_a": "B.pdf p.2", "source_b": "Rule B"},
        ])

    def test_template_has_candidate_labels_and_separate_gold_sheet(self):
        workbook = load_workbook(
            io.BytesIO(build_benchmark_template(self.findings)),
            data_only=False,
        )
        self.assertEqual(
            workbook.sheetnames,
            ["Candidate_Reviews", "Gold_Findings", "Instructions"],
        )
        candidate_sheet = workbook["Candidate_Reviews"]
        self.assertEqual(candidate_sheet["A2"].value, "OBS-1")
        self.assertNotEqual(candidate_sheet["D2"].data_type, "f")
        self.assertIsNone(candidate_sheet["G2"].value)
        self.assertEqual(workbook["Gold_Findings"].max_row, 1)
        workbook.close()

    def test_metrics_use_independent_gold_findings_and_all_candidate_labels(self):
        candidate_reviews = pd.DataFrame([
            {"obs_id": "OBS-1", "officer_label": "Confirmed", "rationale": "Verified against source.", "reviewer_qualification": "Highway engineer"},
            {"obs_id": "OBS-2", "officer_label": "Not a finding", "rationale": "Requirement was misread.", "reviewer_qualification": "Highway engineer"},
        ])
        gold_findings = pd.DataFrame([
            {"gold_id": "GOLD-1", "matched_obs_id": "OBS-1", "category": "DESIGN", "severity": "Major", "source_reference": "A.pdf p.1", "rationale": "Confirmed discrepancy.", "reviewer_qualification": "Highway engineer"},
            {"gold_id": "GOLD-2", "matched_obs_id": "", "category": "COST", "severity": "Major", "source_reference": "C.pdf p.4", "rationale": "Issue missed by the system.", "reviewer_qualification": "Highway engineer"},
        ])

        result = evaluate_benchmark(self.findings, candidate_reviews, gold_findings)

        self.assertEqual(result["true_positives"], 1)
        self.assertEqual(result["false_positives"], 1)
        self.assertEqual(result["false_negatives"], 1)
        self.assertEqual(result["precision"], 0.5)
        self.assertEqual(result["recall"], 0.5)
        self.assertEqual(result["f1"], 0.5)

    def test_evaluator_rejects_unlabelled_current_findings(self):
        candidate_reviews = pd.DataFrame([
            {"obs_id": "OBS-1", "officer_label": "Confirmed", "rationale": "Reviewed.", "reviewer_qualification": "Highway engineer"},
        ])
        gold_findings = pd.DataFrame([
            {"gold_id": "GOLD-1", "matched_obs_id": "OBS-1", "category": "DESIGN", "severity": "Major", "source_reference": "A.pdf p.1", "rationale": "Confirmed.", "reviewer_qualification": "Highway engineer"},
        ])
        with self.assertRaisesRegex(ValueError, "unlabeled current findings"):
            evaluate_benchmark(self.findings, candidate_reviews, gold_findings)


if __name__ == "__main__":
    unittest.main()
