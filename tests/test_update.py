#!/usr/bin/env python3
"""Online updates, against a made-up GitHub and a made-up card. Run: python3 tests/test_update.py"""

import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TMP = tempfile.mkdtemp(prefix="synth-update-")
PORTS = os.path.join(TMP, "ports")
APP = os.path.join(PORTS, "r36s-synth")
FILES, FAILS = {}, []


class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = FILES.get(self.path)
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")


httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % httpd.server_address[1]
os.environ["SYNTH_UPDATE_API"] = BASE
sys.dont_write_bytecode = True
os.makedirs(APP)
shutil.copy(os.path.join(ROOT, "app", "update.py"), APP)
sys.path.insert(0, APP)
import update                           # noqa: E402

# Stands in for synth.py: does what it does about updates, and says which version ran.
STUB = """import sys, os
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import update
update.finish()
%s
print("RAN", update.current(), os.environ.get("SYNTH_UPDATE", ""))
update.proven()
"""


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(name)


def write(name, text):
    with open(os.path.join(PORTS, name), "w") as fh:
        fh.write(text)


def read(name):
    with open(os.path.join(PORTS, name)) as fh:
        return fh.read()


def publish(version, extra=None, line="", said=None, damage=False, url=None):
    files = {"ports/r36s-synth/VERSION": said or version, "ports/r36s-synth/synth.py": STUB % line, "ports/R36S Synth.sh": "launcher " + version}
    files.update(extra or {})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    data = out.getvalue()
    FILES["/z"], FILES["/s"] = data[:-1] + b"?" if damage else data, hashlib.sha256(data).hexdigest().encode() + b"  r36s-synth.zip\n"
    FILES["/"] = json.dumps({"tag_name": "v" + version, "assets": [
        {"name": "r36s-synth.zip", "browser_download_url": url or BASE + "z", "size": len(data)},
        {"name": "r36s-synth.zip.sha256", "browser_download_url": BASE + "s"}]}).encode()


def start():
    return subprocess.run([sys.executable, "-B", os.path.join(APP, "synth.py")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode()


def refused(name, words):
    try:
        update.stage(update.latest())
        check(name, False, "was accepted")
    except update.UpdateError as exc:
        check(name, words in str(exc) and not os.path.exists(os.path.join(APP, ".update", "ready.json")), str(exc))


write("r36s-synth/VERSION", "0.1.0\n")
write("r36s-synth/synth.py", STUB % "")
write("r36s-synth/my-presets.json", "mine")
write("R36S Synth.sh", "launcher 0.1.0")
check("0.10.0 is newer than 0.9.0", update.numbers("0.10.0") > update.numbers("0.9.0") and not update.newer("0.1.0"))
refused("says so if nothing is published", "no published version")
publish("0.2.0", damage=True)
refused("refuses a damaged download", "damaged")
publish("0.2.0", said="0.3.0")
refused("refuses a wrong version inside", "not what it says")
publish("0.2.0", {"ports/r36s-synth/../../x": "x"})
refused("refuses files that lead elsewhere", "unexpected")
publish("0.2.0", {"ports/r36s-synth/my-presets.json": "theirs"})
refused("refuses to touch the user's presets", "unexpected")
publish("0.2.0", url="http://example.com/z")
refused("refuses an address elsewhere", "somewhere else")

publish("0.2.0")
update.stage(update.latest())
check("before the next start nothing changes", read("r36s-synth/VERSION") == "0.1.0\n")
out = start()
check("the next start has the new version", "RAN 0.2.0 updated" in out, out)
check("with the launcher", read("R36S Synth.sh") == "launcher 0.2.0")
check("the user's presets are kept", read("r36s-synth/my-presets.json") == "mine")
check("nothing is left over", not any(os.path.exists(os.path.join(APP, n)) for n in (".update", ".previous")))

publish("0.3.0", line="sys.exit('broken')", extra={"ports/r36s-synth/new.py": "new"})
update.stage(update.latest())
out = start()
check("a broken version does not run", "RAN" not in out, out)
out = start()
check("after that the old one comes back", "RAN 0.2.0 restored" in out, out)
check("without the files of the new one", not os.path.exists(os.path.join(APP, "new.py")))

publish("0.4.0")
update.stage(update.latest())
names = json.load(open(os.path.join(APP, ".update", "ready.json")))
real, count = update._move, [0]


def cut(folder, name):
    count[0] += 1
    if count[0] == 2:
        raise KeyboardInterrupt
    real(folder, name)


update._move = cut
try:
    update._apply(names)
except KeyboardInterrupt:
    pass
out = start()
check("a power cut in the middle: the next start carries on", "RAN 0.4.0 updated" in out, out)

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(bool(FAILS))
