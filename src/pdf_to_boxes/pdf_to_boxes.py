import json
import logging
import re
import subprocess
import tempfile
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pdfplumber
from PIL import ImageDraw

from pdf_to_boxes.models.box import Box
from pdf_to_boxes.models.font_box import FontBox
from pdf_to_boxes.models.units.em import Em
from pdf_to_boxes.models.units.em2pt import Em2Pt
from pdf_to_boxes.models.units.font_name import FontName
from pdf_to_boxes.models.units.font_path import FontPath
from pdf_to_boxes.models.units.pt import Pt
from pdf_to_boxes.models.units.pt2px import Pt2Px
from pdf_to_boxes.models.units.px import Px

LOGGER = logging.getLogger(__name__)


def normalize_font_name(font_name: str) -> str:
    """Normalize PDF subset names and common font naming variations."""
    without_subset = re.sub(r"^[A-Z]{6}\+", "", font_name)
    return re.sub(r"[^a-z0-9]", "", without_subset.casefold())


def find_font_path(
    mapping: Mapping[FontPath, str | Sequence[str]], font_name: FontName
) -> Path | None:
    """Find an extracted font by any known FontForge name."""
    target = normalize_font_name(str(font_name))
    for font_path, names in mapping.items():
        candidates = (names,) if isinstance(names, str) else names
        if any(normalize_font_name(str(name)) == target for name in candidates):
            return Path(font_path)
    return None


@lru_cache(maxsize=128)
def load_font_info(font_path: Path) -> FontBox:
    """Load glyph metrics once for each extracted font path."""
    return PdfToBoxes.load_font_info(font_path)


