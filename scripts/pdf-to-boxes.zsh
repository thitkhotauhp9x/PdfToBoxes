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
  local input_dir="${input_file:h}"
  local input_name="${input_file:t:r}"
  local output_dir="${PDF_TO_BOXES_OUTPUT_DIR:-$input_dir}"
  local image="${PDF_TO_BOXES_IMAGE:-ghcr.io/thitkhotauhp9x/pdftoboxes:v0.1.0}"
  local output_file="$output_dir/$input_name.boxes.png"

  if ! mkdir -p "$output_dir"; then
    print -u2 "pdf-to-boxes: cannot create output directory: $output_dir"
    return 1
  fi

  docker run --rm \
    -v "$input_file:/input/${input_file:t}:ro" \
    -v "$output_dir:/output" \
    "$image" \
    --file-path "/input/${input_file:t}" \
    --output-path "/output/$input_name.boxes.png"
}
