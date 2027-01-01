#!/bin/bash
#
# R36S Synth launcher for dArkOS / ArkOS handhelds.
# Goes in <games partition>/ports/, with the app in ports/r36s-synth/.
#
HERE="$(cd "$(dirname "$0")" && pwd)"
for APP_DIR in "$HERE/r36s-synth" "$HERE" /roms/ports/r36s-synth /roms2/ports/r36s-synth; do
  [ -f "$APP_DIR/synth.py" ] && break
done

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$UID}"
if [ -f /opt/inttools/gamecontrollerdb.txt ]; then
  export SDL_GAMECONTROLLERCONFIG_FILE=/opt/inttools/gamecontrollerdb.txt
fi

# Anything that goes wrong ends up in log.txt, readable from a PC.
# In braces, so that bash has read it all: an update may replace this file meanwhile.
{
  LOG="$APP_DIR/log.txt"
  { : > "$LOG"; } 2> /dev/null || LOG=/dev/null
  python3 -u -B "$APP_DIR/synth.py" > "$LOG" 2>&1
  RET=$?
  printf "\033c" 2> /dev/null > /dev/tty1
  exit $RET
}
