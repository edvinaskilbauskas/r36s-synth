"""Online updates from the project's GitHub releases.

An update happens in two steps, so that pulling the power never leaves a broken app behind.
While the synth runs, stage() downloads the release, checks it and unpacks it into .update/.
At the next start, before anything else is loaded, finish() keeps a copy of the old files in
.previous/ and moves the new ones into place, one by one; if it is interrupted, the next start
carries on. If the new version then does not get as far as proven(), the start after that goes
back to the old one.

finish() is what repairs everything else, so this file only uses the standard library.
"""

import hashlib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
import zipfile

REPO = "edvinaskilbauskas/r36s-synth"
API = os.environ.get("SYNTH_UPDATE_API")            # only for the tests
TRUSTED = API or "https://github.com/%s/releases/download/" % REPO
API = API or "https://api.github.com/repos/%s/releases/latest" % REPO
ASSET = "r36s-synth.zip"
MAX_FILES, MAX_BYTES = 200, 50 * 1024 * 1024

APP = os.path.dirname(os.path.realpath(__file__))
NEW, OLD = os.path.join(APP, ".update"), os.path.join(APP, ".previous")
LAUNCHER = "R36S Synth.sh"
MINE = ("settings.json", "my-presets.json", "log.txt")      # the user's: no release may bring these


class UpdateError(Exception):
    pass


def current():
    """The installed version, or "" when running from the source code."""
    try:
        with open(os.path.join(APP, "VERSION"), encoding="utf-8") as fh:
            return fh.read().strip()
    except (OSError, ValueError):
        return ""


def numbers(version):
    return [int(n) for n in version.split(".")] if re.match(r"\d+(\.\d+)*$", version) else []


def newer(version):
    """Is this version newer than the installed one?"""
    return bool(current()) and numbers(version) > numbers(current())


# ---------------------------------------------------------------- files
def _place(name):
    """Where a file of the release belongs, or None if it is not wanted here."""
    parts = name.split("/")
    if parts[:2] == ["ports", "r36s-synth"] and len(parts) > 2 and parts[2] not in MINE and \
            all(re.match(r"[\w-][\w. -]*$", p) for p in parts[2:]):
        return os.path.join(APP, *parts[2:])
    if name == "ports/" + LAUNCHER:
        path = os.path.join(os.path.dirname(APP), LAUNCHER)
        return path if os.path.exists(path) else None       # the user may have renamed it
    raise UpdateError("The release contains an unexpected file: " + name)


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(path + ".tmp", path)


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _listing(folder):
    """What ready.json, always written last, says about a folder; None if incomplete."""
    try:
        return json.loads(_read(os.path.join(folder, "ready.json")).decode("utf-8"))
    except (OSError, ValueError):
        return None


def _finished(folder):
    """Remove a folder; ready.json first, so that a half removed one does not count."""
    if os.path.exists(os.path.join(folder, "ready.json")):
        os.remove(os.path.join(folder, "ready.json"))
    shutil.rmtree(folder, ignore_errors=True)


def _move(folder, name):
    """Move one file into place. Fine if that already happened before a power cut."""
    source, target = os.path.join(folder, "files", name), _place(name)
    if target and os.path.exists(source):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        try:                            # memory cards have no permissions to set
            os.chmod(source, 0o755 if "/engine-" in name or name.endswith(".sh") else 0o644)
        except OSError:
            pass
        os.replace(source, target)


def _apply(names):
    if _listing(OLD) is None:
        shutil.rmtree(OLD, ignore_errors=True)
        kept = {}
        for name in names:
            target = _place(name)
            kept[name] = bool(target and os.path.exists(target))
            if kept[name]:
                _write(os.path.join(OLD, "files", name), _read(target))
        _write(os.path.join(OLD, "ready.json"), json.dumps(kept).encode("utf-8"))
    for name in names:
        _move(NEW, name)
    _finished(NEW)


def _go_back(kept):
    for name, existed in kept.items():
        if existed:
            _move(OLD, name)
        elif _place(name) and os.path.exists(_place(name)):
            os.remove(_place(name))
    _finished(OLD)


