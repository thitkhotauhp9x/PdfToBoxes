#!/usr/bin/env bash
set -Eeuo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
helper="$repo_root/scripts/pdf-to-boxes.zsh"
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/pdf-to-boxes-zsh.XXXXXX")"
trap 'rm -rf -- "$tmp_dir"' EXIT

if ! command -v zsh >/dev/null 2>&1; then
  printf 'Zsh is required (install it with: brew install zsh).\n' >&2
  exit 127
fi

mkdir -p "$tmp_dir/mock-bin" "$tmp_dir/input folder" "$tmp_dir/output folder"
input_file="$tmp_dir/input folder/My PDF.pdf"
: > "$input_file"

cat > "$tmp_dir/mock-bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' "$*" >> "$MOCK_DOCKER_LOG"
if [[ "${1:-}" == "info" ]]; then
  [[ "${MOCK_DOCKER_DAEMON:-up}" == "up" ]]
  exit
fi
if [[ "${1:-}" == "run" ]]; then
  printf '\211PNG\r\n\032\n' > "$MOCK_DOCKER_OUTPUT"
fi
MOCK
chmod +x "$tmp_dir/mock-bin/docker"

export MOCK_DOCKER_LOG="$tmp_dir/docker.log"
export MOCK_DOCKER_OUTPUT="$tmp_dir/output folder/My PDF.boxes.png"
export PDF_TO_BOXES_OUTPUT_DIR="$tmp_dir/output folder"
export PDF_TO_BOXES_IMAGE="example.invalid/pdftoboxes:test"

printf '\n== Zsh helper: missing argument ==\n'
if zsh -c 'source "$1"; pdf-to-boxes' _ "$helper"; then
  echo "Expected missing-argument failure." >&2
  exit 1
fi

printf '\n== Zsh helper: missing input ==\n'
if zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$tmp_dir/missing.pdf"; then
  echo "Expected missing-file failure." >&2
  exit 1
fi

printf '\n== Zsh helper: missing Docker CLI ==\n'
if env PATH="/usr/bin:/bin" zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file" 2>/dev/null; then
  echo "Expected missing-Docker failure." >&2
  exit 1
else
  status=$?
  [[ "$status" -eq 127 ]]
fi

printf '\n== Zsh helper: unavailable daemon ==\n'
: > "$MOCK_DOCKER_LOG"
if env PATH="$tmp_dir/mock-bin:/usr/bin:/bin" MOCK_DOCKER_DAEMON=down zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file"; then
  echo "Expected daemon failure." >&2
  exit 1
else
  status=$?
  [[ "$status" -eq 125 ]]
fi

printf '\n== Zsh helper: path with spaces and read-only mount ==\n'
: > "$MOCK_DOCKER_LOG"
env PATH="$tmp_dir/mock-bin:/usr/bin:/bin" zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file"
test -s "$MOCK_DOCKER_OUTPUT"
grep -F -- "$input_file:/input/My PDF.pdf:ro" "$MOCK_DOCKER_LOG" >/dev/null
grep -F -- "$tmp_dir/output folder:/output" "$MOCK_DOCKER_LOG" >/dev/null
grep -F -- "/output/My PDF.boxes.png" "$MOCK_DOCKER_LOG" >/dev/null
test -f "$input_file"

printf '\nZsh helper tests: PASS\n'
