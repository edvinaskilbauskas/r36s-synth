#!/usr/bin/env bash
#
# Installs R36S Synth. Linux, macOS, or on the console itself.
#
#   install.sh --ssh ark@ADDRESS     over Wi-Fi, onto a console that is running
#   install.sh                       onto the console's memory card in this computer
#   install.sh /path/to/EASYROMS     the same, naming the games partition
#   install.sh --uninstall           remove it again (also with --ssh)
#   install.sh --zip FILE            use a zip you already have
#   install.sh --yes                 do not ask
#
# It only touches ports/r36s-synth and "ports/R36S Synth.sh". Running it again updates
# or repairs; your own presets and settings are kept.
#
# Everything is in functions and main runs last, so a download that breaks off
# half way does nothing. Works with the old bash 3.2 of macOS.
#
set -euo pipefail

REPO="edvinaskilbauskas/r36s-synth"
WORK=""

say() { printf '%s\n' "$*"; }
die() { printf '\nError: %s\n' "$*" >&2; exit 1; }

ask() {     # question -> 0 for yes. Reads the terminal even when piped from curl.
  local answer=""
  [ "$YES" = 1 ] && return 0
  if ! { exec 3< /dev/tty; } 2> /dev/null; then die "nobody to ask: add --yes to go ahead"; fi
  printf '%s [y/N] ' "$1"
  read -r answer <&3 || true
  exec 3<&-
  case "$answer" in [yY]|[yY][eE][sS]) return 0 ;; *) return 1 ;; esac
}

is_games() {    # does this folder look like the console's games partition?
  local n=0 d
  [ -d "$1/ports" ] || return 1
  for d in gb gba gbc nes snes psx bios megadrive n64 tools; do
    if [ -d "$1/$d" ]; then n=$((n + 1)); fi
  done
  [ "$n" -ge 3 ]
}

mount_card() {      # Linux: the card may be plugged in but not opened yet
  command -v lsblk > /dev/null && command -v udisksctl > /dev/null || return 0
  lsblk -rpno NAME,LABEL,MOUNTPOINT 2> /dev/null | while read -r dev label where; do
    if [ "$label" = EASYROMS ] && [ -z "$where" ]; then
      udisksctl mount -b "$dev" > /dev/null 2>&1 || true
    fi
  done
}

pick_card() {
  local d found="" count=0
  if is_games "${ROMS:-/roms}"; then CARD="${ROMS:-/roms}"; return; fi      # this is the console
  if [ "$(uname -s)" = Linux ]; then mount_card; fi
  for d in /Volumes/* "/run/media/${USER:-}"/* "/media/${USER:-}"/* /mnt/*; do
    if is_games "$d"; then found="$found  $d
"; CARD="$d"; count=$((count + 1)); fi
  done
  [ "$count" != 0 ] || die "no games partition found.

  Put the console's card in this computer and open the drive called EASYROMS, then run this
  again, or name the folder yourself:  install.sh /path/to/EASYROMS
  Is the console on and on your Wi-Fi?  install.sh --ssh ark@ADDRESS"
  [ "$count" = 1 ] || die "more than one games partition found. Name the one to use:

$found"
}

checksum() {
  if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1
}

download() {        # sets ZIP, unless there is one
  local url="https://github.com/$REPO/releases/latest/download/r36s-synth.zip" want
  if [ -n "$ZIP" ]; then [ -f "$ZIP" ] || die "no such file: $ZIP"; return; fi
  command -v curl > /dev/null || die "curl is missing"
  say "Downloading the latest release..."
  ZIP="$WORK/r36s-synth.zip"
  curl -fL --progress-bar "$url" -o "$ZIP" || die "the download failed. Check your connection and try again."
  want="$(curl -fsSL "$url.sha256" | cut -d ' ' -f 1)" || die "could not download the checksum"
  [ "${want:-none}" = "$(checksum "$ZIP")" ] || die "the download is damaged (checksum differs). Try again."
}

version() { if [ -f "$1/ports/r36s-synth/VERSION" ]; then cat "$1/ports/r36s-synth/VERSION"; else echo none; fi; }

uninstall() {
  [ -d "$CARD/ports/r36s-synth" ] || [ -f "$CARD/ports/R36S Synth.sh" ] || die "the synth is not installed on $CARD"
  ask "Remove the synth, with your own presets, from $CARD?" || { say "Nothing changed."; exit 0; }
  rm -rf "${CARD:?}/ports/r36s-synth"
  rm -f "${CARD:?}/ports/R36S Synth.sh"
  sync
  say "Removed."
}

install() {
  local list
  [ -w "$CARD/ports" ] || die "$CARD cannot be written to. Check the lock switch on the card adapter."
  download
  if command -v unzip > /dev/null; then unzip -q "$ZIP" -d "$WORK/files" 2> /dev/null || die "$ZIP is not a working zip file"
  else python3 -m zipfile -e "$ZIP" "$WORK/files" 2> /dev/null || die "$ZIP is not a working zip file"; fi
  [ -f "$WORK/files/ports/r36s-synth/synth.py" ] || die "$ZIP is not a release of this synth"
  say ""
  say "  To:         $CARD"
  say "  Installed:  $(version "$CARD")"
  say "  New:        $(version "$WORK/files")"
  say ""
  ask "Install?" || { say "Nothing changed."; exit 0; }
  list="$(cd "$WORK/files" && find . -type f)"
  printf '%s\n' "$list" | while IFS= read -r f; do
    mkdir -p "$CARD/$(dirname "$f")"
    # Written next to it first, so that a synth that is running keeps its files.
    cat "$WORK/files/$f" > "$CARD/$f.new"
    case "$f" in *.sh|*/engine-*) chmod 755 "$CARD/$f.new" 2> /dev/null || true ;; esac
    mv -f "$CARD/$f.new" "$CARD/$f"
    cmp -s "$WORK/files/$f" "$CARD/$f" || exit 1
  done || die "the files were not stored correctly. Is the card full, or failing?"
  sync
  say "Done. Version $(version "$CARD") is installed, and every file was checked."
  say ""
  say "  Open:  Ports > R36S Synth"
  say "  Not in the list yet? Restart the console once."
}

