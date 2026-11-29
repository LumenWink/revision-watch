#!/usr/bin/env bash
# Launch the one-user local operator console. No outbound calls.
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec python3 "$base/console_server.py" "$@"
