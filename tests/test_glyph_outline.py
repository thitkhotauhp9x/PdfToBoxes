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

    def test_horizontal_scaling_and_text_rise_are_applied(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=12,
            char_matrix=(1, 0, 0, 1, 50, 100),
            page_height_pt=300,
            horizontal_scaling=0.8,
            rise_pt=3,
        )
        self.assertEqual(result, (50, 185, 59.6, 197))

    def test_text_rise_is_transformed_by_character_matrix(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=10,
            char_matrix=(0, 1, -1, 0, 100, 200),
            page_height_pt=400,
            rise_pt=2,
        )
        self.assertEqual(result, (88, 190, 98, 200))

    def test_non_zero_mediabox_origin_matches_pdfplumber_coordinates(self):
        result = transform_glyph_bbox_to_page(
            (0, 0, 1000, 1000),
            units_per_em=1000,
            font_size_pt=12,
            char_matrix=(1, 0, 0, 1, 70, 330),
            page_height_pt=400,
            mediabox_x0=-20,
            mediabox_top=30,
        )
        self.assertEqual(result, (50, 88, 62, 100))

    def test_rejects_singular_matrix(self):
        with self.assertRaises(ValueError):
            transform_glyph_bbox_to_page(
                (0, 0, 1000, 1000),
                units_per_em=1000,
                font_size_pt=12,
                char_matrix=(1, 0, 2, 0, 0, 0),
                page_height_pt=792,
            )

    def test_rejects_zero_horizontal_scaling(self):
        with self.assertRaises(ValueError):
            transform_glyph_bbox_to_page(
                (0, 0, 1000, 1000),
                units_per_em=1000,
                font_size_pt=12,
                char_matrix=(1, 0, 0, 1, 0, 0),
                page_height_pt=792,
                horizontal_scaling=0,
            )


if __name__ == "__main__":
    unittest.main()
