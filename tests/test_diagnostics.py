import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdf_to_boxes.diagnostics import build_diagnostic_report, write_diagnostic_report


class DiagnosticReportTests(unittest.TestCase):
    def _page(self, chars=None):
        page = type("Page", (), {})()
        page.width = 612.0
        page.height = 792.0
        page.rotation = 0
        page.mediabox = (0, 0, 612, 792)
        page.cropbox = (0, 0, 612, 792)
        page.objects = {"char": chars or []}
        return page

    def _char(self, **overrides):
        value = {
            "text": "A",
            "fontname": "AAAAAA+Example-Regular",
            "size": 12.0,
            "adv": 8.0,
            "upright": True,
            "matrix": (1, 0, 0, 1, 72, 700),
            "x0": 72.0,
            "top": 82.0,
            "x1": 80.0,
            "bottom": 94.0,
            "width": 8.0,
            "height": 12.0,
        }
        value.update(overrides)
        return value

    def test_report_preserves_all_extracted_characters_and_source_geometry(self):
        page = self._page([self._char(), self._char(text="é", x0=80, x1=88)])
        with patch("pdf_to_boxes.diagnostics.pdfplumber.open") as open_pdf:
            pdf = open_pdf.return_value.__enter__.return_value
            pdf.pages = [page]
            with tempfile.NamedTemporaryFile(suffix=".pdf") as source:
                report = build_diagnostic_report(Path(source.name))
        self.assertEqual(report["summary"]["character_count"], 2)
        self.assertEqual(len(report["characters"]), 2)
        self.assertEqual(report["characters"][0]["bounding_box"]["y0_pt"], 698.0)
        self.assertEqual(
            report["characters"][0]["text_state"]["matrix"],
            [1, 0, 0, 1, 72, 700],
        )
        self.assertEqual(report["characters"][1]["unicode_codepoints"], ["U+00E9"])

    def test_cid_and_gid_are_explicitly_unavailable_not_guessed(self):
        page = self._page([self._char()])
        with patch("pdf_to_boxes.diagnostics.pdfplumber.open") as open_pdf:
            pdf = open_pdf.return_value.__enter__.return_value
            pdf.pages = [page]
            with patch("pdf_to_boxes.diagnostics.subprocess.run"):
                with patch(
                    "pdf_to_boxes.diagnostics.PdfToBoxes.create_mapping_fontname",
                    return_value={},
                ):
                    with tempfile.NamedTemporaryFile(suffix=".pdf") as source:
                        report = build_diagnostic_report(Path(source.name))
        glyph = report["characters"][0]["glyph_identity"]
        self.assertIsNone(glyph["cid"])
        self.assertIsNone(glyph["gid"])
        self.assertEqual(glyph["cid_gid_status"], "not_exposed_by_pdfplumber")

    def test_page_index_out_of_range_is_rejected(self):
        with patch("pdf_to_boxes.diagnostics.pdfplumber.open") as open_pdf:
            pdf = open_pdf.return_value.__enter__.return_value
            pdf.pages = [self._page()]
            with self.assertRaises(IndexError):
                build_diagnostic_report(Path("input.pdf"), page_index=1)

    def test_writer_refuses_to_overwrite_source_or_existing_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.pdf"
            source.write_bytes(b"%PDF")
            with self.assertRaises(ValueError):
                write_diagnostic_report(source, source)
            report = Path(temp_dir) / "report.json"
            report.write_text("{}")
            with self.assertRaises(FileExistsError):
                write_diagnostic_report(source, report)

    def test_writer_creates_valid_json_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.pdf"
            source.write_bytes(b"%PDF")
            output = Path(temp_dir) / "nested" / "report.json"
            page = self._page([self._char()])
            with patch("pdf_to_boxes.diagnostics.pdfplumber.open") as open_pdf:
                pdf = open_pdf.return_value.__enter__.return_value
                pdf.pages = [page]
                with patch("pdf_to_boxes.diagnostics.subprocess.run"):
                    with patch(
                        "pdf_to_boxes.diagnostics.PdfToBoxes.create_mapping_fontname",
                        return_value={},
                    ):
                        result = write_diagnostic_report(source, output)
            self.assertEqual(result, output.resolve())
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], "1.0")
            self.assertEqual(payload["summary"]["character_count"], 1)

    def test_uml_fixture_has_complete_character_records(self):
        fixture = Path(__file__).parent / "uml.pdf"
        report = build_diagnostic_report(fixture)
        self.assertGreater(report["summary"]["character_count"], 0)
        self.assertEqual(
            report["summary"]["character_count"], len(report["characters"])
        )
        self.assertTrue(
            all("bounding_box" in character for character in report["characters"])
        )


if __name__ == "__main__":
    unittest.main()
