"""PDF character and font traceability report generation.

The report distinguishes source PDF metadata from inferred font matches.
CID/GID are reported as unavailable when the parser does not expose them.
"""

import json
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pdfplumber

from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath
from pdf_to_boxes.pdf_to_boxes import PdfToBoxes, find_font_path


def _json_value(value: Any) -> Any:
    """Convert PDF parser values into JSON-compatible primitives."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    return str(value)


def build_diagnostic_report(file_path: Path, page_index: int = 0) -> dict[str, Any]:
    """Build a read-only diagnostic report for every extractable character."""
    source = file_path.expanduser().resolve()
    with pdfplumber.open(source.as_posix()) as pdf:
        if not 0 <= page_index < len(pdf.pages):
            raise IndexError(
                f"Page index {page_index} is out of range for a "
                f"{len(pdf.pages)}-page PDF"
            )
        page = pdf.pages[page_index]
        source_chars = page.objects.get("char", [])
        page_height = float(page.height)
        page_metadata = {
            "page_index": page_index,
            "page_number": page_index + 1,
            "width_pt": page.width,
            "height_pt": page.height,
            "rotation_degrees": getattr(page, "rotation", None),
            "mediabox": _json_value(getattr(page, "mediabox", None)),
            "cropbox": _json_value(getattr(page, "cropbox", None)),
        }
        characters = []
        font_names: set[str] = set()
        for index, char in enumerate(source_chars):
            font_name = char.get("fontname")
            if font_name:
                font_names.add(str(font_name))
            text = str(char.get("text", ""))
            top = char.get("top")
            bottom = char.get("bottom")
            characters.append(
                {
                    "character_index": index,
                    "text": text,
                    "unicode_codepoints": [f"U+{ord(item):04X}" for item in text],
                    "font": {
                        "pdf_font_name": font_name,
                        "font_size_pt": char.get("size"),
                        "embedded_font_file": None,
                        "mapping_status": "pending",
                    },
                    "glyph_identity": {
                        "cid": None,
                        "gid": None,
                        "unicode_source": "pdfplumber character text",
                        "cid_gid_status": "not_exposed_by_pdfplumber",
                    },
                    "text_state": {
                        "advance": char.get("adv"),
                        "upright": char.get("upright"),
                        "matrix": _json_value(char.get("matrix")),
                    },
                    "bounding_box": {
                        "coordinate_system": "pdfplumber_page_coordinates",
                        "x0_pt": char.get("x0"),
                        "top_pt": top,
                        "x1_pt": char.get("x1"),
                        "bottom_pt": bottom,
                        "y0_pt": (
                            page_height - float(bottom) if bottom is not None else None
                        ),
                        "y1_pt": page_height - float(top) if top is not None else None,
                        "width_pt": char.get("width"),
                        "height_pt": char.get("height"),
                    },
                }
            )

    font_files: list[Path] = []
    mapping: Mapping[FontPath, FontName | list[str]] = {}
    extraction_status = "not_attempted"
    extraction_error = None
    with tempfile.TemporaryDirectory() as temp_dir:
        font_dir = Path(temp_dir)
        try:
            subprocess.run(
                ["mutool", "extract", source.as_posix()],
                cwd=font_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            font_files = sorted(
                [*font_dir.glob("*.ttf"), *font_dir.glob("*.otf")],
                key=lambda item: item.name,
            )
            extraction_status = "completed"
            if font_files:
                mapping = PdfToBoxes.create_mapping_fontname(font_dir)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            extraction_status = "failed"
            extraction_error = f"{type(exc).__name__}: {exc}"

        font_summary = []
        matched_by_pdf_name: dict[str, dict[str, Any]] = {}
        for font_name in sorted(font_names):
            matched_path = None
            mapping_status = "no_embedded_font_extracted"
            aliases: list[str] = []
            try:
                matched_path = find_font_path(mapping, FontName(font_name))
            except (TypeError, ValueError):
                mapping_status = "invalid_pdf_font_name"
            if matched_path is not None:
                mapping_status = "matched_by_name_unverified"
                aliases_value = mapping.get(FontPath(matched_path.as_posix()), [])
                aliases = (
                    [str(value) for value in aliases_value if value]
                    if isinstance(aliases_value, (list, tuple))
                    else [str(aliases_value)]
                )
            elif extraction_status == "failed":
                mapping_status = "font_extraction_failed"
            elif font_files:
                mapping_status = "unmatched_font_name"
            result = {
                "pdf_font_name": font_name,
                "embedded_font_file": (
                    matched_path.name if matched_path is not None else None
                ),
                "font_aliases": aliases,
                "mapping_status": mapping_status,
            }
            matched_by_pdf_name[font_name] = result
            font_summary.append(result)

        for character in characters:
            font_name = character["font"]["pdf_font_name"]
            match = matched_by_pdf_name.get(str(font_name))
            if match:
                character["font"]["embedded_font_file"] = match[
                    "embedded_font_file"
                ]
                character["font"]["mapping_status"] = match["mapping_status"]
            else:
                character["font"]["mapping_status"] = (
                    "font_name_unavailable" if font_name is None else "unmatched"
                )

    return {
        "schema_version": "1.0",
        "source": {
            "file_name": source.name,
            "file_size_bytes": source.stat().st_size,
        },
        "page": page_metadata,
        "summary": {
            "character_count": len(characters),
            "unique_pdf_font_count": len(font_names),
            "embedded_font_file_count": len(font_files),
            "font_extraction_status": extraction_status,
            "font_extraction_error": extraction_error,
        },
        "fonts": font_summary,
        "characters": characters,
        "limitations": [
            (
                "CID and GID are null because pdfplumber does not expose them "
                "in its public character dictionaries."
            ),
            (
                "A font name match is not proof that the embedded font face "
                "or glyph encoding is correct."
            ),
            (
                "Unicode code points describe extracted text and are not "
                "asserted to be original PDF character codes."
            ),
            (
                "The transformation matrix is recorded as exposed by "
                "pdfplumber; no coordinate correction is applied."
            ),
            (
                "Font file paths are represented by basenames because "
                "extracted files live in a temporary directory."
            ),
        ],
    }


def write_diagnostic_report(
    file_path: Path, output_path: Path, page_index: int = 0, overwrite: bool = False
) -> Path:
    """Write a diagnostic report without modifying the source PDF."""
    source = file_path.expanduser().resolve()
    destination = output_path.expanduser().resolve()
    if source == destination:
        raise ValueError("Diagnostic output path must not overwrite the input PDF")
    if destination.exists() and not overwrite:
        raise FileExistsError(
            f"Diagnostic output already exists: {destination}. "
            "Pass --overwrite to replace it."
        )
    report = build_diagnostic_report(source, page_index)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return destination
