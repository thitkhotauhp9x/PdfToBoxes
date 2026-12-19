#!/usr/bin/env bash
set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

for command_name in docker; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    printf 'Required command not found: %s\n' "$command_name" >&2
    exit 127
  fi
done
if ! docker compose version >/dev/null 2>&1; then
  printf 'Docker Compose plugin is required.\n' >&2
  exit 127
fi

output_dir="$(mktemp -d "${TMPDIR:-/tmp}/pdf-to-boxes-docker.XXXXXX")"
cleanup() {
  rm -rf -- "$output_dir"
}
trap cleanup EXIT

export PDF_TO_BOXES_INPUT_DIR="$repo_root/tests/fixtures"
export PDF_TO_BOXES_OUTPUT_DIR="$output_dir"

printf '\n== Validate Compose configuration ==\n'
docker compose config --quiet

printf '\n== Build image ==\n'
docker compose build

printf '\n== Verify Python package import ==\n'
docker run --rm --entrypoint python pdf-to-boxes:local -c \
  'import pdf_to_boxes; print("Package import: OK")'

printf '\n== Verify MuPDF ==\n'
docker run --rm --entrypoint mutool pdf-to-boxes:local -v

printf '\n== Verify FontForge executable ==\n'
docker run --rm --entrypoint sh pdf-to-boxes:local -c \
  'command -v fontforge >/dev/null && echo "FontForge executable: OK"'

printf '\n== Verify CLI help ==\n'
docker compose run --rm pdf-to-boxes --help >/dev/null

printf '\n== Run PDF end-to-end test ==\n'
input_file="$PDF_TO_BOXES_INPUT_DIR/smoke.pdf"
sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}
input_hash_before="$(sha256_file "$input_file")"
docker compose run --rm pdf-to-boxes \
  --file-path /input/smoke.pdf \
  --output-path /output/smoke.boxes.png

test -s "$output_dir/smoke.boxes.png"
output_mime="$(file -b --mime-type "$output_dir/smoke.boxes.png")"
test "$output_mime" = "image/png"
input_hash_after="$(sha256_file "$input_file")"
test "$input_hash_before" = "$input_hash_after"

printf '\n== Verify invalid input fails safely ==\n'
if docker compose run --rm pdf-to-boxes \
  --file-path /input/does-not-exist.pdf \
  --output-path /output/should-not-exist.png; then
  printf 'Expected invalid input to fail, but the command succeeded.\n' >&2
  exit 1
fi
test ! -e "$output_dir/should-not-exist.png"

printf '\nDocker integration tests: PASS\n'
