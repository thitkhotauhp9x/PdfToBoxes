"""Experimental glyph-outline coordinate transforms.

This module contains geometry only. It does not resolve PDF font resources,
CID-to-GID mappings, or align PyMuPDF trace characters with pdfplumber chars.
The caller must supply the original text-state font size, not a scaled span size.
"""

import math


def transform_glyph_bbox_to_page(
    glyph_bbox: tuple[float, float, float, float],
    units_per_em: int,
    font_size_pt: float,
    char_matrix: tuple[float, float, float, float, float, float],
    page_height_pt: float,
) -> tuple[float, float, float, float]:
    """Transform a font-unit glyph bbox into pdfplumber page coordinates.

    font_size_pt must be the unscaled PDF text-state font size. char_matrix
    is the corresponding pdfplumber character matrix. The result is
    (x0, top, x1, bottom) in points, with a top-left page origin.

    The caller is responsible for supplying the correct font size and
    matrix for the glyph. This function does not infer horizontal scaling,
    text-state parameters, or character-to-trace alignment.
    """
    if units_per_em <= 0:
        raise ValueError("units_per_em must be positive")
    if not math.isfinite(font_size_pt) or font_size_pt <= 0:
        raise ValueError("font_size_pt must be finite and positive")
    if not math.isfinite(page_height_pt) or page_height_pt <= 0:
        raise ValueError("page_height_pt must be finite and positive")
    if len(glyph_bbox) != 4 or not all(math.isfinite(v) for v in glyph_bbox):
        raise ValueError("glyph_bbox must contain four finite coordinates")
    if len(char_matrix) != 6 or not all(math.isfinite(v) for v in char_matrix):
        raise ValueError("char_matrix must contain six finite values")

    a, b, c, d, e, f = char_matrix
    determinant = a * d - b * c
    if abs(determinant) <= 1e-12:
        raise ValueError("char_matrix must be invertible")

    font_unit_scale = font_size_pt / units_per_em
    gx0, gy0, gx1, gy1 = glyph_bbox
    corners = (
        (gx0, gy0),
        (gx0, gy1),
        (gx1, gy0),
        (gx1, gy1),
    )
    transformed = tuple(
        (
            a * x * font_unit_scale + c * y * font_unit_scale + e,
            b * x * font_unit_scale + d * y * font_unit_scale + f,
        )
        for x, y in corners
    )
    xs = tuple(point[0] for point in transformed)
    ys = tuple(point[1] for point in transformed)
    return (
        min(xs),
        page_height_pt - max(ys),
        max(xs),
        page_height_pt - min(ys),
    )
