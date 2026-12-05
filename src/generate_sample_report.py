import os

from src.audit_engine import DPRValidator
from src.report_export import build_appraisal_report


def main() -> None:
    findings, stats = DPRValidator(data_dir="data").run_all()
    report_bytes = build_appraisal_report(
        findings,
        stats,
        "Bundled NH-753B sample",
    )
    output_path = os.path.join("outputs", "sample_audit_report.xlsx")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as report_file:
        report_file.write(report_bytes)
    print(f"Saved {len(findings)} review candidates to {output_path}")
    print(
        f"Found {stats.get('available_sources', 0)} of {stats.get('required_sources', 0)} "
        "configured source classes."
    )


if __name__ == "__main__":
    main()
