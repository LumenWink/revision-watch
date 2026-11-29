#!/usr/bin/env bash
# Launch the one-user console. Dependency downloads are opt-in via --bootstrap only.
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
deps="$base/run/deps"
mode=plain
binary=
model=
pass=()

show_help() {
  cat <<'EOF'
Usage: ./scripts/start-console-linux.sh [--bootstrap | --bootstrap-offline]
       [--deps-dir PATH] [--workspace PATH] [--port PORT]
       [--binary PATH --model PATH]

Default starts the local console with no downloads. With dependencies missing,
it opens for inspection but does not run the local model. Optional paths are
only usable on the verified Linux x86_64 runtime.

  --bootstrap           Check/install pinned dependencies, then start.
                        GitHub and Hugging Face are contacted only if needed.
  --bootstrap-offline   Check/extract existing runtime.zip and model.gguf from
                        the dependency directory, then start. No download fallback.
  --deps-dir PATH        Override the default repository run/deps directory.
  --workspace PATH       Separate operator state; default run/operator-console.
  --port PORT            Local port, default 0 (choose an available port).
  --binary PATH          Use a previously installed local executable.
  --model PATH           Use a previously installed local model.
EOF
}

while (( $# )); do
  case "$1" in
    -h|--help) show_help; exit 0 ;;
    --bootstrap|--bootstrap-offline)
      [[ "$mode" == plain ]] || { printf 'Choose only one bootstrap mode.\n' >&2; exit 2; }
      mode="$1"
      shift ;;
    --deps-dir|--binary|--model|--workspace|--port)
      (( $# >= 2 )) && [[ -n "$2" && "$2" != --* ]] || { printf 'Missing value for %s\n' "$1" >&2; exit 2; }
      case "$1" in
        --deps-dir) deps="$2" ;;
        --binary) binary="$2" ;;
        --model) model="$2" ;;
        *) pass+=("$1" "$2") ;;
      esac
      shift 2 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; show_help >&2; exit 2 ;;
  esac
done

[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || {
  printf 'Revision Watch console is verified for Linux x86_64 only. No setup was attempted.\n' >&2
  exit 2
}
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
  printf 'Python 3.10 or newer is required. No setup was attempted.\n' >&2
  exit 2
}

if [[ "$mode" != plain ]]; then
  [[ -z "$binary" && -z "$model" ]] || {
    printf 'Bootstrap installs and selects the pinned runtime; do not combine it with --binary or --model.\n' >&2
    exit 2
  }
  if [[ "$mode" == --bootstrap-offline ]]; then
    "$base/scripts/setup-linux.sh" --offline "$deps"
  else
    "$base/scripts/setup-linux.sh" "$deps"
  fi
fi
binary="${binary:-$deps/runtime/build/bin/llama-cli}"
model="${model:-$deps/model.gguf}"
if [[ ! -x "$binary" || ! -f "$model" ]]; then
  printf 'No usable local runtime/model at the selected paths. Opening for inspection only; no downloads will occur.\n' >&2
  printf 'For first install, rerun with --bootstrap (network) or --bootstrap-offline (staged archives).\n' >&2
fi
exec python3 "$base/console_server.py" --binary "$binary" --model "$model" "${pass[@]}"