over_ssh() {        # runs these same functions on the console
  local socket="$WORK/ssh" more="--yes" there="" worked=1
  command -v ssh > /dev/null || die "ssh is missing"
  if [ "$REMOVE" = 1 ]; then
    ask "Remove the synth, with your own presets, from $HOST?" || { say "Nothing changed."; exit 0; }
    more="$more --uninstall"
  else
    download
    ask "Install onto $HOST?" || { say "Nothing changed."; exit 0; }
  fi
  # One connection for all of it, so that a password is asked for only once.
  ssh -o ControlMaster=yes -o ControlPath="$socket" -o ControlPersist=60 -o ConnectTimeout=10 "$HOST" true < /dev/null ||
    die "cannot reach $HOST.

  On the console: Options > Wifi to connect, then Options > Enable Remote Services.
  The address is shown there too. The user is usually ark, with the password ark."
  if [ "$REMOVE" != 1 ]; then
    there="/tmp/r36s-synth.zip"
    ssh -o ControlPath="$socket" "$HOST" "cat > $there" < "$ZIP" || die "copying failed"
    more="$more --zip $there"
  fi
  {
    say "set -euo pipefail; WORK=''; REPO='$REPO'"
    declare -f
    say "main $more"
  } | ssh -o ControlPath="$socket" "$HOST" bash || worked=0
  if [ -n "$there" ]; then ssh -o ControlPath="$socket" "$HOST" "rm -f /tmp/r36s-synth.zip" < /dev/null || true; fi
  [ "$worked" = 1 ] || die "it did not work on the console, see above"
  ssh -o ControlPath="$socket" -O exit "$HOST" 2> /dev/null || true
}

usage() { sed -n '3,15s/^# \{0,1\}//p' "$0" 2> /dev/null || say "See https://github.com/$REPO"; }

main() {
  CARD="" ZIP="" HOST="" YES=0 REMOVE=0
  while [ $# -gt 0 ]; do
    case "$1" in
      -h|--help) usage; exit 0 ;;
      -y|--yes) YES=1 ;;
      --uninstall) REMOVE=1 ;;
      --zip) [ $# -gt 1 ] || die "--zip needs a file"; ZIP="$2"; shift ;;
      --ssh) [ $# -gt 1 ] || die "--ssh needs an address, like ark@192.168.1.50"; HOST="$2"; shift ;;
      -*) die "unknown option: $1 (try --help)" ;;
      *) CARD="${1%/}" ;;
    esac
    shift
  done
  WORK="$(mktemp -d)"
  trap 'rm -rf "${WORK:?}"' EXIT
  if [ -n "$HOST" ]; then
    case "$HOST" in -*) die "that is not an address: $HOST" ;; *@*) ;; *) HOST="ark@$HOST" ;; esac
    over_ssh
    return
  fi
  if [ -z "$CARD" ]; then pick_card
  elif ! is_games "$CARD"; then
    die "$CARD does not look like the console's games partition (it should have 'ports', 'gb', 'nes'... in it)"
  fi
  if [ "$REMOVE" = 1 ]; then uninstall; else install; fi
}

main "$@"
