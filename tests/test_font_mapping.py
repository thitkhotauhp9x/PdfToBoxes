import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath
from pdf_to_boxes.pdf_to_boxes import (
    PdfToBoxes,
    find_font_path,
    normalize_font_name,
)


class FontNameMappingTests(unittest.TestCase):
    def test_normalizes_subset_prefix_and_style_separators(self):
        self.assertEqual(
            normalize_font_name("AAAAAA+Tahoma-Bold"),
            normalize_font_name("Tahoma Bold"),
        )

    def test_matches_postscript_name_in_aliases(self):
        font_path = Path("/tmp/tahoma-bold.ttf")
        mapping = {
            FontPath(font_path.as_posix()): (
                "Tahoma-Bold",
                "Tahoma Bold",
                "Tahoma",
            )
        }
        self.assertEqual(
            find_font_path(mapping, FontName("AAAAAA+Tahoma-Bold")),
            font_path,
        )

    def test_keeps_compatibility_with_single_name_mapping(self):
        font_path = Path("/tmp/tahoma.ttf")
        mapping = {FontPath(font_path.as_posix()): "Tahoma"}
        self.assertEqual(
            find_font_path(mapping, FontName("Tahoma")),
            font_path,
        )

    def test_returns_none_for_unmatched_font(self):
        mapping = {FontPath("/tmp/regular.ttf"): ("Tahoma", "Tahoma")}
        self.assertIsNone(
            find_font_path(mapping, FontName("AAAAAA+Tahoma-Bold"))
        )


class ConversionFallbackTests(unittest.TestCase):
    def test_unmatched_font_keeps_original_boxes_and_continues(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.pdf"
            output_path = Path(temp_dir) / "result.png"
            input_path.write_bytes(b"%PDF-test")

            converter = PdfToBoxes(input_path, output_path=output_path)
            original_box = MagicMock()
            original_box.fontname = "AAAAAA+Tahoma-Bold"
            boxes = [original_box]

            with (
                patch.object(converter, "read", return_value=boxes),
                patch.object(converter, "extract_font") as extract_font,
                patch.object(
                    converter,
                    "create_mapping_fontname",
                    return_value={},
                ) as create_mapping,
                patch.object(
                    converter, "debug_boxes", return_value=output_path
                ) as debug_boxes,
                self.assertLogs(
                    "pdf_to_boxes.pdf_to_boxes", level=logging.WARNING
                ) as captured,
            ):
                font_dir = Path(temp_dir) / "fonts"
                font_dir.mkdir()
                (font_dir / "embedded.ttf").write_bytes(b"font")
                extract_font.return_value.__enter__.return_value = font_dir
                extract_font.return_value.__exit__.return_value = False

                result = converter.convert()

            self.assertEqual(result, output_path)
            self.assertEqual(original_box.fontname, "AAAAAA+Tahoma-Bold")
            create_mapping.assert_called_once_with(font_dir)
            debug_boxes.assert_called_once_with(0, boxes)
            self.assertIn("keeping pdfplumber bounding boxes", captured.output[0])


if __name__ == "__main__":
    unittest.main()
