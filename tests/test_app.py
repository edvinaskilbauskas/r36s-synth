#!/usr/bin/env python3
"""The screen, the buttons and the sticks, on an invisible screen. Run: python3 tests/test_app.py"""

import json
import os
import random
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TMP = tempfile.mkdtemp(prefix="synth-app-")
os.environ.update(SDL_VIDEODRIVER="dummy", SYNTH_DATA=TMP, SYNTH_DEVICE="none")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "app"))
import patch                            # noqa: E402
import synth                            # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(name)


def until(what, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        app.turn(0.02)
        if what():
            return True
    return False


def press(*names):
    for name in names:
        app.input.down.add(name)
        app.press(name, 0)
        app.input.down.discard(name)
        app.press(name, None)


def push(axis, value, seconds=0.25):
    """Holds a stick for a while, then lets go."""
    app.input.axes[axis] = value
    app.sticks(0)
    for _ in range(int(seconds / 0.05)):
        app.sticks(0.05)
    app.input.axes[axis] = 0.0
    app.sticks(0.05)


def choose(text):
    """Picks an entry of the open list by how it starts."""
    app.list["pick"] = next(i for i, item in enumerate(app.list["items"]) if item[0].startswith(text))
    press("a")


def go(page):
    while synth.PAGES[app.page][0] != page:
        press("r1")


def picture():
    app.take()
    app.draw()
    return app.screen.pixels()


app = synth.App(windowed=True)
v = lambda name: app.patch.values[name]                                         # noqa: E731
check("the engine gets ready", until(lambda: app.engine.ready), app.engine.error)
check("the first start shows the guide", app.guide)
guide = picture()
press("a")
check("any button closes it", not app.guide and not app.wheel and app.settings["welcomed"])
check("and then it looks different", picture() != guide)

# ---------------------------------------------------------------- playing
app.input.down.add("r2")
app.press("r2", 0)
check("R2 plays a note", until(lambda: app.engine.status[2] == 1 and app.now and app.level > 0.01), app.engine.status)
check("the pictures know which one", until(lambda: app.note_name() == "C3"), app.note_name())
app.press("right", 0)
app.press("right", 0)
check("R2 with right plays a chord", app.chord_name() == "fifth" and until(lambda: app.engine.status[2] >= 3), app.engine.status)
app.press("a", 0)
app.input.down.discard("r2")
app.press("r2", None)
check("R2 with A keeps it playing", app.latched and not until(lambda: app.engine.status[2] == 0, 1))

# ---------------------------------------------------------------- every page, sounding and silent
seen = set()
for _ in synth.PAGES:
    seen.add(picture())
    press("r1")
check("every page looks different", len(seen) == len(synth.PAGES) and app.page == 0)
press("r2")
check("R2 ends the held note", not app.latched and until(lambda: app.engine.status[2] == 0 and not app.now), app.engine.status)
luck = random.Random(3)
for n in range(60):
    app.patch.dice(luck)
    for p in luck.sample(patch.PARAMS, 20):
        app.patch.set(p["id"], patch.at(p, luck.choice((0, 1, luck.random()))))
    app.page = n % len(synth.PAGES)
    app.live, app.now = ([luck.randrange(4), luck.randrange(1001), luck.randrange(4), luck.randrange(1001), luck.randrange(1000), luck.randrange(-1000, 1001), 0, 0],
                         [luck.random() for _ in patch.TARGETS]) if n % 2 else (None, None)
    app.draw()
check("60 strange sounds can all be drawn", True)
app.load("Super saw")

# ---------------------------------------------------------------- knobs
go("Osc 1")
before = v("osc1_pos")
press("right", "up")
check("up turns the chosen knob", v("osc1_pos") > before and app.patch.changed)
press("b")
check("B undoes it", v("osc1_pos") == before)
app.input.down.add("l2")
press("b")
app.input.down.discard("l2")
check("L2 and B do it again", v("osc1_pos") > before)
press("x")
check("X resets it", abs(v("osc1_pos") - 0.66) < 1e-6, v("osc1_pos"))
for page in range(len(synth.PAGES)):
    app.page = page
    for cell in range(len(app.row())):
        app.picks[page] = cell
        kind, name = app.row()[cell][:2]
        if kind != "p":
            continue
        for key, end in (("down", "min"), ("up", "max")):
            for n in range(150):
                app.press(key, n)
            if abs(v(name) - patch.BY_ID[name][end]) > 1e-4:
                check("%s reaches its %s" % (name, end), False, v(name))
        app.described(name)
    app.picks[page] = 0
check("every setting has a knob on some page", {c[1] for app.page in range(9) for c in app.row() if c[0] == "p"} == set(patch.BY_ID))

# ---------------------------------------------------------------- sticks
app.load("Init")
go("Filter")
before = v("cutoff"), v("reso")
push(0, -0.9)
check("the left stick pulls the cutoff down and leaves it there", v("cutoff") < before[0] * 0.5 and v("reso") == before[1], (before, v("cutoff")))
push(1, -0.9)
check("pushed up, it raises the resonance", v("reso") > before[1] + 0.1)
press("b")
check("one push is one step to undo", v("reso") == before[1] and v("cutoff") < before[0])
push(0, 0.1, 0.05)
slow = v("cutoff")
app.input.axes[0], app.input.axes[1] = 0.9, 0.3
app.sticks(0.05)
app.input.axes[0] = app.input.axes[1] = 0.0
check("a push that is not quite straight only means one of them", v("cutoff") > slow and v("reso") == before[1])
press("l3")
check("pressing the stick resets both", v("cutoff") == 3000 and abs(v("reso") - 0.2) < 1e-6)
go("Osc 1")
push(0, 0.9, 0.1)
check("a push to the side takes the next wavetable, only one", v("osc1_wave") == 1, v("osc1_wave"))
go("Mix")
push(0, 0.9, 0.1)
push(1, -0.9)
check("in the mix the stick chooses a channel and lifts it", v("osc2_level") > 0.1 and app.channel == 1, v("osc2_level"))
go("Play")
push(0, 0.9)
check("the left pad stays where it is put", v("macro1") > 0.1)
app.input.axes[2] = 0.8
app.sticks(0.05)
check("the right pad follows the stick", app.macro(3) == 0.8 and v("macro3") == 0)
app.input.axes[2] = 0.0
app.sticks(0.05)
check("and springs back", app.macro(3) == 0)
press("l3")
check("pressing the stick changes that", app.settings["spring"] == [True, True])

# ---------------------------------------------------------------- connections
app.load("Init")
go("Filter")
app.picks[app.page] = 1
press("a")
check("A asks what should move the cutoff", app.wheel and app.wheel["target"] == "cutoff")
app.input.axes[0], app.input.axes[1] = 0.9, 0.0
app.sticks(0.05)
check("the left stick points at a source", patch.SOURCES[app.wheel["pick"]] == "lfo2", app.wheel)
app.input.axes[0] = 0.0
push(3, -0.9)
link = app.patch.find("lfo2", "cutoff")
check("the right stick says how far", link and link[2] > 0.1, link)
picture()
press("b")
check("B takes all of it back", not app.wheel and not app.patch.find("lfo2", "cutoff"))
go("LFO 1")
app.picks[app.page] = [c[0] for c in app.row()].index("+")
press("a")
check("an LFO can be connected from its own page", app.list is not None)
choose("Osc 1 position")
check("which opens the wheel, connected", app.wheel and app.patch.find("lfo1", "osc1_pos"), app.patch.mods)
press("a")
check("and then it has a knob there", ("m", "lfo1", "osc1_pos") in app.row(), app.row())
push(3, 0.9)
check("the right stick turns it", app.patch.find("lfo1", "osc1_pos")[2] < 0.2)
app.picks[app.page] = app.row().index(("m", "lfo1", "osc1_pos"))
press("x")
check("X takes it away", not app.patch.find("lfo1", "osc1_pos"))
press("b")
check("and B brings it back", app.patch.find("lfo1", "osc1_pos"))
for _ in range(60):
    app.patch.connect(luck.choice(patch.SOURCES), luck.choice(patch.TARGETS), 0.5)
check("there are no more connections than the engine takes", len(app.patch.mods) == patch.MOST)

# ---------------------------------------------------------------- chance
app.load("Pluck")
go("Play")
before = app.patch.get()
press("x")
check("X makes a relative of the sound", app.patch.get() != before)
press("b")
check("and B brings the sound back", app.patch.get() == before)

# ---------------------------------------------------------------- sounds
press("y", "down")
check("moving through the sounds loads them", app.settings["preset"] == "Vowel pad" and v("osc1_wave") == 2, app.settings["preset"])
press("b")
check("B goes back to the one before", app.settings["preset"] == "Pluck" and app.patch.get() == before)
app.patch.set("cutoff", 777.0)
press("start")
choose("Save this sound")
name = app.list["items"][0][0][8:]
choose("Save as")
saved = json.load(open(os.path.join(TMP, "my-presets.json")))
check("a sound is saved under a name of its own", abs(saved[name]["cutoff"] - 777) < 0.1 and len(saved[name]["mods"]) == 6, saved)
app.load("Init")
app.load(name)
check("and comes back", abs(v("cutoff") - 777) < 0.1 and v("osc1_wave") == 1)
app.patch.put({"cutoff": 500, "env_cutoff": 4, "lfo1_target": 3, "lfo1_amount": 0.4})
check("presets of version 0.1.0 still work", abs(app.patch.find("env2", "cutoff")[2] - 0.408) < 0.01 and app.patch.find("lfo1", "osc1_pos")[2] == 0.4, app.patch.mods)

# ---------------------------------------------------------------- the menu and the rest
press("start")
choose("Sound delay")
check("the sound delay changes", until(lambda: app.engine.ready and app.engine.ready[0] == "256"), app.engine.ready)
check("and the menu stays open", app.list is not None and app.list["title"] == "Menu")
press("b", "start")
choose("Look for updates")
check("without a version there is nothing to update", "git" in app.notice[0], app.notice)
app.engine.turned("cutoff", 1234.0)
app.take()
check("a knob that MIDI turned turns on the screen", v("cutoff") == 1234)
kept = app.patch.get()
press("quit")
check("it quits", not app.running)
app.close()
check("the engine is gone", app.engine.proc.poll() == 0, app.engine.proc.poll())

open(os.path.join(TMP, "my-presets.json"), "w").write('{"Odd": {"cutoff": "loud"}, "User')
app = synth.App(windowed=True)
check("the sound that was not saved is still there", app.patch.get() == kept and app.patch.changed)
check("the guide does not come again", not app.guide)
check("a damaged file of presets does not stop it", app.mine == {})
app.mine = {"Odd": {"cutoff": "loud", "nothing": 1, "reso": 1e99, "mods": [1, ["lfo1"], ["lfo1", "nothing", 1], ["x", "cutoff", 1], ["lfo1", "cutoff", 7]]}}
app.load("Odd")
check("nor does a strange preset", v("cutoff") == 3000 and v("reso") == 1 and app.patch.mods == [["lfo1", "cutoff", 1.0]], app.patch.mods)
app.engine.proc.kill()
check("if the engine dies, it says so", until(lambda: app.engine.error))
picture()
app.close()

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(bool(FAILS))
