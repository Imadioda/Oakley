#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p Oakley.app/Contents/MacOS
cp desktop/Info.plist Oakley.app/Contents/Info.plist
plutil -lint Oakley.app/Contents/Info.plist
MACOSX_DEPLOYMENT_TARGET=12.0 xcrun swiftc desktop/App.swift -framework AppKit -framework WebKit -o Oakley.app/Contents/MacOS/Oakley
# Retirer l’ancienne icône sur les installations existantes.
rm -f Oakley.app/Contents/Resources/Oakley.icns
codesign --force --sign - Oakley.app
codesign --verify Oakley.app
