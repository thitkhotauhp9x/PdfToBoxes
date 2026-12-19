import unittest
from pathlib import Path
from unittest.mock import patch

from pdf_to_boxes.pdf_to_boxes import find_font_path, normalize_font_name
from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath


class FontMappingTests(unittest.TestCase):
    def test_normalizes_subset_prefix_and_separators(self):
        self.assertEqual(normalize_font_name("AAAAAA+Tahoma-Bold"), "tahomabold")

    def test_matches_any_font_alias(self):
        mapping = {FontPath("/fonts/tahoma.ttf"): ["Tahoma", "Tahoma-Bold", "Tahoma Bold"]}
        self.assertEqual(
            find_font_path(mapping, FontName("AAAAAA+Tahoma-Bold")),
            Path("/fonts/tahoma.ttf"),
        )

    def test_supports_legacy_single_name_mapping(self):
        mapping = {FontPath("/fonts/georgia.ttf"): FontName("Georgia")}
        self.assertEqual(find_font_path(mapping, FontName("BAAAAA+Georgia")), Path("/fonts/georgia.ttf"))

    def test_unmatched_font_returns_none(self):
        self.assertIsNone(find_font_path({}, FontName("AAAAAA+Tahoma-Bold")))


if __name__ == "__main__":
    unittest.main()
