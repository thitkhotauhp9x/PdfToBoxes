"""Integration tests using minimal generated PDFs and pdfplumber.

The fixtures are assembled with the Python standard library so the tests do
not require PyMuPDF or another PDF-writing dependency.
"""

import io
import unittest

import pdfplumber

from pdf_to_boxes.glyph_outline import transform_glyph_bbox_to_page


def build_pdf(
    mediabox: str = "0 0 400 300",
    cropbox: str | None = None,
    rotation: int = 0,
    text_matrix: str = "1 0 0 1 70 230",
    text_state: str = "",
) -> bytes:
    """Build a minimal one-page PDF containing one Helvetica character."""
    stream = (
        f"BT /F1 12 Tf {text_state} {text_matrix} Tm (A) Tj ET\n"
    ).encode("ascii")
    page_object = (
        f"<< /Type /Page /Parent 2 0 R /MediaBox [{mediabox}] "
    )
    if cropbox is not None:
        page_object += f"/CropBox [{cropbox}] "
    page_object += (
        f"/Rotate {rotation} "
        "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
    )

    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        page_object.encode("ascii"),
        (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    )

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{object_number} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))

    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF"
        ).encode("ascii")
    )
    return bytes(output)


class GlyphOutlinePdfIntegrationTests(unittest.TestCase):
    def extract_outline_bbox(self, pdf_bytes: bytes) -> tuple[float, ...]:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            page = pdf.pages[0]
            char = page.chars[0]
            return transform_glyph_bbox_to_page(
                (0, 0, 1000, 1000),
                units_per_em=1000,
                font_size_pt=12,
                char_matrix=char["matrix"],
                page_height_pt=page.height,
                mediabox_x0=page.mediabox[0],
                mediabox_top=page.mediabox[1],
            )

    def test_shifted_mediabox_preserves_page_relative_outline_bbox(self):
        normal = self.extract_outline_bbox(build_pdf())
        shifted = self.extract_outline_bbox(
            build_pdf(mediabox="-20 -30 380 270")
        )
        self.assertEqual(normal, (70, 58, 82, 70))
        self.assertEqual(shifted, normal)

    def test_cropbox_does_not_change_media_relative_character_geometry(self):
        normal = self.extract_outline_bbox(build_pdf())
        cropped = self.extract_outline_bbox(
            build_pdf(cropbox="0 0 300 250")
        )
        self.assertEqual(cropped, normal)

    def test_rotated_page_uses_rotated_character_matrix_and_page_height(self):
        rotated = self.extract_outline_bbox(build_pdf(rotation=90))
        self.assertEqual(rotated, (230, 70, 242, 82))

    def test_horizontal_scaling_and_text_rise_with_real_pdf_text_state(self):
        pdf_bytes = build_pdf(text_state="80 Tz 3 Ts")
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            page = pdf.pages[0]
            char = page.chars[0]
            result = transform_glyph_bbox_to_page(
                (0, 0, 1000, 1000),
                units_per_em=1000,
                font_size_pt=12,
                char_matrix=char["matrix"],
                page_height_pt=page.height,
                horizontal_scaling=0.8,
                rise_pt=3,
            )
        self.assertEqual(result, (70, 55, 79.6, 67))


if __name__ == "__main__":
    unittest.main()