def finish():
    """Called first at every start. Puts a waiting update in place and starts it."""
    tried = os.path.join(OLD, "tried")
    try:
        names, kept, result = _listing(NEW), _listing(OLD), None
        if names is not None:
            _apply(names)
            result = "updated"
        elif kept is not None and os.path.exists(tried):
            _go_back(kept)
            result = "restored"
        elif kept is not None:
            _write(tried, b"")          # the new version's first start
        else:
            for leftover in (NEW, OLD):
                if os.path.exists(leftover):
                    shutil.rmtree(leftover, ignore_errors=True)
    except Exception as exc:            # never let the updater stop the synth
        print("update:", type(exc).__name__, exc)
        return
    if result:
        print("update:", result, current())
        os.environ["SYNTH_UPDATE"] = result
        restart()


def restart():
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, "-u", "-B", os.path.join(APP, "synth.py")] + sys.argv[1:])


def proven():
    """The new version runs: the old one is not needed any more."""
    if os.path.exists(OLD):
        _finished(OLD)


# ---------------------------------------------------------------- network
def _get(url, limit, progress=None):
    """A whole file. Anything that goes wrong becomes an UpdateError that says what to do."""
    request = urllib.request.Request(url, headers={"User-Agent": "r36s-synth", "Accept": "application/vnd.github+json, */*"})
    try:
        with urllib.request.urlopen(request, timeout=20) as resp:
            out = bytearray()
            while True:
                block = resp.read(65536)
                if not block:
                    return bytes(out)
                out += block
                if len(out) > limit:
                    raise UpdateError("The release is too big.")
                if progress:
                    progress(len(out))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("There is no published version right now. Try again later.")
        if exc.code in (403, 429):
            raise UpdateError("GitHub answers no more questions from this network for now. Try again in an hour.")
        raise UpdateError("GitHub answered with error %d. Try again later." % exc.code)
    except (OSError, ValueError) as exc:
        print("update:", type(exc).__name__, exc)
        raise UpdateError("No connection to GitHub. Is Wi-Fi on, and the console's clock right?")


class Release:
    def __init__(self, info):
        self.version = str(info.get("tag_name") or "").lstrip("v")
        if not numbers(self.version):
            raise UpdateError("The latest release has no usable version number.")
        assets = {a.get("name"): a for a in info.get("assets") or []}
        try:
            self.url = assets[ASSET]["browser_download_url"]
            self.sum_url = assets[ASSET + ".sha256"]["browser_download_url"]
            self.size = int(assets[ASSET].get("size") or 0)
        except KeyError:
            raise UpdateError("The latest release is not complete yet. Try again later.")
        if not (self.url.startswith(TRUSTED) and self.sum_url.startswith(TRUSTED)):
            raise UpdateError("The release points somewhere else. Nothing was changed.")


def latest():
    """Ask GitHub for the newest release. Sends nothing but the request itself."""
    try:
        return Release(json.loads(_get(API, 1024 * 1024).decode("utf-8")))
    except (ValueError, AttributeError):
        raise UpdateError("GitHub's answer makes no sense. Try again later.")


def stage(release, progress=None):
    """Download, check and unpack a release, ready for the next start."""
    _finished(NEW)
    try:
        wanted = _get(release.sum_url, 1000).decode("ascii", "replace").split()[:1]
        data = _get(release.url, MAX_BYTES, progress)
        if wanted != [hashlib.sha256(data).hexdigest()]:
            raise UpdateError("The download arrived damaged. Nothing was changed. Try again.")
        path, names = os.path.join(NEW, ASSET), []
        _write(path, data)
        with zipfile.ZipFile(path) as zf:
            members = [m for m in zf.infolist() if not m.is_dir()]
            if len(members) > MAX_FILES or sum(m.file_size for m in members) > MAX_BYTES:
                raise UpdateError("The release is too big.")
            for m in members:
                if _place(m.filename):
                    _write(os.path.join(NEW, "files", m.filename), zf.read(m))
                    names.append(m.filename)
            if "ports/r36s-synth/synth.py" not in names or \
                    zf.read("ports/r36s-synth/VERSION").decode("utf-8").strip() != release.version:
                raise UpdateError("The release is not what it says it is. Nothing was changed.")
        os.remove(path)
        _write(os.path.join(NEW, "ready.json"), json.dumps(names).encode("utf-8"))
    except UpdateError:
        _finished(NEW)
        raise
    except Exception as exc:
        _finished(NEW)
        print("update:", type(exc).__name__, exc)
        raise UpdateError("The update could not be saved. Is the card full?" if isinstance(exc, OSError)
                          else "The release is damaged. Nothing was changed.")
