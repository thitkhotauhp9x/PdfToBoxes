#!/usr/bin/env bash
set -Eeuo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
helper="$repo_root/scripts/pdf-to-boxes.zsh"
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/pdf-to-boxes-zsh.XXXXXX")"
trap 'rm -rf -- "$tmp_dir"' EXIT
command -v zsh >/dev/null 2>&1 || { printf 'Zsh is required.\n' >&2; exit 127; }
# Keep the README copy/paste helper identical to the tested source file.
python3 - "$repo_root/README.md" "$helper" <<'PY'
from pathlib import Path
import sys
readme = Path(sys.argv[1]).read_text(encoding="utf-8")
source = Path(sys.argv[2]).read_text(encoding="utf-8").rstrip()
section = readme.split("Add this function to `~/.zshrc`:", 1)[1]
start = section.index("```zsh") + len("```zsh")
end = section.index("```", start)
if section[start:end].strip() != source:
    raise SystemExit("README Zsh helper differs from scripts/pdf-to-boxes.zsh")
print("README/helper consistency: PASS")
PY

mkdir -p "$tmp_dir/mock-bin" "$tmp_dir/input folder"
input_file="$tmp_dir/input folder/My PDF.pdf"
: > "$input_file"
cat > "$tmp_dir/mock-bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' "$@" >> "$MOCK_DOCKER_LOG"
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
sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d ' ' -f 1
  else shasum -a 256 "$1" | cut -d ' ' -f 1; fi
}
if zsh -c 'source "$1"; pdf-to-boxes' _ "$helper"; then echo "Expected missing-argument failure." >&2; exit 1; fi
if zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$tmp_dir/missing.pdf"; then echo "Expected missing-file failure." >&2; exit 1; fi
zsh_bin="$(command -v zsh)"
if env PATH="$tmp_dir/no-docker-bin" "$zsh_bin" -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file" 2>/dev/null; then
  echo "Expected missing-Docker failure." >&2; exit 1
else status=$?; [[ "$status" -eq 127 ]]; fi
: > "$MOCK_DOCKER_LOG"
if env PATH="$tmp_dir/mock-bin:/usr/bin:/bin" MOCK_DOCKER_DAEMON=down zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file"; then
  echo "Expected daemon failure." >&2; exit 1
else status=$?; [[ "$status" -eq 125 ]]; fi
: > "$MOCK_DOCKER_LOG"
before="$(sha256_file "$input_file")"
env PATH="$tmp_dir/mock-bin:/usr/bin:/bin" zsh -c 'source "$1"; pdf-to-boxes "$2"' _ "$helper" "$input_file"
after="$(sha256_file "$input_file")"
test "$before" = "$after"
test -s "$MOCK_DOCKER_OUTPUT"
grep -Fx -- "-v" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "$input_file:/input/My PDF.pdf:ro" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "$tmp_dir/output folder:/output" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "example.invalid/pdftoboxes:test" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "--file-path" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "/input/My PDF.pdf" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "--output-path" "$MOCK_DOCKER_LOG" >/dev/null
grep -Fx -- "/output/My PDF.boxes.png" "$MOCK_DOCKER_LOG" >/dev/null
printf '\nZsh helper tests: PASS\n'
