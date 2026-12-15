#!/usr/bin/env bash
# DESP geniş test: host birim testleri + firmware derleme + (opsiyonel) canlı cihaz.
# Kullanım:
#   scripts/full_test.sh             # host + build + canlı cihaz (90 sn)
#   scripts/full_test.sh --no-device # yalnız host + build
#   scripts/full_test.sh --no-build  # build atla (zaten yüklü firmware test edilir)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DEVICE=1
BUILD=1
for a in "$@"; do
  case "$a" in
    --no-device) DEVICE=0 ;;
    --no-build) BUILD=0 ;;
  esac
done

FAIL=0
step() { echo; echo "===== $1 ====="; }

step "1/4 hub birim testleri"
python3 -m unittest discover -s hub -p 'test_*.py' 2>&1 | tail -n 4 || FAIL=1

step "2/4 OLED 180° host testi"
python3 scripts/test_oled_rotate.py 2>&1 | tail -n 4 || FAIL=1

if [ "$BUILD" -eq 1 ]; then
  step "3/4 firmware derleme (esp32c3)"
  /home/AGP/.platformio/penv/bin/pio run -e esp32c3 2>&1 | grep -E "SUCCESS|FAILED|Error|error:" | tail -n 5 || FAIL=1
else
  step "3/4 firmware derleme atlandı (--no-build)"
fi

if [ "$DEVICE" -eq 1 ]; then
  step "4/4 canlı cihaz testi (by-id Espressif)"
  python3 scripts/device_selftest.py --seconds 90
  [ $? -eq 0 ] || FAIL=1
else
  step "4/4 canlı cihaz testi atlandı (--no-device)"
fi

echo
if [ "$FAIL" -eq 0 ]; then
  echo "FULL TEST: GEÇTİ"
else
  echo "FULL TEST: BAŞARISIZ (yukarıdaki FAIL satırlarına bak)"
fi
exit "$FAIL"
