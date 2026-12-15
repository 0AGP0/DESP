#!/usr/bin/env bash
# Create project-local esptool 5.3.1 (does not modify ~/.platformio).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGET="$ROOT/tools/esptool-5.3.1"
python3 -m venv "$TARGET"
"$TARGET/bin/pip" install -U pip
"$TARGET/bin/pip" install 'esptool==5.3.1'
"$TARGET/bin/esptool" version
echo "OK: $TARGET"
