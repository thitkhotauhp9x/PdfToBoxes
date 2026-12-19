import base64
import shutil
import tempfile
import unittest
import warnings
import zlib
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from pdf_to_boxes.models.box import Box
from pdf_to_boxes.models.font_box import FontBox
from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath
from pdf_to_boxes.models.units.px import Px
from pdf_to_boxes.pdf_to_boxes import PdfToBoxes, find_font_path, normalize_font_name


class FontMappingTests(unittest.TestCase):
    def test_normalizes_subset_prefix_and_separators(self):
        self.assertEqual(normalize_font_name("AAAAAA+Tahoma-Bold"), "tahomabold")

    def test_matches_postscript_full_and_family_aliases(self):
        mapping = {
            FontPath("/fonts/tahoma.ttf"): ["Tahoma", "Tahoma-Bold", "Tahoma Bold"]
        }
        for name in ("AAAAAA+Tahoma-Bold", "Tahoma Bold", "Tahoma"):
            with self.subTest(name=name):
                self.assertEqual(
                    find_font_path(mapping, FontName(name)), Path("/fonts/tahoma.ttf")
                )

    def test_supports_legacy_single_name_mapping(self):
        mapping = {FontPath("/fonts/georgia.ttf"): FontName("Georgia")}
        self.assertEqual(
            find_font_path(mapping, FontName("BAAAAA+Georgia")),
            Path("/fonts/georgia.ttf"),
        )

    def test_unmatched_font_returns_none(self):
        self.assertIsNone(find_font_path({}, FontName("AAAAAA+Tahoma-Bold")))

    def test_postscript_name_takes_priority_over_earlier_family_match(self):
        mapping = {
            FontPath("/fonts/arial.ttf"): ["ArialMT", "Arial Regular", "Arial"],
            FontPath("/fonts/arial-bold.ttf"): [
                "Arial-Bold",
                "Arial Bold",
                "Arial",
            ],
        }
        self.assertEqual(
            find_font_path(mapping, FontName("AAAAAA+Arial-Bold")),
            Path("/fonts/arial-bold.ttf"),
        )

    def test_ambiguous_family_name_returns_none(self):
        mapping = {
            FontPath("/fonts/arial.ttf"): ["ArialMT", "Arial Regular", "Arial"],
            FontPath("/fonts/arial-bold.ttf"): [
                "Arial-Bold",
                "Arial Bold",
                "Arial",
            ],
        }
        self.assertIsNone(find_font_path(mapping, FontName("Arial")))


