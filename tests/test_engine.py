#!/usr/bin/env python3
"""What the sound engine plays, measured. Needs numpy. Run: python3 tests/test_engine.py"""

import json
import os
import platform
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
bridge = __import__("midi-bridge")
ENGINE = os.path.join(ROOT, "app", "engine-" + platform.machine())
TMP = tempfile.mkdtemp(prefix="synth-engine-")
RATE, FAILS = 44100, []
SOURCES = ("env2", "lfo1", "lfo2", "velocity", "macro1", "macro2", "macro3", "macro4")
PLAIN = ["osc1_pos=0", "osc1_unison=1", "filter_type=0", "env1_s=1", "velocity=0"]


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(name)


def play(seconds, *words, helpers=0, period=128):
    path = os.path.join(TMP, "out.raw")
    said = subprocess.check_output([ENGINE, "--offline", path, str(seconds), str(helpers), str(period)] + list(words)).decode().split()
    return np.fromfile(path, "<f4").reshape(-1, 2), int(said[3].strip(",")), int(said[-1])


def spectrum(x):
    x = x * np.blackman(len(x))
    return np.abs(np.fft.rfft(x)), RATE / len(x)


def pitch(x):
    power, width = spectrum(x)
    i = int(np.argmax(power))
    a, b, c = np.log(power[i - 1:i + 2] + 1e-12)
    return (i + 0.5 * (a - c) / (a - 2 * b + c)) * width


def cents(x, hz):
    return 1200 * np.log2(pitch(x) / hz)


# ---------------------------------------------------------------- tuning
for note in (33, 69, 96):
    x, _, _ = play(1.2, *PLAIN, "0:%d:100" % note)
    off = cents(x[8000:, 0], 440 * 2 ** ((note - 69) / 12))
    check("note %d is in tune" % note, abs(off) < 1, off)
x, _, _ = play(1.2, *PLAIN, "0:69:100", "0:bend:16383")
check("pitch bend goes up two semitones", abs(cents(x[8000:, 0], 440 * 2 ** (2 / 12))) < 2, pitch(x[8000:, 0]))

# ---------------------------------------------------------------- clean
for note in (72, 96, 108):
    x, _, _ = play(1.6, *PLAIN, "osc1_pos=0.6667", "master=0.3", "0:%d:100" % note)
    power, width = spectrum(x[4000:, 0])
    hz = 440 * 2 ** ((note - 69) / 12)
    freq = np.arange(len(power)) * width
    near = np.abs(freq / hz - np.round(freq / hz)) * hz < 12
    wrong = 20 * np.log10(power[~near & (freq > 30) & (freq < 17500)].max() / power.max())
    check("saw at note %d: nothing audible that does not belong there" % note, wrong < -55, wrong)

# ---------------------------------------------------------------- voices
x, most, left = play(3, "env1_r=0.1", "0:60:100", "0:64:100", "0:67:100", "1:60:0", "1:64:0", "1:67:0")
check("a chord has three voices, and none after it", (most, left) == (3, 0), (most, left))
check("it ends in silence", np.abs(x[-4000:]).max() < 1e-4, np.abs(x[-4000:]).max())
x, most, left = play(2, "voices=8", *["%g:%d:100" % (i * 0.05, 40 + i) for i in range(30)])
check("no more voices than allowed", most == 8, most)
x, most, left = play(2, "env1_r=0.05", "0:cc:64:127", "0:60:100", "0.2:60:0", "1:cc:64:0")
check("the pedal holds a note", np.abs(x[30000:40000]).max() > 0.01 and left == 0, left)
x, _, _ = play(1, *PLAIN, "0:45:100")
check("no click at the start", np.abs(np.diff(x[:400, 0])).max() < 0.05, np.abs(np.diff(x[:400, 0])).max())

# ---------------------------------------------------------------- filter, controllers
bright, _, _ = play(1, "osc1_unison=1", "cutoff=12000", "0:48:100")
dark, _, _ = play(1, "osc1_unison=1", "cutoff=200", "0:48:100")
knob, _, _ = play(1, "osc1_unison=1", "cutoff=12000", "0:cc:74:43", "0:48:100")
high = [spectrum(x[8000:, 0])[0][3000:].sum() for x in (bright, dark, knob)]
check("the filter takes away the top", high[1] < high[0] / 50, high)
check("controller 74 turns the filter down", high[2] < high[0] / 50, high)

# ---------------------------------------------------------------- connections
def brightness(x):
    power, width = spectrum(x)
    return (power * np.arange(len(power))).sum() * width / power.sum()


