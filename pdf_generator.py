"""TECHLURA Offer Letter PDF Generator using PyMuPDF (fitz).

Uses the permanent master PDF template without modifying it, removes only the
existing intern-specific variable text spans on Page 1 via targeted redaction
(preserving all graphics, images, borders, signatures, seals, and Page 2), and
inserts the new intern details with dynamic overflow/wrap protection.
"""

from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import fitz

BASE_DIR = Path(__file__).resolve().parent
MASTER_TEMPLATE_PATH = BASE_DIR / "template" / "TECHLURA_Internship_Offer_S_Yuvaraj.pdf"


def is_serverless_env() -> bool:
    """Return True when running inside Vercel or another read-only serverless runtime."""
    return bool(
        os.environ.get("VERCEL")
        or os.environ.get("VERCEL_ENV")
        or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    )


def get_output_dir() -> Path:
    """Return writable directory for generated PDFs (/tmp on Vercel, output/ locally)."""
    custom_dir = os.environ.get("OFFER_OUTPUT_DIR", "").strip()
    if custom_dir:
        return Path(custom_dir)
    if is_serverless_env():
        return Path(tempfile.gettempdir()) / "techlura_offer_letters"
    return BASE_DIR / "output"


OUTPUT_DIR = get_output_dir()

# Exact variable span strings present in the master template (Page 1)
MASTER_VARIABLE_SPANS = {
    "07/12/2026",
    "TL-INT-2026-YUV-001",
    "S YUVARAJ",
    "Panimalar Engineering College | B.Tech (II Year)",
    "syuvaraj635@gmail.com | 9182966520",
    "Subject: Offer of Internship - Generative AI Intern",
    "Dear S YUVARAJ,",
    "We are pleased to offer you the position of Generative AI Intern at TECHLURA.",
    "Generative AI Intern",
    " Generative Artificial Intelligence",
    "Virtual (Online)",
    " 1 Month",
    " 07/01/2027",
    " To be confirmed",
}

