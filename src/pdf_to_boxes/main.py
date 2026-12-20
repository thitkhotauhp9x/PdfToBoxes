import argparse
from pathlib import Path

from pdf_to_boxes.diagnostics import write_diagnostic_report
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
        "--diagnostic-output",
        type=Path,
        help="Optional JSON character/font diagnostic report path",
    )
    parser.add_argument(
        "--diagnostic-only",
        action="store_true",
        help="Generate the diagnostic JSON without creating a PNG preview",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing output files",
    )

    args = parser.parse_args()
    if args.resolution <= 0:
        parser.error("--resolution must be a positive integer")
    if args.page_index < 0:
        parser.error("--page-index must be zero or greater")
    if args.diagnostic_only and args.diagnostic_output is None:
        parser.error("--diagnostic-only requires --diagnostic-output")

    if args.diagnostic_output is not None:
        diagnostic_path = write_diagnostic_report(
            args.file_path,
            args.diagnostic_output,
            page_index=args.page_index,
            overwrite=args.overwrite,
        )
        print(f"Diagnostic report written to: {diagnostic_path}")

    if args.diagnostic_only:
        return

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