@dataclass
class PdfToBoxes:
    file_path: Path
    resolution: int = 150
    page_index: int = 0
    output_path: Path | None = None
    overwrite: bool = False

    def read(self) -> list[Box[Px]]:
        boxes: list[Box[Px]] = []
        with pdfplumber.open(self.file_path.as_posix()) as pdf:
            if not 0 <= self.page_index < len(pdf.pages):
                raise IndexError(
                    f"Page index {self.page_index} is out of range "
                    f"for a {len(pdf.pages)}-page PDF"
                )
            page = pdf.pages[self.page_index]
            for char in page.objects["char"]:
                box: Box[Px] = Box(
                    x=Pt2Px(pt=Pt(char["x0"]), dpi=self.resolution),
                    y=Pt2Px(Pt(page.height), self.resolution)
                    - Pt2Px(Pt(char["y1"]), self.resolution),
                    w=Pt2Px(Pt(char["width"]), self.resolution),
                    h=Pt2Px(Pt(char["height"]), self.resolution),
                    label=char["text"],
                    fontname=char["fontname"],
                    font_size=char["size"],
                )
                boxes.append(box)
        return boxes

    def debug_boxes(self, page_index: int, boxes: list[Box[Px]]) -> Path:
        output_path = self.output_path or self.file_path.with_name(
            f"{self.file_path.stem}.boxes.png"
        )
        if output_path.resolve() == self.file_path.resolve():
            raise ValueError("Output path must not overwrite the input PDF")
        if output_path.exists() and not self.overwrite:
            raise FileExistsError(
                f"Output file already exists: {output_path}. "
                "Pass --overwrite to replace it."
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with pdfplumber.open(self.file_path.as_posix()) as pdf:
            if not 0 <= page_index < len(pdf.pages):
                raise IndexError(
                    f"Page index {page_index} is out of range "
                    f"for a {len(pdf.pages)}-page PDF"
                )
            page = pdf.pages[page_index]
            image = page.to_image(resolution=self.resolution)
            draw = ImageDraw.Draw(image.original)
            for box in boxes:
                self.draw_box(draw, box)
            image.save(output_path.as_posix())

        return output_path

    @staticmethod
    def draw_box(draw, box: Box[Px]) -> None:
        draw.rectangle(
            [
                (round(box.x.value), round(box.y.value)),
                (round((box.x + box.w).value), round((box.y + box.h).value)),
            ],
            outline="red",
            width=1,
        )

    @contextmanager
    def extract_font(self) -> Generator[Path]:
        with tempfile.TemporaryDirectory() as temp_dir:
            subprocess.run(
                ["mutool", "extract", self.file_path.resolve().as_posix()],
                cwd=temp_dir,
                check=True,
            )
            yield Path(temp_dir)

    @staticmethod
    def create_mapping_fontname(font_dir: Path) -> Mapping[FontPath, Sequence[str]]:
        """Collect all useful font identifiers in a single FontForge pass."""
        script_path = (
            Path(__file__).resolve().parent
            / "fontforge_scripts"
            / "fontname_mapping.py"
        )
        with tempfile.NamedTemporaryFile(suffix=".output.json") as temp_file:
            subprocess.run(
                [
                    "fontforge",
                    "-script",
                    script_path.as_posix(),
                    "-d",
                    font_dir.as_posix(),
                    "-o",
                    temp_file.name,
                ],
                check=True,
            )
            raw_mapping = json.loads(Path(temp_file.name).read_text())
        return {
            FontPath(path): tuple(str(name) for name in names if name)
            for path, names in raw_mapping.items()
        }

    @staticmethod
    def load_font_info(font_path: Path) -> FontBox[float]:
        script_path = (
            Path(__file__).resolve().parent / "fontforge_scripts" / "font_info.py"
        )
        with tempfile.NamedTemporaryFile(suffix=".output.json") as temp_file:
            subprocess.run(
                [
                    "fontforge",
                    "-script",
                    script_path.as_posix(),
                    "-f",
                    font_path.as_posix(),
                    "-o",
                    temp_file.name,
                ],
                check=True,
            )
            return FontBox.model_validate_json(Path(temp_file.name).read_text())

    def convert(self) -> Path:
        boxes = self.read()

        with self.extract_font() as font_dir:
            extracted_fonts = sorted(
                [*font_dir.glob("*.ttf"), *font_dir.glob("*.otf")]
            )
            if extracted_fonts:
                font_mapping = self.create_mapping_fontname(font_dir)
                warned_fonts: set[str] = set()
                font_info_by_path: dict[Path, FontBox] = {}

                for box in boxes:
                    font_path = find_font_path(font_mapping, FontName(box.fontname))
                    if font_path is None:
                        if box.fontname not in warned_fonts:
                            LOGGER.warning(
                                "No extracted font matches PDF font name %r; "
                                "keeping pdfplumber bounding boxes for this font.",
                                box.fontname,
                            )
                            warned_fonts.add(box.fontname)
                        continue

                    if font_path not in font_info_by_path:
                        try:
                            font_info_by_path[font_path] = load_font_info(font_path)
                        except (ValueError, subprocess.CalledProcessError) as error:
                            LOGGER.warning(
                                "Could not load metrics for font %s (%s); "
                                "keeping pdfplumber bounding boxes.",
                                font_path.name,
                                error,
                            )
                            warned_fonts.add(box.fontname)
                            continue

                    font_box = font_info_by_path[font_path]
                    for char in font_box.chars:
                        if char.char == box.label:
                            x_min_px = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.x_min),
                                    font_size=box.font_size,
                                    em_size=Em(font_box.em),
                                ),
                                dpi=self.resolution,
                            )
                            y_min_px = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.y_min),
                                    font_size=box.font_size,
                                    em_size=Em(font_box.em),
                                ),
                                dpi=self.resolution,
                            )
                            x_max_px = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.x_max),
                                    font_size=box.font_size,
                                    em_size=Em(font_box.em),
                                ),
                                dpi=self.resolution,
                            )
                            y_max_px = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.y_max),
                                    font_size=box.font_size,
                                    em_size=Em(font_box.em),
                                ),
                                dpi=self.resolution,
                            )

                            box.w = x_max_px - x_min_px
                            box.h = y_max_px - y_min_px
                            box.x += x_min_px
                            box.y += (
                                Pt2Px(
                                    pt=Em2Pt(
                                        em=Em(font_box.ascent),
                                        font_size=box.font_size,
                                        em_size=Em(font_box.em),
                                    ),
                                    dpi=self.resolution,
                                )
                                - y_max_px
                            )
                            break

        return self.debug_boxes(self.page_index, boxes)
