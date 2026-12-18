#!/bin/bash
# Temporary: renders the Lab v2 concept with real headshots. Removed after use.
set -e
cd "$(dirname "$0")"
C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
for spec in start:1440:1000 board:1440:1191 chart:1440:1173 phone:980:960; do
  IFS=: read s w h <<< "$spec"
  "$C" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 \
    --virtual-time-budget=8000 --window-size=$w,$h \
    --screenshot="$PWD/v2-$s.png" "file://$PWD/lab-v2.html?s=$s"
done
ls -la v2-*.png
