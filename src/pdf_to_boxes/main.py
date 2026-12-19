import argparse
from pathlib import Path

from pdf_to_boxes.pdf_to_boxes import PdfToBoxes


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract font bounding boxes from a PDF and save an annotated PNG."
    )
    parser.add_argument("-f", "--file-path", type=Path, required=True, help="Input PDF")
    parser.add_argument(
        "-r", "--resolution", type=int, default=150, help="Output resolution (DPI)"
    )
    parser.add_argument(
        "-p", "--page-index", type=int, default=0, help="Zero-based page index"
    )
    parser.add_argument(
        "-o",
        "--output-path",
        type=Path,
        help="Output PNG path (default: <input-name>.boxes.png)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing output PNG",
    )

    args = parser.parse_args()
    if args.resolution <= 0:
        parser.error("--resolution must be a positive integer")
    if args.page_index < 0:
        parser.error("--page-index must be zero or greater")

    pdf_to_boxes = PdfToBoxes(
        file_path=args.file_path,
        resolution=args.resolution,
        page_index=args.page_index,
        output_path=args.output_path,
        overwrite=args.overwrite,
    )
    output_path = pdf_to_boxes.convert()
    print(f"Output written to: {output_path}")


if __name__ == "__main__":
    main()