class ConvertFallbackTests(unittest.TestCase):
    def setUp(self):
        self.converter = PdfToBoxes(Path("input.pdf"))

    def _box(self, fontname="AAAAAA+Tahoma-Bold", label="A"):
        return Box(
            x=Px(10),
            y=Px(20),
            w=Px(30),
            h=Px(40),
            label=label,
            fontname=fontname,
            font_size=12,
        )

    def _run_convert(self, boxes, mapping, loader=None, extracted=True):
        with tempfile.TemporaryDirectory() as temp_dir:
            font_dir = Path(temp_dir)
            if extracted:
                (font_dir / "embedded.ttf").touch()
            captured = []
            self.converter.read = lambda: boxes
            self.converter.debug_boxes = lambda _page, result: (
                captured.extend(result) or Path("output.png")
            )
            with (
                patch.object(self.converter, "extract_font") as extract_font,
                patch.object(
                    self.converter, "create_mapping_fontname", return_value=mapping
                ) as create_map,
                patch.object(self.converter, "load_font_info") as load_info,
            ):
                extract_font.return_value.__enter__.return_value = font_dir
                if isinstance(loader, BaseException):
                    load_info.side_effect = loader
                else:
                    load_info.return_value = loader
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    self.converter.convert()
            return captured, caught, create_map, load_info

    def test_empty_character_list_emits_clear_warning(self):
        boxes, caught, create_map, load_info = self._run_convert(
            [], {}, extracted=False
        )
        self.assertEqual(boxes, [])
        self.assertTrue(
            any(
                "No character bounding boxes were detected" in str(w.message)
                for w in caught
            )
        )
        create_map.assert_not_called()
        load_info.assert_not_called()

    def test_unmatched_font_warns_and_preserves_original_box(self):
        boxes, caught, _, load_info = self._run_convert([self._box()], {})
        self.assertEqual(
            (boxes[0].x.value, boxes[0].y.value, boxes[0].w.value, boxes[0].h.value),
            (10, 20, 30, 40),
        )
        self.assertTrue(
            any("No extracted font matches" in str(w.message) for w in caught)
        )
        load_info.assert_not_called()

    def test_font_metric_failure_warns_and_preserves_original_box(self):
        mapping = {FontPath("/fonts/embedded.ttf"): ["Tahoma-Bold"]}
        boxes, caught, _, _ = self._run_convert(
            [self._box()], mapping, loader=OSError("metrics unavailable")
        )
        self.assertEqual(
            (boxes[0].x.value, boxes[0].y.value, boxes[0].w.value, boxes[0].h.value),
            (10, 20, 30, 40),
        )
        self.assertTrue(any("Could not load metrics" in str(w.message) for w in caught))

    def test_no_extracted_fonts_warns_and_preserves_original_box(self):
        boxes, caught, create_map, load_info = self._run_convert(
            [self._box()], {}, extracted=False
        )
        self.assertEqual(boxes[0].w.value, 30)
        self.assertTrue(
            any("No embedded TTF/OTF fonts" in str(w.message) for w in caught)
        )
        create_map.assert_not_called()
        load_info.assert_not_called()

    def test_mapping_and_metrics_are_loaded_once_per_conversion(self):
        mapping = {FontPath("/fonts/embedded.ttf"): ["Tahoma-Bold"]}
        metrics = FontBox.model_validate(
            {
                "em": 1000,
                "ascent": 800,
                "chars": [
                    {
                        "char": "A",
                        "unicode": 65,
                        "box": {
                            "x_min": 0,
                            "y_min": 0,
                            "x_max": 600,
                            "y_max": 700,
                        },
                    }
                ],
            }
        )
        boxes, _, create_map, load_info = self._run_convert(
            [self._box(), self._box()], mapping, loader=metrics
        )
        self.assertEqual(len(boxes), 2)
        create_map.assert_called_once()
        load_info.assert_called_once()
        self.assertNotEqual(boxes[0].w.value, 30)


@unittest.skipUnless(
    shutil.which("mutool") and shutil.which("fontforge"),
    "mutool and FontForge are required for embedded-font integration tests",
)
class EmbeddedPdfIntegrationTests(unittest.TestCase):
    def test_original_uml_pdf_converts_to_nonempty_png(self):
        source_pdf = Path(__file__).parent / "uml.pdf"
        self.assertTrue(source_pdf.is_file(), f"Missing original PDF: {source_pdf}")
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "uml.png"
            converter = PdfToBoxes(source_pdf, output_path=output)
            original_debug_boxes = converter.debug_boxes

            def inspect_boxes(page_index, boxes):
                xs = [box.x.value for box in boxes]
                ys = [box.y.value for box in boxes]
                rights = [(box.x + box.w).value for box in boxes]
                bottoms = [(box.y + box.h).value for box in boxes]
                print(
                    "UML_BOX_DIAGNOSTICS",
                    {
                        "count": len(boxes),
                        "x_min": min(xs, default=None),
                        "y_min": min(ys, default=None),
                        "x_max": max(rights, default=None),
                        "y_max": max(bottoms, default=None),
                    },
                )
                return original_debug_boxes(page_index, boxes)

            converter.debug_boxes = inspect_boxes
            converter.convert()
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            with Image.open(output) as image:
                rgb = image.convert("RGB")
                red_pixels = sum(
                    1
                    for red, green, blue, *_ in rgb.getdata()
                    if red > 180 and green < 100 and blue < 100
                )
                print(
                    "UML_IMAGE_DIAGNOSTICS",
                    {"size": image.size, "red_pixels": red_pixels},
                )
            self.assertGreater(
                red_pixels,
                0,
                "The UML preview must contain visible red bounding-box outlines.",
            )

    def test_subset_tahoma_bold_pdf_converts_to_nonempty_png(self):
        encoded_fixture = (
            Path(__file__).parent / "fixtures" / "embedded-tahoma-bold.pdf.b64"
        )
        self.assertTrue(
            encoded_fixture.is_file(), f"Missing fixture: {encoded_fixture}"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = Path(temp_dir) / "embedded-tahoma-bold.pdf"
            fixture.write_bytes(
                zlib.decompress(base64.b64decode(encoded_fixture.read_text().strip()))
            )
            output = Path(temp_dir) / "embedded-tahoma-bold.png"
            converter = PdfToBoxes(fixture, output_path=output)
            converter.convert()
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
