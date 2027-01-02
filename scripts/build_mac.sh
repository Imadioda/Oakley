#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p Oakley.app/Contents/MacOS
cp desktop/Info.plist Oakley.app/Contents/Info.plist
plutil -lint Oakley.app/Contents/Info.plist
MACOSX_DEPLOYMENT_TARGET=12.0 xcrun swiftc desktop/App.swift -framework AppKit -framework WebKit -o Oakley.app/Contents/MacOS/Oakley
# Compile the original transparent artwork into all native Finder/Dock sizes.
resources=Oakley.app/Contents/Resources
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
icons="$tmp/Oakley.iconset"
mkdir -p "$resources" "$icons"
for n in 16 32 128 256 512; do
    sips -z "$n" "$n" desktop/Oakley.png --out "$icons/icon_${n}x${n}.png" >/dev/null
    sips -z "$((2*n))" "$((2*n))" desktop/Oakley.png --out "$icons/icon_${n}x${n}@2x.png" >/dev/null
done
iconfile=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIconFile' desktop/Info.plist)
iconutil -c icns "$icons" -o "$resources/$iconfile"
# Only ship source files needed to bootstrap a fresh private engine.
LC_ALL=C COPYFILE_DISABLE=1 tar -czf "$resources/engine.tar.gz" --exclude='__pycache__' --exclude='*.pyc' --exclude='.DS_Store' \
    .nextflow-version requirements.txt oakley scripts workflows examples/workflows desktop/web desktop/App.swift \
    desktop/Info.plist desktop/Oakley.png 'Install Oakley.command' docs/v5.md docs/v5.1.md
codesign --force --sign - Oakley.app
codesign --verify Oakley.app
touch Oakley.app
