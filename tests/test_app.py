#!/usr/bin/env python3
"""The screen and the buttons, on an invisible screen. Run: python3 tests/test_app.py [picture.ppm]"""

import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TMP = tempfile.mkdtemp(prefix="synth-app-")
os.environ.update(SDL_VIDEODRIVER="dummy", SYNTH_DATA=TMP, SYNTH_DEVICE="none")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "app"))
import synth                            # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(name)


def until(what, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        app.turn(20)
        if what():
            return True
    return False


def press(*names):
    for name in names:
        app.press(name, 0)
        app.press(name, None)


def choose(text):
    """Picks an entry of the open list by how it starts."""
    app.list["pick"] = next(i for i, item in enumerate(app.list["items"]) if item[0].startswith(text))
    press("a")


app = synth.App(windowed=True)
check("the engine gets ready", until(lambda: app.engine.ready), app.engine.error)
blank = app.screen.pixels()
app.press("a", 0)
check("A plays a note", until(lambda: app.engine.status[2] == 1 and app.engine.status[6] > 0.01), app.engine.status)
app.press("a", None)
check("letting go ends it", until(lambda: app.engine.status[2] == 0), app.engine.status)

seen = set()
for _ in app.pages:
    app.draw()
    seen.add(app.screen.pixels())
    press("r1")
check("every page looks different", len(seen) == len(app.pages) and blank != bytes(len(blank)))
check("and after the last comes the first", app.page == 0)

press("down")
before = app.values["osc1_pos"]
press("right")
check("right turns a setting up", app.values["osc1_pos"] > before and app.changed)
press("x")
check("X resets it", abs(app.values["osc1_pos"] - 0.66) < 1e-6, app.values["osc1_pos"])
for p in app.params:
    for direction in (1, -1):
        for n in range(150):
            app.step(p, direction, n)
    if "|" not in p["kind"] and abs(app.values[p["id"]] - p["min"]) > 1e-6:
        check("%s reaches its lowest" % p["id"], False, app.values[p["id"]])
    app.words(p)

press("y")
choose("Reese bass")
check("a preset loads", app.values["osc1_semi"] == -12 and not app.changed and app.settings["preset"] == "Reese bass")
app.values["cutoff"] = 777.0
press("start")
choose("Save as new")
check("a preset is saved", json.load(open(os.path.join(TMP, "my-presets.json")))["User 1"]["cutoff"] == 777)
press("y")
choose("Init")
press("y")
choose("User 1")
check("and comes back", app.values["cutoff"] == 777 and app.values["osc1_semi"] == -12)
press("start")
choose("Sound delay")
check("the sound delay changes", until(lambda: app.engine.ready and app.engine.ready[0] == "256"), app.engine.ready)
check("and the menu stays open", app.list is not None and app.list["title"] == "Menu")
press("b", "start")
choose("Look for updates")
check("without a version there is nothing to update", "git" in app.notice[0], app.notice)
press("down", "right")
value = dict(app.values)
if len(sys.argv) > 1:
    app.notice = ("", 0)
    app.draw()
    open(sys.argv[1], "wb").write(b"P6 640 480 255\n" + app.screen.pixels())
press("quit")
check("it quits", not app.running)
app.close()
check("the engine is gone", app.engine.proc.poll() == 0, app.engine.proc.poll())

open(os.path.join(TMP, "my-presets.json"), "w").write('{"Odd": {"cutoff": "loud", "nothing": 1, "reso": 1e99}, "User')
app = synth.App(windowed=True)
check("the sound that was not saved is still there", all(abs(app.values[k] - v) < 1e-3 * max(1, abs(v)) for k, v in value.items()))
check("a damaged file of presets does not stop it", list(app.mine) == [])
app.mine = {"Odd": {"cutoff": "loud", "nothing": 1, "reso": 1e99}}
app.load("Odd")
check("nor does a strange preset", app.values["cutoff"] == 3000 and app.values["reso"] == 1)
app.engine.proc.kill()
check("if the engine dies, it says so", until(lambda: app.engine.error))
app.close()

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(bool(FAILS))
