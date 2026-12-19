import json
import re
import subprocess
import tempfile
import warnings
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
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


def normalize_font_name(font_name: str) -> str:
    """Normalize PDF subset names and FontForge family names for matching."""
    without_subset = re.sub(r"^[A-Z]{6}\+", "", font_name)
    return re.sub(r"[^a-z0-9]", "", without_subset.casefold())


def find_font_path(
    mapping: Mapping[FontPath, FontName | list[str] | tuple[str, ...]],
    font_name: FontName,
) -> Path | None:
    target = normalize_font_name(str(font_name))
    matches: list[Path] = []

    # FontForge aliases are ordered: PostScript name, full name, family name.
    # Legacy scalar mappings are treated as a highest-priority exact name.
    max_alias_count = (
        max(
            (len(names) if isinstance(names, (list, tuple)) else 1)
            for names in mapping.values()
        )
        if mapping
        else 0
    )

    for alias_index in range(max_alias_count):
        matches.clear()
        for font_path, mapped_names in mapping.items():
            aliases = (
                mapped_names
                if isinstance(mapped_names, (list, tuple))
                else [mapped_names]
            )
            if (
                len(aliases) > alias_index
                and aliases[alias_index]
                and normalize_font_name(str(aliases[alias_index])) == target
            ):
                matches.append(Path(font_path))
        if matches:
            # Never select arbitrarily when the same-priority alias is ambiguous.
            return matches[0] if len(matches) == 1 else None
    return None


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
                boxes.append(
                    Box(
                        x=Pt2Px(pt=Pt(char["x0"]), dpi=self.resolution),
                        y=Pt2Px(Pt(page.height), self.resolution)
                        - Pt2Px(Pt(char["y1"]), self.resolution),
                        w=Pt2Px(Pt(char["width"]), self.resolution),
                        h=Pt2Px(Pt(char["height"]), self.resolution),
                        label=char["text"],
                        fontname=char["fontname"],
                        font_size=char["size"],
                    )
                )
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
            image = pdf.pages[page_index].to_image(resolution=self.resolution)
            # PageImage.save() writes the annotated layer, not the original render.
            draw = ImageDraw.Draw(image.annotated)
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
                capture_output=True,
                text=True,
            )
            yield Path(temp_dir)

    @staticmethod
    def create_mapping_fontname(
        font_dir: Path,
    ) -> Mapping[FontPath, FontName | list[str]]:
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
            return json.loads(Path(temp_file.name).read_text(encoding="utf-8"))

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
            return FontBox.model_validate_json(
                Path(temp_file.name).read_text(encoding="utf-8")
            )

    def convert(self) -> Path:
        boxes = self.read()
        if not boxes:
            warnings.warn(
                "No character bounding boxes were detected on PDF page "
                f"{self.page_index + 1}; the output PNG will contain no annotations. "
                "The page may contain only images or vector outlines instead of "
                "extractable text.",
                RuntimeWarning,
                stacklevel=2,
            )
        with self.extract_font() as font_dir:
            extracted_fonts = sorted([*font_dir.glob("*.ttf"), *font_dir.glob("*.otf")])
            if not extracted_fonts:
                warnings.warn(
                    "No embedded TTF/OTF fonts were extracted; "
                    "preserving original pdfplumber bounding boxes.",
                    RuntimeWarning,
                    stacklevel=2,
                )
            else:
                font_mapping = self.create_mapping_fontname(font_dir)
                metrics_cache: dict[Path, FontBox[float]] = {}
                warned_unmatched: set[str] = set()
                for box in boxes:
                    font_path = find_font_path(font_mapping, FontName(box.fontname))
                    if font_path is None:
                        if box.fontname not in warned_unmatched:
                            warnings.warn(
                                "No extracted font matches PDF font name: "
                                f"{box.fontname}; preserving original "
                                "pdfplumber bounding box.",
                                RuntimeWarning,
                                stacklevel=2,
                            )
                            warned_unmatched.add(box.fontname)
                        continue
                    try:
                        if font_path not in metrics_cache:
                            metrics_cache[font_path] = self.load_font_info(font_path)
                        font_box = metrics_cache[font_path]
                    except (OSError, ValueError, subprocess.SubprocessError) as exc:
                        warnings.warn(
                            f"Could not load metrics for PDF font {box.fontname!r}: "
                            f"{exc}; preserving original pdfplumber bounding box.",
                            RuntimeWarning,
                            stacklevel=2,
                        )
                        continue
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
                            y_max_px = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.y_max),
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
                            box.w = x_max_px - x_min_px
                            box.h = Pt2Px(
                                pt=Em2Pt(
                                    em=Em(char.box.y_max - char.box.y_min),
                                    font_size=box.font_size,
                                    em_size=Em(font_box.em),
                                ),
                                dpi=self.resolution,
                            )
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
