import re
from typing import Optional, Tuple

CHAINAGE_RE = re.compile(r"(\d{1,3})\s*[+\-]\s*(\d{3}(?:\.\d+)?)")

STRUCTURE_MAP = {
    "P.C": "HPC", "PC": "HPC", "PIPE CULVERT": "HPC", "HPC": "HPC",
    "B.C": "BOX_CULVERT", "BC": "BOX_CULVERT", "BOX CULVERT": "BOX_CULVERT",
    "MNB": "MNB", "MINOR BRIDGE": "MNB",
    "MJB": "MJB", "MAJOR BRIDGE": "MJB",
    "VUP": "VUP", "LVUP": "LVUP", "LUVP": "LVUP",
    "PUP": "PUP", "FOB": "FOB", "FLYOVER": "FLYOVER",
    "CANAL SYPHON": "CANAL_SYPHON", "CANAL SHYPHONE": "CANAL_SYPHON",
}

def parse_chainage(raw: str) -> Optional[float]:
    """Convert '126+133' or '126+133.50m' -> meters as float."""
    if not raw:
        return None
    m = CHAINAGE_RE.search(str(raw))
    if not m:
        return None
    return int(m.group(1)) * 1000.0 + float(m.group(2))

def format_chainage(meters: Optional[float]) -> str:
    if meters is None:
        return "Project-Wide"
    km = int(meters // 1000)
    rem = meters % 1000
    return f"{km}+{rem:06.2f}" if rem % 1 else f"{km}+{int(rem):03d}"

def normalize_structure(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(raw or "").upper().strip())
    return STRUCTURE_MAP.get(cleaned, cleaned)

def parse_span(span_str: str) -> Tuple[Optional[int], Optional[float]]:
    """Extract (count, span_m) from strings like '3X7m' or '1X1.20m'."""
    if not span_str:
        return None, None
    m = re.search(r"(\d+)\s*[xX]\s*([\d\.]+)", str(span_str))
    if not m:
        return None, None
    return int(m.group(1)), float(m.group(2))

def parse_float(val) -> Optional[float]:
    m = re.search(r"-?[\d\.]+", str(val))
    return float(m.group(0)) if m else None