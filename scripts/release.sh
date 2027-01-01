#!/bin/bash
# Publishes dist/ as the version in VERSION. Consoles then offer it as an update.
# GitHub runs this once a new version on main passed all tests: see .github/workflows/build.yml.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="$(cat VERSION)"
NOTES="$(awk -v v="## $VERSION" '$0 == v { on = 1; next } /^## / { on = 0 } on' CHANGELOG.md)"
[ -n "$NOTES" ] || { echo "CHANGELOG.md says nothing about $VERSION" >&2; exit 1; }
(cd dist && sha256sum -c r36s-synth.zip.sha256)
gh release create "v$VERSION" --target "$(git rev-parse HEAD)" --title "v$VERSION" --latest --notes "$NOTES" \
  dist/r36s-synth.zip dist/r36s-synth.zip.sha256 install.sh install.ps1 install.bat tools/midi-bridge.py
