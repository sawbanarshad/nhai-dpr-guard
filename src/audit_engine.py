import hashlib
import json
import os
import re
import yaml
import pymupdf as fitz
import pandas as pd
import openpyxl
import zipfile
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Sequence
from src.utils import parse_chainage, format_chainage, normalize_structure, parse_span, parse_float

PROFILE_CALLOUT_RE = re.compile(
    r"TYPE\s*:\s*([A-Za-z0-9\s\.\-/]+?)\s+"
    r"CHAINAGE\s*:\s*([\d+\-\.]+)\s+"
    r"SPAN\s*:\s*([A-Za-z0-9\.\sxXØ\-]*)",
    re.IGNORECASE,
)

class DPRValidator:
    def __init__(
        self,
        data_dir: str = "data",
        rules_path: str = "rules/irc_rules.yaml",
        exclude_dirs: Sequence[str] = ("uploads",),
    ):
        self.data_dir = data_dir
        self.all_files = []
        excluded_paths = {
            os.path.abspath(os.path.join(data_dir, directory))
            for directory in exclude_dirs
        }
        for root, directories, files in os.walk(data_dir):
            directories[:] = sorted(
                directory for directory in directories
                if os.path.abspath(os.path.join(root, directory)) not in excluded_paths
            )
            for f in files:
                self.all_files.append(os.path.join(root, f))
        self.all_files.sort()

        if not os.path.exists(rules_path):
            os.makedirs(os.path.dirname(rules_path), exist_ok=True)
            with open(rules_path, "w", encoding="utf-8") as f:
                f.write("project:\n  name: 'NH-753B'\npavement_flexible:\n  min_bc_mm: 50\ngeometry:\n  ruling_min_radius_m:\n    100: 360.0\n    80: 230.0\n  ruling_gradient_pct: 3.3\nstructures:\n  culvert_max_total_span_m: 6.0\n  chainage_match_tolerance_m: 15.0\n")

        with open(rules_path, "r", encoding="utf-8") as f:
            self.rules = yaml.safe_load(f)

        self.observations: List[Dict[str, Any]] = []
        self.stats: Dict[str, Any] = {}

    def _find_file(self, keyword: str, ext: str) -> str:
        for path in self.all_files:
            if (
                keyword.lower() in os.path.basename(path).lower()
                and path.lower().endswith(ext.lower())
                and ".venv" not in path
            ):
                return path
        return ""

    def _add_obs(
        self,
        category: str,
        severity: str,
        title: str,
        description: str,
        source_a: str,
        val_a: str,
        source_b: str = "IRC / MoRTH Rule",
        val_b: str = "",
        chainage_m: float = None,
        code_clause: str = "",
        action: str = "",
        pdf_file: str = None,
        pdf_page: int = None,
        bbox=None,
        evidence_status: str = "Extracted",
        confidence: str = "Uncalibrated",
        workbook_sheet: str = "",
        workbook_row: int = None,
        evidence_refs: List[Dict[str, Any]] = None,
    ):
        if evidence_refs is None:
            evidence_refs = []
            if pdf_file and pdf_page:
                evidence_refs.append({
                    "pdf_file": pdf_file,
                    "pdf_page": pdf_page,
                    "bbox": bbox,
                    "label": os.path.basename(pdf_file),
                })
        identity = {
            "category": category,
            "severity": severity,
            "title": title,
            "description": description,
            "source_a": source_a,
            "extracted_a": val_a,
            "source_b": source_b,
            "extracted_b": val_b,
            "chainage_m": chainage_m,
            "pdf_file": pdf_file,
            "pdf_page": pdf_page,
            "bbox": bbox,
            "evidence_refs": evidence_refs,
            "code_clause": code_clause,
            "suggested_action": action,
            "workbook_sheet": workbook_sheet,
            "workbook_row": workbook_row,
        }
        identity_bytes = json.dumps(
            identity, ensure_ascii=True, sort_keys=True, default=str, separators=(",", ":")
        ).encode("utf-8")
        obs_id = f"OBS-{hashlib.sha256(identity_bytes).hexdigest()[:12].upper()}"
        self.observations.append({
            "obs_id": obs_id,
            "category": category,
            "severity": severity,
            "chainage_m": chainage_m,
            "chainage": format_chainage(chainage_m),
            "title": title,
            "description": description,
            "source_a": source_a,
            "extracted_a": val_a,
            "source_b": source_b,
            "extracted_b": val_b,
            "code_clause": code_clause,
            "suggested_action": action,
            "pdf_file": pdf_file,
            "pdf_page": pdf_page,
            "bbox": bbox,
            "evidence_refs": evidence_refs,
            "evidence_status": evidence_status,
            "confidence": confidence,
            "workbook_sheet": workbook_sheet,
            "workbook_row": workbook_row,
            "review_status": "Pending Officer Review",
            "officer_remarks": "",
        })

    def audit_tcs_schedule(self):
        path = self._find_file("TCS Schedule", ".pdf")
        if not path:
            return
        doc = fitz.open(path)
        rows = []
        for pno, page in enumerate(doc, start=1):
            text = page.get_text("text")
            block_re = re.compile(
                r"(?m)^\d+\s*\n(\d{3}\+\d{3})\s*\n(\d{3}\+\d{3})\s*\n(\d+)\s*\n(TCS-[A-Za-z0-9]+)"
            )
            for m in block_re.finditer(text):
                f_m = parse_chainage(m.group(1))
                t_m = parse_chainage(m.group(2))
                decl_len = int(m.group(3))
                rows.append((pno, m.group(1), m.group(2), f_m, t_m, decl_len, m.group(4)))

        self.stats["tcs_segments"] = len(rows)
        self.stats["tcs_total_m"] = sum(r[5] for r in rows)

        for idx, (pno, f_s, t_s, f_m, t_m, decl_len, tcs_id) in enumerate(rows):
            if abs((t_m - f_m) - decl_len) > 0.5:
                self._add_obs(
                    "COMPLETENESS", "Major",
                    f"TCS Segment Length Arithmetic Error ({f_s}–{t_s})",
                    f"Declared length {decl_len} m does not match ({t_s} - {f_s}) = {t_m - f_m:.0f} m.",
                    f"TCS Schedule PDF (Page {pno})", f"{decl_len} m",
                    "Calculated Chainage Span", f"{t_m - f_m:.0f} m",
                    chainage_m=f_m,
                    code_clause="IRC:SP:19 Arithmetic Consistency",
                    action="Correct segment length in TCS Schedule and re-verify BOQ quantities."
                )
            if idx < len(rows) - 1:
                next_pno, nf_s, _, nf_m, _, _, _ = rows[idx + 1]
                diff = nf_m - t_m
                if abs(diff) > 0.5:
                    kind = "Gap" if diff > 0 else "Overlap"
                    self._add_obs(
                        "COMPLETENESS", "Critical",
                        f"TCS Chainage {kind} at {t_s}",
                        f"Segment ends at {t_s} but next segment starts at {nf_s} ({abs(diff):.0f} m {kind.lower()}).",
                        f"TCS Schedule PDF (Page {pno})", t_s,
                        f"TCS Schedule PDF (Page {next_pno})", nf_s,
                        chainage_m=t_m,
                        code_clause="Schedule B / TCS Continuity Check",
                        action=f"Resolve {kind.lower()} to ensure continuous coverage across the 56.230 km alignment."
                    )
        doc.close()

    def audit_pavement_tcs_vs_schedule_b(self):
        path = self._find_file("NH 753B TCS", ".pdf")
        if not path:
            return
        min_bc = self.rules.get("pavement_flexible", {}).get("min_bc_mm", 50)
        schedule_b_path = self._find_file("Schedule B", ".pdf")
        schedule_b_evidence = None
        if schedule_b_path:
            schedule_b_doc = fitz.open(schedule_b_path)
            for schedule_page_number, schedule_page in enumerate(schedule_b_doc, start=1):
                matches = schedule_page.search_for(f"{min_bc} mm BC")
                if matches:
                    schedule_b_evidence = {
                        "pdf_file": schedule_b_path,
                        "pdf_page": schedule_page_number,
                        "bbox": tuple(matches[0]),
                        "label": f"Schedule B — Page {schedule_page_number}",
                    }
                    break
            schedule_b_doc.close()

        doc = fitz.open(path)
        bc_40_pages = []
        first_bbox = None

        for pno, page in enumerate(doc, start=1):
            hits = page.search_for("40 mm BC")
            if hits:
                bc_40_pages.append(pno)
                if first_bbox is None:
                    first_bbox = (pno, tuple(hits[0]))

        if bc_40_pages:
            pno, bbox = first_bbox
            schedule_b_reference = "Schedule B (NH-753B).pdf (Pavement Design)"
            if schedule_b_evidence:
                schedule_b_reference = (
                    f"{os.path.basename(schedule_b_path)} "
                    f"(Page {schedule_b_evidence['pdf_page']}, Pavement Design)"
                )
            evidence_refs = [dict(schedule_b_evidence)] if schedule_b_evidence else []
            evidence_refs.append({
                "pdf_file": path,
                "pdf_page": pno,
                "bbox": bbox,
                "label": f"{os.path.basename(path)} — Page {pno}",
            })
            self._add_obs(
                "SCHEDULE_CONSISTENCY", "Critical",
                "Bituminous Concrete (BC) Thickness Conflict: Schedule B (50 mm) vs. TCS Drawings (40 mm)",
                f"Schedule B mandates a minimum {min_bc} mm BC layer for flexible pavement, "
                f"but TCS drawings specify '40 mm BC' across {len(bc_40_pages)} pages (Pages {', '.join(map(str, bc_40_pages[:6]))}...).",
                schedule_b_reference, f"Overlay of min {min_bc} mm BC",
                f"{os.path.basename(path)} (Pages {bc_40_pages[:6]})", "40 mm BC",
                chainage_m=None,
                code_clause="Schedule B Pavement Requirements",
                action="Reconcile BC thickness across Schedule B, Pavement Design Report, and TCS drawings before approval.",
                pdf_file=path, pdf_page=pno, bbox=bbox, evidence_refs=evidence_refs
            )
        doc.close()

    def audit_plan_and_profile(self):
        path = self._find_file("Plan & Profile", ".pdf")
        if not path:
            return
        doc = fitz.open(path)
        main_structs, sr_structs = [], []
        in_service_road = False

        for pno, page in enumerate(doc, start=1):
            txt = page.get_text("text")
            if "SERVICE ROAD PLAN AND PROFILE" in txt.upper():
                in_service_road = True

            if "LUVP" in txt:
                hits = page.search_for("LUVP")
                self._add_obs(
                    "DRAWING_DISCREPANCY", "Minor",
                    f"Structure Nomenclature Typo ('LUVP' instead of 'LVUP') on Page {pno}",
                    "Drawing table prints 'LUVP' while standard IRC nomenclature and profile label use 'LVUP'.",
                    f"{os.path.basename(path)} (Page {pno})", "LUVP", "IRC Standard Nomenclature", "LVUP",
                    code_clause="IRC:SP:19 Drawing Quality Assurance",
                    action="Correct label to 'LVUP' in CAD source drawing.",
                    pdf_file=path, pdf_page=pno, bbox=tuple(hits[0]) if hits else None
                )
            if "SHYPHONE" in txt.upper():
                hits = page.search_for("SHYPHONE")
                self._add_obs(
                    "DRAWING_DISCREPANCY", "Advisory",
                    f"Spelling Inconsistency ('CANAL SHYPHONE') on Page {pno}",
                    "Profile callout spells 'CANAL SHYPHONE' instead of 'CANAL SYPHON' used in Schedule B.",
                    f"{os.path.basename(path)} (Page {pno})", "CANAL SHYPHONE", "Schedule B", "CANAL SYPHON",
                    code_clause="IRC:SP:19 Terminology Consistency",
                    action="Standardize spelling to 'CANAL SYPHON'.",
                    pdf_file=path, pdf_page=pno, bbox=tuple(hits[0]) if hits else None
                )

            for x0, y0, x1, y1, block_text, *_ in page.get_text("blocks"):
                clean = " ".join(block_text.split())
                m = PROFILE_CALLOUT_RE.search(clean)
                if not m:
                    continue
                stype_raw = m.group(1).strip()
                ch_raw = m.group(2).strip()
                span_raw = m.group(3).strip()
                ch_m = parse_chainage(ch_raw)
                if ch_m is None:
                    continue
                cnt, length = parse_span(span_raw)
                rec = {
                    "page": pno, "ch_raw": ch_raw, "ch_m": ch_m,
                    "type_raw": stype_raw, "type_norm": normalize_structure(stype_raw),
                    "span_raw": span_raw, "cnt": cnt, "length": length,
                    "bbox": (x0, y0, x1, y1), "is_sr": in_service_road
                }
                (sr_structs if in_service_road else main_structs).append(rec)

                if not span_raw or set(span_raw) <= {"-", " ", "."}:
                    self._add_obs(
                        "COMPLETENESS", "Major",
                        f"Missing Span Dimension for {stype_raw} at Ch. {ch_raw}",
                        f"Profile callout box lists SPAN as '{span_raw or 'BLANK'}' on Page {pno}.",
                        f"{os.path.basename(path)} (Page {pno})", f"SPAN: {span_raw or 'BLANK'}",
                        "Road Furniture Drawing / Schedule B", "Span must be specified",
                        chainage_m=ch_m,
                        code_clause="IRC:SP:84 Drawing Completeness",
                        action="Populate exact span arrangement on Plan & Profile drawing.",
                        pdf_file=path, pdf_page=pno, bbox=(x0, y0, x1, y1)
                    )

                max_culvert_span = self.rules.get("structures", {}).get("culvert_max_total_span_m", 6.0)
                if rec["type_norm"] == "BOX_CULVERT" and cnt and length and (cnt * length) > max_culvert_span:
                    self._add_obs(
                        "TECHNICAL_IRC", "Critical",
                        f"IRC:5 Misclassification: Box Culvert with {cnt * length:.1f} m Total Span at Ch. {ch_raw}",
                        f"Labeled '{stype_raw}' with span {span_raw} (total {cnt * length:.1f} m > {max_culvert_span} m culvert limit).",
                        f"{os.path.basename(path)} (Page {pno})", f"{stype_raw} ({span_raw})",
                        "IRC:5 / IRC:SP:84", "Structures with total length > 6.0 m must be classified as Minor Bridge (MNB)",
                        chainage_m=ch_m,
                        code_clause="IRC:5 Structure Classification",
                        action="Reclassify structure as Minor Bridge (MNB).",
                        pdf_file=path, pdf_page=pno, bbox=(x0, y0, x1, y1)
                    )

        self.stats["main_pp_structures"] = len(main_structs)
        self.stats["sr_pp_structures"] = len(sr_structs)

        tol = self.rules.get("structures", {}).get("chainage_match_tolerance_m", 15.0)
        for sr in sr_structs:
            matches = [(abs(sr["ch_m"] - m["ch_m"]), m) for m in main_structs if abs(sr["ch_m"] - m["ch_m"]) <= tol]
            if not matches:
                continue
            dist, main = min(matches, key=lambda x: x[0])

            if sr["type_norm"] != main["type_norm"]:
                self._add_obs(
                    "SCHEDULE_CONSISTENCY", "Critical",
                    f"Structure Type Contradiction at Ch. {main['ch_raw']} (Main P&P vs. Service Road P&P)",
                    f"Main P&P classifies structure as '{main['type_raw']}' ({main['span_raw']}), "
                    f"whereas Service Road P&P labels the same location as '{sr['type_raw']}' ({sr['span_raw']}).",
                    f"{os.path.basename(path)} Main P&P (Page {main['page']})", f"{main['type_raw']} | {main['span_raw']}",
                    f"{os.path.basename(path)} Service Road P&P (Page {sr['page']})", f"{sr['type_raw']} | {sr['span_raw']}",
                    chainage_m=main["ch_m"],
                    code_clause="IRC:SP:19 Cross-Document Consistency",
                    action="Harmonize structure classification across Main P&P and Service Road P&P.",
                    pdf_file=path, pdf_page=sr["page"], bbox=sr["bbox"]
                )

            if dist > 0.5 and sr["type_norm"] == main["type_norm"]:
                self._add_obs(
                    "DRAWING_DISCREPANCY", "Major",
                    f"Chainage Drift ({dist:.0f} m) for {main['type_raw']} near Ch. {main['ch_raw']}",
                    f"Main P&P places structure at Ch. {main['ch_raw']}, while Service Road P&P shifts it to Ch. {sr['ch_raw']}.",
                    f"{os.path.basename(path)} Main P&P (Page {main['page']})", f"Ch. {main['ch_raw']}",
                    f"{os.path.basename(path)} Service Road P&P (Page {sr['page']})", f"Ch. {sr['ch_raw']}",
                    chainage_m=main["ch_m"],
                    code_clause="IRC:SP:19 Chainage Harmonization",
                    action="Verify exact centerline chainage.",
                    pdf_file=path, pdf_page=sr["page"], bbox=sr["bbox"]
                )
        doc.close()

    def audit_curve_reports(self):
        path = self._find_file("Curve Reports", ".xlsx")
        if not path:
            return
        df_hcr = pd.read_excel(path, sheet_name="HCR Data ")
        curves = df_hcr[df_hcr["Type"].astype(str).str.contains("Curve", case=False, na=False)].copy()
        self.stats["horizontal_curves"] = len(curves)

        r_limits = self.rules.get("geometry", {}).get("ruling_min_radius_m", {100: 360.0, 80: 230.0})
        for excel_row, row in curves.iterrows():
            r_val = parse_float(row.get("Radius"))
            v_val = parse_float(row.get("Design Speed"))
            pi_raw = str(row.get("PI Station") or row.get("Start Station"))
            ch_m = parse_chainage(pi_raw)
            if r_val is None or v_val is None:
                continue
            r_req = r_limits.get(int(v_val), (v_val ** 2) / (127 * 0.22))
            if r_val < r_req:
                self._add_obs(
                    "TECHNICAL_IRC", "Critical",
                    f"Horizontal Curve Radius Below IRC Minimum at Ch. {pi_raw}",
                    f"Provided R = {r_val:.1f} m for Design Speed {v_val:.0f} km/h is below IRC minimum {r_req:.1f} m.",
                    "Curve Reports NH-753B.xlsx", f"R = {r_val:.1f} m @ {v_val:.0f} km/h",
                    "IRC:SP:84-2019", f"Min R >= {r_req:.1f} m",
                    chainage_m=ch_m,
                    code_clause="IRC:SP:84-2019 Cl. 2.9",
                    action="Increase curve radius or document speed-relaxation.",
                    workbook_sheet="HCR Data ",
                    workbook_row=int(excel_row) + 2,
                    confidence="Uncalibrated"
                )
            elif int(v_val) == 80 and r_val <= 230.5:
                self._add_obs(
                    "TECHNICAL_IRC", "Advisory",
                    f"Curve Operating at Absolute Minimum Radius (R = {r_val:.0f} m) at Ch. {pi_raw}",
                    f"Curve sits at the exact 230 m floor for 80 km/h; verify inclusion in Schedule B restricted-speed table.",
                    "Curve Reports NH-753B.xlsx", f"R = {r_val:.1f} m @ 80 km/h",
                    "Schedule B Restricted Speed Stretches", "Must be justified per IRC:67",
                    chainage_m=ch_m,
                    code_clause="IRC:SP:84-2019 Cl. 2.9",
                    action="Confirm sharp-curve warning signage.",
                    workbook_sheet="HCR Data ",
                    workbook_row=int(excel_row) + 2,
                    confidence="Uncalibrated"
                )

        df_vcr = pd.read_excel(path, sheet_name="VCR DATA")
        self.stats["vertical_pvis"] = len(df_vcr)
        ruling_g = self.rules.get("geometry", {}).get("ruling_gradient_pct", 3.3)
        for excel_row, row in df_vcr.iterrows():
            g_in = pd.to_numeric(row.get("Grade In"), errors="coerce")
            g_out = pd.to_numeric(row.get("Grade Out"), errors="coerce")
            pvi_raw = str(row.get("PVI Station", ""))
            ch_m = parse_chainage(pvi_raw)
            max_g = max(abs(g_in * 100) if pd.notna(g_in) else 0, abs(g_out * 100) if pd.notna(g_out) else 0)
            if max_g > ruling_g + 0.0005:
                self._add_obs(
                    "TECHNICAL_IRC", "Minor",
                    f"Vertical Grade Exceeds Ruling Gradient (3.30%) at PVI {pvi_raw}",
                    f"Maximum longitudinal gradient reaches {max_g:.3f}% (> {ruling_g:.2f}% ruling limit).",
                    "Curve Reports NH-753B.xlsx", f"Grade = {max_g:.3f}%",
                    "IRC:SP:84-2019 Cl. 2.9.5", f"Ruling Gradient <= {ruling_g:.2f}%",
                    chainage_m=ch_m,
                    code_clause="IRC:SP:84-2019 Cl. 2.9.5",
                    action="Verify terrain justification.",
                    workbook_sheet="VCR DATA",
                    workbook_row=int(excel_row) + 2,
                    confidence="Uncalibrated"
                )

    def audit_cost_estimate(self):
        path = self._find_file("Cost Estimate", ".xlsx")
        if not path:
            return
        wb = openpyxl.load_workbook(path, data_only=False, read_only=True)
        sheets = wb.sheetnames
        self.stats["boq_sheets"] = len(sheets)

        if "Grade Separator" in sheets and "Grade Seperator" in sheets:
            self._add_obs(
                "BOQ_ARITHMETIC", "Major",
                "Duplicate/Misspelled BOQ Worksheet Pair ('Grade Separator' & 'Grade Seperator')",
                "Workbook contains two separate Grade Separator tabs, creating risk of double-counting.",
                os.path.basename(path), "Sheets: 'Grade Separator' & 'Grade Seperator'",
                "BOQ Audit Integrity Rule", "Single canonical sheet",
                code_clause="NHAI Cost Estimate Guidelines",
                action="Audit RECAP formulas and remove obsolete tab."
            )
        if "Minor Bridge" in sheets and "Minor Bridge (2)" in sheets:
            self._add_obs(
                "BOQ_ARITHMETIC", "Major",
                "Duplicate Structure Sheet Detected ('Minor Bridge' & 'Minor Bridge (2)')",
                "Two parallel Minor Bridge cost sheets exist in the R4 estimate workbook.",
                os.path.basename(path), "Sheets: 'Minor Bridge' & 'Minor Bridge (2)'",
                "BOQ Audit Integrity Rule", "Single verified cost schedule",
                code_clause="NHAI Cost Estimate Guidelines",
                action="Confirm active link and archive draft sheet.",
                workbook_sheet="Workbook",
                confidence="Uncalibrated",
            )

        formula_cells = set()
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        formula_cells.add((ws.title, cell.coordinate))
        wb.close()

        cached_wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        error_cells = []
        for ws in cached_wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if (
                        cell.data_type == "e"
                        and (ws.title, cell.coordinate) in formula_cells
                    ):
                        error_cells.append((ws.title, cell.coordinate, cell.value))
        cached_wb.close()

        self.stats["boq_formula_cells"] = len(formula_cells)
        self.stats["boq_cached_errors"] = len(error_cells)
        if error_cells:
            sheet_names = sorted(set(sheet for sheet, _, _ in error_cells))
            first_errors = ", ".join(
                f"{sheet}!{coordinate} ({value})"
                for sheet, coordinate, value in error_cells[:5]
            )
            self._add_obs(
                "BOQ_ARITHMETIC",
                "Major",
                f"Cached Formula Errors Need Review ({len(error_cells)} cells)",
                f"{len(error_cells)} formula cells have cached Excel error values across "
                f"{len(sheet_names)} sheet(s): {', '.join(sheet_names)}. These are error cells, "
                f"not necessarily {len(error_cells)} independent root causes. Examples: {first_errors}.",
                os.path.basename(path),
                first_errors,
                "BOQ Audit Integrity Rule",
                "Cached formula results should be reviewed and recalculated",
                code_clause="NHAI Cost Estimate / BOQ Arithmetic",
                action="Open the listed sheets, correct broken references or formulas, recalculate and re-export.",
                workbook_sheet=error_cells[0][0],
                workbook_row=int(re.search(r"\d+", error_cells[0][1]).group()),
                confidence="Uncalibrated",
            )

    def audit_road_furniture(self):
        path = self._find_file("Road Furniture", ".pdf")
        if not path:
            return
        doc = fitz.open(path)
        text_chunks = []
        for page in doc:
            text_chunks.append(page.get_text("text"))
        doc.close()
        full_text = "\n".join(text_chunks)
        chainage_hits = len(re.findall(r"\d{3}\+\d{3}", full_text))
        self.stats["road_furniture_pages"] = len(text_chunks)
        self.stats["road_furniture_chainage_hits"] = chainage_hits

    def audit_alignment(self):
        kmz_paths = []
        for path in self.all_files:
            if path.lower().endswith(".kmz"):
                kmz_paths.append(path)
        if not kmz_paths:
            return

        path = kmz_paths[0]
        placemarks = 0
        line_strings = 0
        coordinate_points = 0
        try:
            with zipfile.ZipFile(path, "r") as kmz:
                kml_name = next((name for name in kmz.namelist() if name.lower().endswith(".kml")), None)
                if not kml_name:
                    return
                root = ET.fromstring(kmz.read(kml_name))
            for element in root.iter():
                tag = element.tag.split("}")[-1]
                if tag == "Placemark":
                    placemarks += 1
                elif tag == "LineString":
                    line_strings += 1
                elif tag == "coordinates" and element.text:
                    coordinate_points += len([part for part in element.text.strip().split() if part.strip()])
        except (zipfile.BadZipFile, ET.ParseError, OSError):
            return

        self.stats["alignment_placemarks"] = placemarks
        self.stats["alignment_linestrings"] = line_strings
        self.stats["alignment_coordinate_points"] = coordinate_points

    def audit_source_completeness(self):
        required_sources = [
            ("Main DPR", "Draft DPR"),
            ("Schedule A", "Schedule A"),
            ("Schedule B", "Schedule B"),
            ("Schedule C", "Schedule C"),
            ("Schedule D", "Schedule D"),
            ("Plan and Profile", "Plan & Profile"),
            ("TCS Drawing", "NH 753B TCS"),
            ("TCS Schedule", "TCS Schedule"),
            ("Curve Report", "Curve Reports"),
            ("Cost Estimate", "Cost Estimate"),
            ("Road Furniture", "Road Furniture"),
            ("Alignment", ".kmz"),
        ]
        available = 0
        missing = []
        for label, keyword in required_sources:
            matches = [p for p in self.all_files if keyword.lower() in os.path.basename(p).lower()]
            if matches:
                available += 1
            else:
                missing.append(label)

        self.stats["required_sources"] = len(required_sources)
        self.stats["available_sources"] = available
        self.stats["missing_sources"] = missing
        self.stats["source_coverage_pct"] = round(available * 100.0 / len(required_sources), 1)

        if missing:
            self._add_obs(
                "COMPLETENESS",
                "Critical",
                f"Required DPR Sources Missing ({len(missing)} of {len(required_sources)})",
                "The submitted bundle does not contain every source class used by the appraisal prototype. "
                f"Missing: {', '.join(missing)}.",
                "Uploaded / repository source inventory",
                f"{available} of {len(required_sources)} required source classes found",
                "Hackathon Deliverable / DPR Completeness",
                "All DPR reports, schedules, drawings and datasets should be present",
                code_clause="NHAI DPR Completeness",
                action="Supply the missing DPR source documents and rerun the complete audit.",
                evidence_status="Source inventory",
                confidence="Uncalibrated",
            )

    def audit_pdf_text_coverage(self):
        pdf_paths = [path for path in self.all_files if path.lower().endswith(".pdf")]
        total_pages = 0
        low_text_pages = []
        for path in pdf_paths:
            doc = fitz.open(path)
            for page_number, page in enumerate(doc, start=1):
                total_pages += 1
                if len(page.get_text("text").strip()) < 50:
                    low_text_pages.append((path, page_number))
            doc.close()

        readable_pages = total_pages - len(low_text_pages)
        coverage_pct = round(readable_pages * 100.0 / total_pages, 1) if total_pages else 0.0
        self.stats["pdf_files_scanned"] = len(pdf_paths)
        self.stats["pdf_pages_scanned"] = total_pages
        self.stats["pdf_low_text_pages"] = len(low_text_pages)
        self.stats["pdf_text_coverage_pct"] = coverage_pct

        if low_text_pages:
            references = ", ".join(
                f"{os.path.relpath(path, self.data_dir)} p.{page_number}"
                for path, page_number in low_text_pages[:12]
            )
            extra_count = len(low_text_pages) - min(len(low_text_pages), 12)
            suffix = f" and {extra_count} additional page(s)" if extra_count else ""
            self._add_obs(
                "COMPLETENESS",
                "Advisory",
                f"Low Extractable Text on {len(low_text_pages)} PDF Page(s)",
                "These pages contain fewer than 50 extractable text characters. They may be scanned pages "
                "or drawings with sparse text. OCR was not run; do not treat them as fully machine-reviewed.",
                "PDF text coverage scan",
                f"{readable_pages} of {total_pages} pages have at least 50 extractable characters",
                "OCR Readiness Check",
                f"Review these pages manually or configure OCR: {references}{suffix}",
                code_clause="Document Extraction Coverage",
                action="Inspect the listed pages and use OCR or manual review before marking the source fully reviewed.",
                evidence_status="Text coverage heuristic",
                confidence="Uncalibrated",
            )

    def run_all(self):
        self.observations = []
        self.stats = {}
        self.audit_source_completeness()
        self.audit_pdf_text_coverage()
        self.audit_tcs_schedule()
        self.audit_pavement_tcs_vs_schedule_b()
        self.audit_plan_and_profile()
        self.audit_curve_reports()
        self.audit_cost_estimate()
        self.audit_road_furniture()
        self.audit_alignment()
        
        cols = [
            "obs_id", "category", "severity", "chainage_m", "chainage", "title",
            "description", "source_a", "extracted_a", "source_b", "extracted_b",
            "code_clause", "suggested_action", "pdf_file", "pdf_page", "bbox",
            "evidence_refs",
            "evidence_status", "confidence", "workbook_sheet", "workbook_row",
            "review_status", "officer_remarks"
        ]
        if not self.observations:
            return pd.DataFrame(columns=cols), self.stats
        return pd.DataFrame(self.observations), self.stats