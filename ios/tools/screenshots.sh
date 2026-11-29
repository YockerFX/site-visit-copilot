#!/usr/bin/env bash
# Captures every phone screen in the booted iOS Simulator using the DEBUG-only
# `-uiScreen <name>` launch argument. Run from the repo root: ./ios/tools/screenshots.sh
set -euo pipefail

BUNDLE="${BUNDLE_ID:-com.reonic.sitevisit.dev}"
OUT="${OUT:-$HOME/Downloads/ios-shots}"
SCREENS=(signin home schedule object step camera photoreview review forcepass submitted settings)

mkdir -p "$OUT"

./ios/cli run --engine direct

xcrun simctl status_bar booted override --time 9:41 --batteryLevel 100 --cellularBars 4 || true

i=1
for name in "${SCREENS[@]}"; do
  num=$(printf '%02d' "$i")
  xcrun simctl terminate booted "$BUNDLE" || true
  xcrun simctl launch booted "$BUNDLE" -uiScreen "$name"
  sleep 3
  xcrun simctl io booted screenshot "$OUT/$num-$name.png"
  i=$((i + 1))
done

xcrun simctl terminate booted "$BUNDLE" || true
echo "Screenshots in $OUT:"
ls -1 "$OUT"/*.png
