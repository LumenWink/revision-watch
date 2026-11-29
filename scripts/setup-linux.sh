#!/usr/bin/env bash
# Install pinned third-party dependencies. Never required during offline inference.
set -euo pipefail
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || {
  printf 'The verified dependency package targets Linux x86_64.\n' >&2; exit 2;
}
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
offline=0
if [[ "${1:-}" == --offline ]]; then
  offline=1
  shift
fi
if (( $# > 1 )) || [[ "${1:-}" == --* ]]; then
  printf 'Usage: %s [--offline] [DEPENDENCY_DIR]\n' "$0" >&2
  exit 2
fi
for required in sha256sum unzip; do
  command -v "$required" >/dev/null || { printf 'Required local tool is missing: %s\n' "$required" >&2; exit 2; }
done
if (( ! offline )); then
  command -v curl >/dev/null || { printf 'The requested network setup requires curl.\n' >&2; exit 2; }
fi
dest="${1:-$base/run/deps}"
mkdir -p -- "$dest"
dest="$(cd -- "$dest" && pwd -P)"
work="$(mktemp -d "$dest/.setup.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT

fetch() {
  local file="$1" url="$2" digest="$3"
  if [[ -f "$dest/$file" ]] && (cd "$dest"; printf '%s  %s\n' "$digest" "$file" | sha256sum -c --status); then
    printf 'Verified existing %s\n' "$file"
    return
  fi
  if (( offline )); then
    printf 'Offline setup cannot use %s: missing or checksum mismatch in %s\n' "$file" "$dest" >&2
    exit 3
  fi
  printf 'Downloading %s\n' "$file"
  curl -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 690 \
    --output "$work/$file" "$url"
  (cd "$work"; printf '%s  %s\n' "$digest" "$file" | sha256sum -c)
  mv -f -- "$work/$file" "$dest/$file"
}

fetch runtime.zip \
  'https://github.com/ggml-org/llama.cpp/releases/download/b7214/llama-b7214-bin-ubuntu-x64.zip' \
  'b44eabf4a5a14826567fd863f77298869a7bc3c0d2a4e3c97d5867ddb4873154'
fetch model.gguf \
  'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/6dd44a1/qwen2.5-0.5b-instruct-q4_k_m.gguf' \
  '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'
unzip -qo "$dest/runtime.zip" -d "$dest/runtime"
test -x "$dest/runtime/build/bin/llama-cli"
printf 'Ready: %s\n' "$dest"
