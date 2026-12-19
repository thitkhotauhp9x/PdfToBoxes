# PdfToBoxes

PdfToBoxes extracts character-level font bounding boxes from a PDF and writes an annotated PNG preview.

## Requirements

- Docker Engine
- Docker Compose v2 plugin

Python, Poetry, MuPDF (`mutool`), and FontForge are installed inside the image. They do not need to be installed on the host.

## Build

```bash
docker compose build
```

## Run with Docker Compose

Create input and output directories, then place the PDF you want to process in `input/`:

```bash
mkdir -p input output
cp /path/to/document.pdf input/
```

Run PdfToBoxes:

```bash
docker compose run --rm pdf-to-boxes \
  --file-path /input/document.pdf \
  --output-path /output/document.boxes.png \
  --resolution 150 \
  --page-index 0
```

The page index is zero-based. The generated PNG is written to the host `output/` directory. The input mount is read-only, so the source PDF is not modified by the container. When an embedded font is available, PdfToBoxes uses FontForge font metrics; PDFs without extractable embedded fonts still produce a preview using the character boxes reported by the PDF parser.

The input and output host directories can be changed with environment variables:

```bash
PDF_TO_BOXES_INPUT_DIR="$HOME/pdfs" \
PDF_TO_BOXES_OUTPUT_DIR="$HOME/pdf-results" \
docker compose run --rm pdf-to-boxes \
  --file-path /input/document.pdf \
  --output-path /output/document.boxes.png
```

To see all CLI options:

```bash
docker compose run --rm pdf-to-boxes --help
```

The CLI also supports running without Docker after installing the project dependencies and the system tools. When `--output-path` is omitted, the output is written beside the input PDF as `<input-name>.boxes.png`. Existing output files are not replaced unless `--overwrite` is supplied; the input PDF is never used as an output path.

## Docker integration tests

Run the same Docker checks used by CI:

```bash
./scripts/test-docker.sh
```

The test script:

- Validates the Compose configuration and builds the image.
- Checks Python package import, MuPDF, FontForge, and CLI startup inside the container.
- Processes the committed PDF fixture and verifies that a non-empty PNG is created in the mounted output directory.
- Verifies that the fixture PDF is unchanged.
- Checks that a missing input fails and does not create an output file.

The script creates a temporary output directory and removes only that directory when it exits. It does not delete or overwrite files in your own input/output folders.

## Troubleshooting

- **Docker daemon is unavailable:** Start Docker Desktop (macOS/Windows) or the Docker Engine service (Linux), then retry.
- **Compose command is unavailable:** Install the Docker Compose v2 plugin; the legacy standalone `docker-compose` command is not required.
- **Input file not found:** Confirm the file is inside the configured host input directory and use its container path under `/input`.
- **Cannot write output:** Confirm the output host directory exists and is writable, and that `--output-path` points under `/output` when using Compose.
- **PDF processing fails:** Confirm that the PDF is readable. FontForge-based font metrics are used when supported embedded fonts can be extracted; otherwise the tool falls back to PDF character bounding boxes.
