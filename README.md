# PdfToBoxes

PdfToBoxes extracts character-level font bounding boxes from a PDF and writes an annotated PNG preview.

## Requirements

- Docker Engine / Docker Desktop
- Docker Compose v2 plugin (only for the Compose workflow)

Python, Poetry, MuPDF (`mutool`), and FontForge are installed inside the image. They do not need to be installed on the host.

## PDF character/font diagnostics (M1)

Generate a JSON report for one page without creating a PNG preview:

```zsh
docker run --rm \
  -v "$PWD/input:/input:ro" \
  -v "$PWD/output:/output" \
  ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0 \
  --file-path /input/document.pdf \
  --page-index 0 \
  --diagnostic-output /output/document.diagnostics.json \
  --diagnostic-only
```

The report records each extractable character, its Unicode code points, PDF font name, embedded-font filename when matched by name, font size, advance, text matrix, and original page-coordinate bounding box. Font matches are explicitly marked `matched_by_name_unverified`; a name match is not proof of a correct face or glyph mapping.

CID/GID are reported as unavailable because pdfplumber's public character dictionaries do not expose those identifiers. They are never inferred from Unicode. The report records this limitation so downstream stages do not treat missing identifiers as verified data.

To create the diagnostic JSON and the normal PNG preview in one invocation, omit `--diagnostic-only`:

```zsh
docker run --rm \
  -v "$PWD/input:/input:ro" \
  -v "$PWD/output:/output" \
  ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0 \
  --file-path /input/document.pdf \
  --diagnostic-output /output/document.diagnostics.json \
  --output-path /output/document.boxes.png
```

Use `--overwrite` only when intentionally replacing existing output files. The input PDF is never modified.

## Run with the published Docker image

The following example uses the versioned GHCR image for the published `v0.1.0` release. It assumes that the PDF exists at `input/document.pdf` relative to the current directory.

```zsh
IMAGE="${PDF_TO_BOXES_IMAGE:-ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0}"
mkdir -p "$PWD/output"

docker pull "$IMAGE"

docker run --rm \
  -v "$PWD/input:/input:ro" \
  -v "$PWD/output:/output" \
  "$IMAGE" \
  --file-path "/input/document.pdf" \
  --output-path "/output/document.boxes.png"
```

The left side of each volume mount is a directory on your Mac; the right side is its path inside the container. The input directory is mounted read-only (`:ro`), while the output directory is writable. The generated file will be `output/document.boxes.png` on the host. Quote paths as shown; this also works when the host directory contains spaces.

For example, this layout:

```text
project/
├── input/
│   └── document.pdf
└── output/
    └── document.boxes.png
```

To verify the result:

```zsh
test -s "./output/document.boxes.png" && file "./output/document.boxes.png"
```

The command should report a non-empty PNG image. The image tag above is version-pinned; set `PDF_TO_BOXES_IMAGE` when using a different published version.

## Zsh helper (macOS)

Add this function to `~/.zshrc`:

```zsh
# Source this file from ~/.zshrc to define the pdf-to-boxes function.
: "${PDF_TO_BOXES_IMAGE:=ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0}"

pdf-to-boxes() {
  emulate -L zsh
  setopt local_options no_unset pipe_fail

  if (( $# != 1 )); then
    print -u2 "Usage: pdf-to-boxes <input.pdf>"
    return 2
  fi

  local input_arg="$1"
  if [[ ! -f "$input_arg" ]]; then
    print -u2 "pdf-to-boxes: input file not found: $input_arg"
    return 2
  fi

  if ! command -v docker >/dev/null 2>&1; then
    print -u2 "pdf-to-boxes: Docker CLI not found; install/start Docker Desktop."
    return 127
  fi

  if ! docker info >/dev/null 2>&1; then
    print -u2 "pdf-to-boxes: Docker daemon is unavailable; start Docker Desktop."
    return 125
  fi

  local input_file="${input_arg:A}"
  local input_name="${input_file:t:r}"
  local output_dir="${PDF_TO_BOXES_OUTPUT_DIR:-${input_file:h}}"
  local image="${PDF_TO_BOXES_IMAGE:-ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0}"

  if ! mkdir -p "$output_dir"; then
    print -u2 "pdf-to-boxes: cannot create output directory: $output_dir"
    return 1
  fi
  output_dir="${output_dir:A}"

  docker run --rm \
    -v "$input_file:/input/${input_file:t}:ro" \
    -v "$output_dir:/output" \
    "$image" \
    --file-path "/input/${input_file:t}" \
    --output-path "/output/$input_name.boxes.png"
}
```

Reload the shell configuration and run it:

```zsh
source ~/.zshrc
pdf-to-boxes "./document.pdf"
```

By default, the PNG is written beside the input PDF as `document.boxes.png`. To use a separate output directory or image version, set these variables before calling the function:

```zsh
PDF_TO_BOXES_OUTPUT_DIR="$HOME/pdf-results"
PDF_TO_BOXES_IMAGE="ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0"
pdf-to-boxes "$HOME/Documents/My PDF.pdf"
```

The helper requires exactly one existing file, checks the Docker CLI and daemon, and returns a non-zero exit code on failure. It mounts the PDF read-only and never removes or writes to the source PDF. If the output file already exists, the CLI's normal overwrite protection applies.

## Build and run with Docker Compose

To build the image from source:

```zsh
docker compose build
```

Place a PDF at `input/document.pdf`, then run:

```zsh
mkdir -p input output
docker compose run --rm pdf-to-boxes \
  --file-path /input/document.pdf \
  --output-path /output/document.boxes.png \
  --resolution 150 \
  --page-index 0
```

The page index is zero-based. Host input and output directories can be changed with `PDF_TO_BOXES_INPUT_DIR` and `PDF_TO_BOXES_OUTPUT_DIR`.

To see all CLI options:

```zsh
docker compose run --rm pdf-to-boxes --help
```

## Tests

Run the Docker integration test and Zsh helper unit tests used by CI:

```zsh
./scripts/test-docker.sh
./scripts/test-zsh-helper.sh
```

The Docker test builds the image, processes the committed PDF fixture (including a path containing spaces), checks that the output is a non-empty PNG, verifies the input SHA-256 is unchanged, and confirms a missing input fails without creating output. The Zsh tests use a mock Docker executable to cover missing arguments, missing files, missing Docker CLI, unavailable daemon, quoting, mount flags, and output path handling without requiring a running Docker daemon.

## Troubleshooting

- **Docker daemon is unavailable:** Start Docker Desktop, then retry.
- **Compose command is unavailable:** Install the Docker Compose v2 plugin.
- **Input file not found:** Confirm the host file exists and the container path points under `/input`.
- **Cannot write output:** Confirm the output directory exists and is writable.
- **PDF processing fails:** Confirm that the PDF is readable. FontForge-based metrics are used when supported embedded fonts can be extracted; otherwise the tool falls back to PDF character bounding boxes.
