#!/bin/bash
# Makes dist/r36s-synth.zip and its checksum: what goes on the games partition.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f app/engine-aarch64 ] || { echo "app/engine-aarch64 is missing: run engine/build.sh first" >&2; exit 1; }
mkdir -p dist
python3 - dist/r36s-synth.zip <<'PY'
import glob, sys, zipfile

home = "ports/r36s-synth/"
files = {"ports/R36S Synth.sh": "app/R36S Synth.sh", home + "LICENSE": "LICENSE", home + "VERSION": "VERSION"}
for path in glob.glob("app/*.py") + glob.glob("app/fonts/*") + ["app/presets.json", "app/engine-aarch64"]:
    files[home + path[4:]] = path
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for name in sorted(files):              # same input, same zip
        info = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
        info.external_attr = (0o100755 if name.endswith(".sh") or "/engine-" in name else 0o100644) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        with open(files[name], "rb") as fh:
            z.writestr(info, fh.read())
    print("%d files" % len(files))
PY
(cd dist && sha256sum r36s-synth.zip | tee r36s-synth.zip.sha256)