dull = ["osc1_unison=1", "cutoff=300", "0:48:100"]
base = brightness(play(1, *dull)[0][8000:, 0])
up = brightness(play(1, *dull, "mod=macro1:cutoff:0.5", "macro1=1")[0][8000:, 0])
off = brightness(play(1, *dull, "mod=macro1:cutoff:0.5")[0][8000:, 0])
wheel = brightness(play(1, *dull, "mod=macro1:cutoff:0.5", "0:cc:1:127")[0][8000:, 0])
check("a macro opens the filter, and the mod wheel turns it", up > base * 2 and abs(off - base) < 1 and abs(wheel - up) < up * 0.02, (base, off, up, wheel))
x, _, _ = play(2, *PLAIN, "mod=lfo1:osc1_level:1", "osc1_level=0.5", "lfo1_rate=2", "0:69:100")
loud = np.sqrt((x[:88200 // 882 * 882, 0].reshape(-1, 882) ** 2).mean(1))
turns = np.fft.rfft(loud - loud.mean())
check("an LFO at 2 Hz goes up and down twice a second", np.argmax(np.abs(turns)) == 4 and loud.min() < loud.max() / 50, np.abs(turns)[:8])
x, _, _ = play(1, *PLAIN, "mod=velocity:osc1_semi:0.25", "0:69:127")
check("velocity moves the pitch by an octave", abs(cents(x[8000:, 0], 880)) < 3, pitch(x[8000:, 0]))
x, _, _ = play(1.2, *PLAIN, "osc1_level=0.7", "mod=lfo1:osc1_pan:1", "lfo1_rate=1", "env1_a=0.01", "0:57:100")
check("panning does not click", np.abs(np.diff(x[2000:, 0])).max() < 0.03, np.abs(np.diff(x[2000:, 0])).max())

# ---------------------------------------------------------------- the same on any number of threads
chord = ["osc2_level=0.5", "osc1_unison=7"] + ["0:%d:100" % n for n in range(40, 56)]
one, _, _ = play(1, *chord)
many, _, _ = play(1, *chord, helpers=3)
check("three helpers give the same as none", np.abs(one - many).max() < 1e-4, np.abs(one - many).max())
long, _, _ = play(1, *chord, period=1024)
size = min(len(one), len(long))
check("so does a longer period", np.abs(one[:size] - long[:size]).max() < 0.02, np.abs(one[:size] - long[:size]).max())

# ---------------------------------------------------------------- anything goes
params = json.loads(subprocess.check_output([ENGINE, "--params"]).decode())
check("controllers are used once each", len({p["cc"] for p in params if p["cc"] >= 0}) == sum(p["cc"] >= 0 for p in params))
luck, worst = random.Random(1), 0
for n in range(60):
    words = ["%s=%g" % (p["id"], luck.choice([p["min"], p["max"], luck.uniform(p["min"], p["max"])])) for p in params]
    words += ["mod=%s:%s:%g" % (luck.choice(SOURCES), luck.choice([p["id"] for p in params if p["mod"]]), luck.uniform(-1, 1)) for _ in range(24)]
    words += ["%g:%d:%d" % (i * 0.02, luck.randrange(128), luck.randrange(128)) for i in range(20)]
    x, _, _ = play(0.5, *words, period=256)
    worst = max(worst, np.abs(x).max()) if np.isfinite(x).all() else 99
check("60 random sounds: all numbers are real and within the limits", worst < 1.0001, worst)
with open(os.path.join(ROOT, "app", "presets.json"), encoding="utf-8") as fh:
    presets = json.load(fh)
known = {p["id"]: p for p in params}
for name, values in presets.items():
    mods = ["mod=%s:%s:%g" % tuple(m) for m in values.pop("mods")]
    wrong = [k for k, v in values.items() if k not in known or not known[k]["min"] <= v <= known[k]["max"]]
    x, _, _ = play(1.5, *["%s=%g" % v for v in values.items()], *mods, "0:48:100", "0:55:100", "0:60:100")
    loud = np.sqrt((x[2000:20000] ** 2).mean())
    check("preset %s plays" % name, not wrong and 0.01 < loud < 0.6, (wrong, loud))

# ---------------------------------------------------------------- over the network
proc = subprocess.Popen([ENGINE, "--device", "none"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
try:
    check("the engine starts", proc.stdout.readline().startswith("ready 128 384"))
    time.sleep(0.3)

    last, said = [""], {}

    def follow():
        for line in proc.stdout:
            if line[0] == "s":
                last[0] = line
            else:
                said[line[0]] = line.split()
    threading.Thread(target=follow, daemon=True).start()

    def status():
        time.sleep(0.4)
        line = last[0].split()
        return int(line[3]), int(line[6])
    net = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    net.settimeout(2)
    at = ("127.0.0.1", bridge.PORT)
    net.sendto(b"RSY?", at)
    check("it answers a bridge that looks for it", net.recv(64) == b"RSY!")
    parser, sender = bridge.Parser(), bridge.Sender()
    net.sendto(sender.packet(parser.feed(bytes([0x90, 60, 100, 64, 100, 0xF8, 67, 100]))), at)
    check("three notes arrive", status() == (3, 3), status())
    check("the pictures get their numbers", len(said["l"]) == 10 + sum(p["mod"] for p in params) and len(said["w"]) == 97 and len(said["f"]) == 49, {k: len(v) for k, v in said.items()})
    net.sendto(sender.packet(), at)
    check("a packet sent again changes nothing", status() == (3, 3), status())
    sender.packet(parser.feed(bytes([0x80, 60, 0, 64, 0])))         # lost
    net.sendto(sender.packet(parser.feed(bytes([0x80, 67, 0]))), at)
    time.sleep(1)
    check("what a lost packet said comes with the next", status() == (0, 6), status())
    net.sendto(sender.packet(parser.feed(bytes([0xB0, 74, 0]))), at)
    time.sleep(0.3)
    check("it says which knob MIDI turned", said.get("p") == ["p", "cutoff", "20"], said.get("p"))
    for n in range(300):
        net.sendto(bytes(luck.randrange(256) for _ in range(luck.randrange(120))) if n % 2 else b"RSY1" + os.urandom(luck.randrange(60)), at)
    time.sleep(0.2)
    check("noise from the network does no harm", proc.poll() is None)
    proc.stdin.close()
    check("it ends with the screen", proc.wait(3) == 0)
finally:
    proc.kill()

print("\n%d failed" % len(FAILS) if FAILS else "\nall checks passed")
sys.exit(bool(FAILS))
