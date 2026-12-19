#!/usr/bin/env bash
set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

if ! command -v docker >/dev/null 2>&1; then
  printf 'Required command not found: docker\n' >&2
  exit 127
fi
if ! docker compose version >/dev/null 2>&1; then
  printf 'Docker Compose plugin is required.\n' >&2
  exit 127
fi

output_dir="$(mktemp -d "${TMPDIR:-/tmp}/pdf-to-boxes-docker.XXXXXX")"
trap 'rm -rf -- "$output_dir"' EXIT

export PDF_TO_BOXES_INPUT_DIR="$repo_root/tests/fixtures"
export PDF_TO_BOXES_OUTPUT_DIR="$output_dir"

printf '\n== Validate Compose configuration ==\n'
docker compose config --quiet

printf '\n== Build image ==\n'
docker compose build

printf '\n== Verify runtime dependencies and CLI ==\n'
docker run --rm --entrypoint python pdf-to-boxes:local -c 'import pdf_to_boxes; print("Package import: OK")'
docker run --rm --entrypoint mutool pdf-to-boxes:local -v
docker run --rm --entrypoint sh pdf-to-boxes:local -c 'command -v fontforge >/dev/null && echo "FontForge executable: OK"'
docker compose run --rm pdf-to-boxes --help >/dev/null

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}

run_fixture() {
  local host_input="$1"
  local container_input="$2"
  local host_output="$3"
  local container_output="$4"
  local before after
  before="$(sha256_file "$host_input")"
  docker compose run --rm pdf-to-boxes --file-path "$container_input" --output-path "$container_output"
  test -s "$host_output"
  test "$(file -b --mime-type "$host_output")" = "image/png"
  after="$(sha256_file "$host_input")"
  test "$before" = "$after"
}

printf '\n== Run PDF fixture ==\n'
run_fixture "$repo_root/tests/fixtures/smoke.pdf" "/input/smoke.pdf" "$output_dir/smoke.boxes.png" "/output/smoke.boxes.png"

printf '\n== Run PDF fixture from path containing spaces ==\n'
mkdir -p "$output_dir/input folder"
cp "$repo_root/tests/fixtures/smoke.pdf" "$output_dir/input folder/My PDF.pdf"
export PDF_TO_BOXES_INPUT_DIR="$output_dir/input folder"
run_fixture "$PDF_TO_BOXES_INPUT_DIR/My PDF.pdf" "/input/My PDF.pdf" "$output_dir/My PDF.boxes.png" "/output/My PDF.boxes.png"

printf '\n== Verify invalid input fails safely ==\n'
if docker compose run --rm pdf-to-boxes --file-path /input/does-not-exist.pdf --output-path /output/should-not-exist.png; then
  printf 'Expected invalid input to fail, but the command succeeded.\n' >&2
  exit 1
fi
test ! -e "$output_dir/should-not-exist.png"

printf '\n== Pull and smoke-test published GHCR image ==\n'
published_image="${PDF_TO_BOXES_PUBLISHED_IMAGE:-ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0}"
ghcr_output_dir="$output_dir/ghcr"
mkdir -p "$ghcr_output_dir"
docker pull "$published_image"
ghcr_input="$repo_root/tests/fixtures/smoke.pdf"
ghcr_before="$(sha256_file "$ghcr_input")"
docker run --rm \
  -v "$repo_root/tests/fixtures:/input:ro" \
  -v "$ghcr_output_dir:/output" \
  "$published_image" \
  --file-path /input/smoke.pdf \
  --output-path /output/smoke.boxes.png
test -s "$ghcr_output_dir/smoke.boxes.png"
test "$(file -b --mime-type "$ghcr_output_dir/smoke.boxes.png")" = "image/png"
test "$ghcr_before" = "$(sha256_file "$ghcr_input")"
printf '\nDocker integration tests: PASS\n'