# Optional TrueType font paths (Windows + Linux) when input contains non-WinAnsi glyphs (e.g. '₹')
UNICODE_FONT_CANDIDATES = {
    "tiro": (
        "ttf_times_r",
        [
            Path(r"C:\Windows\Fonts\times.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"),
        ],
    ),
    "tibo": (
        "ttf_times_b",
        [
            Path(r"C:\Windows\Fonts\timesbd.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
        ],
    ),
    "helv": (
        "ttf_sans_r",
        [
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ],
    ),
}

REQUIRED_FIELDS = [
    "full_name",
    "email",
    "phone",
    "college_name",
    "degree",
    "academic_year",
    "position",
    "department",
    "mode",
    "duration",
    "start_date",
    "end_date",
    "stipend",
    "offer_id",
    "issue_date",
]


def format_date_display(value: str) -> str:
    """Convert YYYY-MM-DD to DD/MM/YYYY while keeping existing DD/MM/YYYY intact."""
    cleaned = (value or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        dt = datetime.strptime(cleaned, "%Y-%m-%d")
        return dt.strftime("%d/%m/%Y")
    return cleaned


def sanitize_filename_part(value: str, fallback: str = "Intern") -> str:
    """Produce a filesystem-safe token for output filenames."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned[:60] or fallback


def _needs_unicode_font(text: str) -> bool:
    """Return True if text contains characters outside WinAnsi / Latin-1."""
    try:
        text.encode("cp1252")
        return False
    except UnicodeEncodeError:
        return True


def _resolve_font(page: fitz.Page, base_font: str, text: str) -> Tuple[str, fitz.Font, str]:
    """Return (fontname_for_insert, Font_object_for_measuring, safe_text).

    Uses exact Base14 PDF fonts ('helv', 'tiro', 'tibo') by default so output
    matches the master template typography, and registers a system TrueType font
    when Unicode glyphs such as '₹' require it (falling back to 'Rs. ' if no
    Unicode TrueType font is present on minimal serverless Linux images).
    """
    if _needs_unicode_font(text):
        reg_name, candidates = UNICODE_FONT_CANDIDATES.get(
            base_font, UNICODE_FONT_CANDIDATES["tiro"]
        )
        for ttf_path in candidates:
            if ttf_path.exists():
                page.insert_font(fontname=reg_name, fontfile=str(ttf_path))
                return reg_name, fitz.Font(fontfile=str(ttf_path)), text

        # Minimal Linux container fallback: normalize non-WinAnsi symbols cleanly
        normalized = text.replace("₹", "Rs. ")
        normalized = normalized.encode("cp1252", errors="replace").decode("cp1252")
        builtin_map = {"helv": "helv", "tiro": "tiro", "tibo": "tibo"}
        bname = builtin_map.get(base_font, "tiro")
        return bname, fitz.Font(bname), normalized

    builtin_map = {"helv": "helv", "tiro": "tiro", "tibo": "tibo"}
    bname = builtin_map.get(base_font, "tiro")
    return bname, fitz.Font(bname), text


def _measure_width(font_obj: fitz.Font, text: str, fontsize: float) -> float:
    return font_obj.text_length(text, fontsize=fontsize)


def _wrap_text(text: str, font_obj: fitz.Font, fontsize: float, max_width: float) -> List[str]:
    """Word-wrap text to fit within max_width, splitting long words if needed."""
    words = text.split()
    if not words:
        return [""]

    lines: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        if _measure_width(font_obj, candidate, fontsize) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
                current = ""
            # Handle a single unbroken token wider than max_width
            if _measure_width(font_obj, word, fontsize) <= max_width:
                current = word
            else:
                chunk = ""
                for ch in word:
                    if _measure_width(font_obj, chunk + ch, fontsize) <= max_width:
                        chunk += ch
                    else:
                        if chunk:
                            lines.append(chunk)
                        chunk = ch
                current = chunk
    if current:
        lines.append(current)
    return lines


def _redact_master_variables(page: fitz.Page) -> None:
    """Remove only the old intern-specific variable spans on Page 1."""
    text_dict = page.get_text("dict", flags=0)
    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if span.get("text") in MASTER_VARIABLE_SPANS:
                    r = fitz.Rect(span["bbox"])
                    # Trim 0.5pt vertically so adjacent static labels are never clipped
                    redact_rect = fitz.Rect(r.x0, r.y0 + 0.5, r.x1, r.y1 - 0.5)
                    page.add_redact_annot(redact_rect, fill=None)

    page.apply_redactions(
        images=fitz.PDF_REDACT_IMAGE_NONE,
        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
    )


def _insert_single_line_fit(
    page: fitz.Page,
    x: float,
    y: float,
    text: str,
    base_font: str,
    base_size: float,
    max_width: float,
    min_size: float = 8.0,
) -> None:
    """Insert single-line text, shrinking font size smoothly if it exceeds max_width."""
    fontname, font_obj, text = _resolve_font(page, base_font, text)
    size = base_size
    while size > min_size and _measure_width(font_obj, text, size) > max_width:
        size = round(size - 0.4, 2)

    page.insert_text(
        fitz.Point(x, y),
        text,
        fontname=fontname,
        fontsize=size,
        color=(0, 0, 0),
    )


def _insert_detail_row_value(
    page: fitz.Page,
    x: float,
    y: float,
    text: str,
    max_width: float,
) -> None:
    """Insert an Internship Details row value without overlapping adjacent rows."""
    fontname, font_obj, text = _resolve_font(page, "tiro", text)
    size = 10.5
    if _measure_width(font_obj, text, size) <= max_width:
        page.insert_text(fitz.Point(x, y), text, fontname=fontname, fontsize=size, color=(0, 0, 0))
        return

    # Step 1: shrink down to 8.0pt to keep on a single clean line
    while size > 8.0 and _measure_width(font_obj, text, size) > max_width:
        size = round(size - 0.4, 2)

    if _measure_width(font_obj, text, size) <= max_width:
        page.insert_text(fitz.Point(x, y), text, fontname=fontname, fontsize=size, color=(0, 0, 0))
        return

    # Step 2: wrap across 2 compact lines inside the 16pt row slot
    for wrap_size in (7.5, 6.8):
        lines = _wrap_text(text, font_obj, wrap_size, max_width)
        if len(lines) <= 2 or wrap_size == 6.8:
            offsets = [-3.2, 4.8] if len(lines) >= 2 else [0.0]
            for idx, line_text in enumerate(lines[:2]):
                page.insert_text(
                    fitz.Point(x, y + offsets[idx]),
                    line_text,
                    fontname=fontname,
                    fontsize=wrap_size,
                    color=(0, 0, 0),
                )
            return


def _layout_recipient_block(page: fitz.Page, data: Dict[str, str]) -> None:
    """Place the recipient & opening block (y=284..386) with wrap/scale overflow safety."""
    x_left = 58.0
    max_width = 479.0  # Page width 595.5 - 58.0 margin - 58.5 right margin

    items = [
        # (text, base_font, base_size, master_y, extra_gap_after)
        (data["full_name"], "tibo", 11.0, 296.0, 2.0),
        (f"{data['college_name']} | {data['degree']} ({data['academic_year']})", "tiro", 10.5, 309.0, 4.0),
        (f"{data['email']} | {data['phone']}", "tiro", 10.5, 324.0, 9.0),
        (f"Subject: Offer of Internship - {data['position']}", "tibo", 10.5, 344.0, 8.0),
        (f"Dear {data['full_name']},", "tibo", 11.0, 363.0, 3.0),
        (f"We are pleased to offer you the position of {data['position']} at TECHLURA.", "tiro", 10.5, 377.0, 0.0),
    ]

    resolved = []
    all_fit_single_line = True
    for text, base_font, base_size, master_y, gap_after in items:
        fontname, font_obj, safe_text = _resolve_font(page, base_font, text)
        if _measure_width(font_obj, safe_text, base_size) > max_width:
            all_fit_single_line = False
        resolved.append((safe_text, fontname, font_obj, base_size, master_y, gap_after))

    # Fast path: identical baseline positions to the master PDF
    if all_fit_single_line:
        for text, fontname, _, base_size, master_y, _ in resolved:
            page.insert_text(
                fitz.Point(x_left, master_y),
                text,
                fontname=fontname,
                fontsize=base_size,
                color=(0, 0, 0),
            )
        return

    # Dynamic wrap & scale path so long values never collide with 'Internship Details' (y0=391.31)
    max_bottom_y = 385.5
    chosen_layout = None
    attempts = [
        (1.0, 1.0),
        (1.0, 0.65),
        (1.0, 0.45),
        (0.95, 0.65),
        (0.90, 0.65),
        (0.85, 0.65),
        (0.80, 0.60),
        (0.75, 0.55),
        (0.70, 0.50),
    ]
    for scale, gap_factor in attempts:
        y = 294.5
        placements = []
        for idx, (text, fontname, font_obj, base_size, _, gap_after) in enumerate(resolved):
            sz = round(base_size * scale, 2)
            line_h = round(sz * 1.22, 2)
            wrapped = _wrap_text(text, font_obj, sz, max_width)
            for l_idx, line_text in enumerate(wrapped):
                if l_idx > 0:
                    y += line_h
                placements.append((y, line_text, fontname, sz))
            if idx < len(resolved) - 1:
                y += line_h + round(gap_after * gap_factor, 2)

        last_y = placements[-1][0]
        chosen_layout = placements
        if last_y <= max_bottom_y:
            break

    for y_pos, line_text, fontname, sz in chosen_layout or []:
        page.insert_text(
            fitz.Point(x_left, y_pos),
            line_text,
            fontname=fontname,
            fontsize=sz,
            color=(0, 0, 0),
        )


def validate_offer_payload(raw_data: Dict[str, str]) -> Tuple[Dict[str, str], List[str]]:
    """Normalize and validate all 15 required offer letter fields."""
    cleaned: Dict[str, str] = {}
    missing: List[str] = []

    for field in REQUIRED_FIELDS:
        val = str(raw_data.get(field, "")).strip()
        if field in ("start_date", "end_date", "issue_date"):
            val = format_date_display(val)
        cleaned[field] = val
        if not val:
            missing.append(field)

    return cleaned, missing


def generate_offer_letter(raw_data: Dict[str, str], output_dir: Path | None = None) -> Dict[str, str]:
    """Generate a two-page offer letter PDF from the master template.

    Returns metadata including filename and output path.
    """
    if not MASTER_TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Master template PDF not found: {MASTER_TEMPLATE_PATH}")

    data, missing = validate_offer_payload(raw_data)
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")

    target_dir = Path(output_dir) if output_dir else get_output_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    safe_id = sanitize_filename_part(data["offer_id"], "TL-INT")
    safe_name = sanitize_filename_part(data["full_name"], "Intern")
    filename = f"TECHLURA_Offer_{safe_id}_{safe_name}.pdf"
    output_path = target_dir / filename

    doc = fitz.open(str(MASTER_TEMPLATE_PATH))
    try:
        page = doc[0]
        _redact_master_variables(page)

        # Zone A: Top metadata (Issue Date & Offer Letter ID)
        _insert_single_line_fit(
            page, x=107.0, y=228.5, text=data["issue_date"],
            base_font="helv", base_size=12.0, max_width=428.0, min_size=9.0,
        )
        _insert_single_line_fit(
            page, x=162.0, y=244.5, text=data["offer_id"],
            base_font="helv", base_size=12.0, max_width=373.0, min_size=8.5,
        )

        # Zone B: Recipient address, Subject, Salutation, Opening sentence
        _layout_recipient_block(page, data)

        # Zone C: Internship Details rows (Working Hours remains unchanged)
        detail_rows = [
            (116.0, 421.0, data["position"], 421.0),
            (134.0, 437.0, data["department"], 403.0),
            (105.0, 453.0, data["mode"], 432.0),
            (120.5, 469.0, data["duration"], 416.5),
            (126.0, 485.0, data["start_date"], 411.0),
            (122.0, 501.0, data["end_date"], 415.0),
            (114.0, 517.0, data["stipend"], 423.0),
        ]
        for x_val, y_val, value, max_w in detail_rows:
            _insert_detail_row_value(page, x=x_val, y=y_val, text=value, max_width=max_w)

        # Page 2 is preserved verbatim from the master template
        doc.save(str(output_path), garbage=4, deflate=True)
    finally:
        doc.close()

    return {
        "filename": filename,
        "output_path": str(output_path),
    }
