import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from pdf_to_boxes.models.box import Box
from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath
from pdf_to_boxes.models.units.px import Px
from pdf_to_boxes.pdf_to_boxes import PdfToBoxes, find_font_path, normalize_font_name


class FontMappingTests(unittest.TestCase):
    def test_normalizes_subset_prefix_and_separators(self):
        self.assertEqual(normalize_font_name("AAAAAA+Tahoma-Bold"), "tahomabold")

    def test_matches_any_font_alias(self):
        mapping = {
            FontPath("/fonts/tahoma.ttf"): [
                "Tahoma",
                "Tahoma-Bold",
                "Tahoma Bold",
            ]
        }
        self.assertEqual(
            find_font_path(mapping, FontName("AAAAAA+Tahoma-Bold")),
            Path("/fonts/tahoma.ttf"),
        )

    def test_supports_legacy_single_name_mapping(self):
        mapping = {FontPath("/fonts/georgia.ttf"): FontName("Georgia")}
        self.assertEqual(
            find_font_path(mapping, FontName("BAAAAA+Georgia")),
            Path("/fonts/georgia.ttf"),
        )

    def test_unmatched_font_returns_none(self):
        self.assertIsNone(find_font_path({}, FontName("AAAAAA+Tahoma-Bold")))


class ConvertFallbackTests(unittest.TestCase):
    def setUp(self):
        self.original_box = Box(
            x=Px(10),
            y=Px(20),
            w=Px(30),
            h=Px(40),
            label="A",
            fontname="AAAAAA+Tahoma-Bold",
            font_size=12,
        )
        self.converter = PdfToBoxes(Path("input.pdf"))

    def _run_convert_with_mapping(self, mapping, font_loader=None):
        with tempfile.TemporaryDirectory() as temp_dir:
            font_dir = Path(temp_dir)
            (font_dir / "embedded.ttf").touch()
            captured_boxes = []

            self.converter.read = lambda: [self.original_box]
            self.converter.debug_boxes = lambda _page, boxes: (
                captured_boxes.extend(boxes) or Path("output.png")
            )

            with (
                patch.object(self.converter, "extract_font") as extract_font,
                patch.object(
                    self.converter,
                    "create_mapping_fontname",
                    return_value=mapping,
                ),
                patch(
                    "pdf_to_boxes.pdf_to_boxes._load_font_info_cached",
                    side_effect=font_loader,
                ) if font_loader else patch(
                    "pdf_to_boxes.pdf_to_boxes._load_font_info_cached"
                ) as load_metrics,
            ):
                extract_font.return_value.__enter__.return_value = font_dir
                if font_loader is None:
                    load_metrics.side_effect = AssertionError(
                        "Font metrics should not be loaded"
                    )
                self.converter.convert()

            return captured_boxes[0]

    def test_unmatched_font_warns_and_preserves_original_box(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = self._run_convert_with_mapping({})

        self.assertEqual(
            (result.x.value, result.y.value, result.w.value, result.h.value),
            (10, 20, 30, 40),
        )
        self.assertTrue(any("No extracted font matches" in str(w.message) for w in caught))

    def test_font_metric_failure_warns_and_preserves_original_box(self):
        mapping = {FontPath("/fonts/embedded.ttf"): ["Tahoma-Bold"]}

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = self._run_convert_with_mapping(
                mapping,
                font_loader=OSError("font metrics unavailable"),
            )

        self.assertEqual(
            (result.x.value, result.y.value, result.w.value, result.h.value),
            (10, 20, 30, 40),
        )
        self.assertTrue(
            any("Could not load metrics" in str(w.message) for w in caught)
        )


if __name__ == "__main__":
    unittest.main()
