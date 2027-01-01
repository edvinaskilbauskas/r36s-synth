#!/usr/bin/env bash
# Runs install.sh, or install.ps1 with "pwsh" or "powershell" as second argument,
# against a folder that looks like the console's games partition.
# Usage: tests/test_install.sh ZIP [pwsh|powershell]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ZIP="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
PS="${2:-}"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK:?}"' EXIT
CARD="$WORK/my card"        # with a space, on purpose
APP="$CARD/ports/r36s-synth"

native() { if command -v cygpath > /dev/null; then cygpath -w "$1"; else printf '%s\n' "$1"; fi; }
run() {                     # card install|remove [zip]
  if [ -n "$PS" ]; then
    if [ "$2" = remove ]; then "$PS" -NoProfile -ExecutionPolicy Bypass -File "$(native "$ROOT/install.ps1")" -Card "$(native "$1")" -Uninstall -Yes
    else "$PS" -NoProfile -ExecutionPolicy Bypass -File "$(native "$ROOT/install.ps1")" -Card "$(native "$1")" -Zip "$(native "$3")" -Yes; fi
  elif [ "$2" = remove ]; then bash "$ROOT/install.sh" "$1" --uninstall --yes
  else bash "$ROOT/install.sh" "$1" --zip "$3" --yes; fi
}
check() {                   # name command...
  local name="$1"; shift
  if "$@"; then echo "  ok    $name"; else echo "  FAIL  $name"; exit 1; fi
}
refuses() {                 # name expected-words run-arguments...
  local name="$1" words="$2"; shift 2
  if run "$@" > "$WORK/out" 2>&1 || ! tr -s '\r\n ' '   ' < "$WORK/out" | grep -q "$words"; then
    cat "$WORK/out"; echo "  FAIL  $name"; exit 1
  fi
  echo "  ok    $name"
}
gone() { local f; for f in "$@"; do [ ! -e "$f" ] || return 1; done; }
unix_file() { [ "$(head -c 3 "$1")" = "#!/" ] && ! grep -q $'\r' "$1"; }

mkdir -p "$CARD"/{ports/othergame,tools,gb,nes,snes,bios} "$WORK/not a card/ports"
echo save > "$CARD/gb/game.sav"
echo other > "$CARD/ports/othergame/data"

refuses "refuses a folder that is not the card" "does not look" "$WORK/not a card" install "$ZIP"
refuses "refuses to remove what is not there" "not installed" "$CARD" remove
echo junk > "$WORK/junk.zip"
refuses "refuses a broken zip" "not a working zip" "$CARD" install "$WORK/junk.zip"
check "nothing was left behind" gone "$APP"

run "$CARD" install "$ZIP"
for f in "R36S Synth.sh" r36s-synth/{synth.py,VERSION,engine-aarch64,presets.json,fonts/DejaVuSans.ttf}; do
  check "installed $f" test -s "$CARD/ports/$f"
done
check "the launcher has Unix line ends" unix_file "$CARD/ports/R36S Synth.sh"

echo mine > "$APP/my-presets.json"
echo damaged > "$APP/synth.py"
run "$CARD" install "$ZIP" > /dev/null
check "installing again repairs files" grep -q import "$APP/synth.py"
check "own presets are kept" grep -q mine "$APP/my-presets.json"
run "$CARD" remove
check "removed" gone "$APP" "$CARD/ports/R36S Synth.sh"

if [ -z "$PS" ]; then       # over SSH, with a stand-in that runs the command here
  mkdir "$WORK/bin"
  cat > "$WORK/bin/ssh" <<'S'
#!/usr/bin/env bash
while [ $# -gt 0 ]; do case "$1" in -o|-O) [ "$1" = -O ] && exit 0; shift 2 ;; *) break ;; esac; done
[ "$1" = ark@console ] || exit 255
shift
exec bash -c "$*"
S
  chmod +x "$WORK/bin/ssh"
  export ROMS="$CARD"
  PATH="$WORK/bin:$PATH" bash "$ROOT/install.sh" --ssh console --zip "$ZIP" --yes
  check "installed over SSH" cmp "$ROOT/VERSION" "$APP/VERSION"
  check "the download does not stay on the console" gone /tmp/r36s-synth.zip
  # shellcheck disable=SC2016     # $0 is for the inner shell
  check "the script works from a pipe too" env PATH="$WORK/bin:$PATH" bash -c 'bash -s -- --ssh ark@console --uninstall --yes < "$0"' "$ROOT/install.sh"
  check "removed over SSH" gone "$APP"
  if PATH="$WORK/bin:$PATH" bash "$ROOT/install.sh" --ssh ark@nowhere --zip "$ZIP" --yes > "$WORK/out" 2>&1; then exit 1; fi
  check "says so if the console cannot be reached" grep -q "cannot reach" "$WORK/out"
fi
check "games and other ports are untouched" cmp <(cat "$CARD/gb/game.sav" "$CARD/ports/othergame/data") <(printf 'save\nother\n')
echo; echo "all checks passed"
