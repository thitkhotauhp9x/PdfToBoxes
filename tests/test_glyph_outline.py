import unittest

from pdf_to_boxes.glyph_outline import transform_glyph_bbox_to_page


class GlyphOutlineTransformTests(unittest.TestCase):
    def test_identity_matrix_returns_page_bbox(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1500),
            units_per_em=1000,
            font_size_pt=12,
            char_matrix=(1, 0, 0, 1, 50, 700),
            page_height_pt=792,
        )
        self.assertEqual(result, (50, 74, 62, 92))

    def test_rotation_transforms_all_four_outline_corners(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=10,
            char_matrix=(0, 1, -1, 0, 100, 200),
            page_height_pt=400,
        )
        self.assertEqual(result, (90, 190, 100, 200))

    def test_non_uniform_ctm_scale_uses_unscaled_font_size(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=24,
            char_matrix=(1.5, 0, 0, 0.8, 50, 100),
            page_height_pt=400,
        )
        self.assertEqual(result, (50, 280.8, 86, 300))

    def test_horizontal_text_scaling_does_not_change_outline_font_size(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=24,
            char_matrix=(1, 0, 0, 1, 50, 300),
            page_height_pt=400,
        )
        self.assertEqual(result, (50, 76, 74, 100))

    def test_rejects_singular_matrix(self):
        with self.assertRaises(ValueError):
            transform_glyph_bbox_to_page(
                (0, 0, 1000, 1000),
                units_per_em=1000,
                font_size_pt=12,
                char_matrix=(1, 0, 2, 0, 0, 0),
                page_height_pt=792,
            )


if __name__ == "__main__":
    unittest.main()
