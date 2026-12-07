#!/bin/bash
# Builds ~/Applications/WCE Jobs.app from wce-jobs.c (see its header). Rebuilding changes the
# signature: open the app once by hand afterwards and click Allow again.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"; APP="$HOME/Applications/WCE Jobs.app"
mkdir -p "$APP/Contents/MacOS"
clang -O2 -Wall -Werror -o "$APP/Contents/MacOS/wce-jobs" "$D/wce-jobs.c"
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.wcehoops.jobs</string>
  <key>CFBundleName</key><string>WCE Jobs</string>
  <key>CFBundleDisplayName</key><string>WCE Jobs</string>
  <key>CFBundleExecutable</key><string>wce-jobs</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSUIElement</key><true/>
  <key>NSRemovableVolumesUsageDescription</key><string>WCE Jobs runs the five WCE data jobs whose folders live on the WCE SSD.</string>
</dict></plist>
PL
codesign --force --sign - --identifier com.wcehoops.jobs "$APP"
codesign --verify --verbose=1 "$APP"
