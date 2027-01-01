"""A sound: the values of all settings and the connections between them. Also undo, chance and names."""

import json
import math
import random
import subprocess

from sound import ENGINE

SOURCES = ("env2", "lfo1", "lfo2", "velocity", "macro1", "macro2", "macro3", "macro4")
BOTH_WAYS = ("lfo1", "lfo2")
MOST = 24                               # connections; SLOTS in engine/params.h
USUAL = [["env2", "cutoff", 0.2], ["macro1", "cutoff", 0.35], ["macro2", "osc1_pos", 0.5],
         ["macro3", "osc1_detune", 0.5], ["macro4", "drive", 0.7]]
FIRST = """Velvet Neon Glass Rusty Solar Hollow Liquid Broken Cosmic Paper Electric Frozen Golden Haunted Lazy Magnetic
    Midnight Plastic Quiet Savage Silver Tiny Warm Wild""".split()
SECOND = """Comet Tide Ember Whale Engine Garden Lantern Mirror Orchid Phantom River Robot Saturn Signal Siren Spider
    Storm Temple Thunder Tiger Tunnel Velour Wasp Window""".split()

PARAMS = json.loads(subprocess.check_output([ENGINE, "--params"]).decode("utf-8"))
BY_ID = {p["id"]: p for p in PARAMS}
TARGETS = [p["id"] for p in PARAMS if p["mod"]]         # in the order of the engine's live values


def choices(p):
    return p["kind"].split("|") if "|" in p["kind"] else None


def smooth(p):
    return p["kind"] in "le"


def part(p, v):
    """Where the knob stands for a value, 0 to 1."""
    if p["kind"] == "e":
        return math.log(v / p["min"]) / math.log(p["max"] / p["min"])
    return (v - p["min"]) / (p["max"] - p["min"])


def at(p, x):
    """And the value for a place of the knob."""
    x = min(max(x, 0.0), 1.0)
    if p["kind"] == "e":
        return p["min"] * (p["max"] / p["min"]) ** x
    v = p["min"] + (p["max"] - p["min"]) * x
    return v if smooth(p) else float(round(v))


def words(p, v):
    name = p["id"]
    if choices(p):
        return choices(p)[int(v)]
    if p["kind"] == "i":
        return ("%+d" if p["min"] < 0 else "%d") % v
    if name == "cutoff":
        return "%.0f Hz" % v if v < 1000 else "%.1f kHz" % (v / 1000)
    if name.endswith("_rate"):
        return "%.1f Hz" % v if v >= 1 else "%.2f Hz" % v
    if name[:3] == "env" and name[-2:] in ("_a", "_d", "_r") or name == "glide":
        return "%.0f ms" % (v * 1000) if v < 1 else "%.1f s" % v
    if name.endswith("_fine"):
        return "%+.0f ct" % v
    if name.endswith("_pan"):
        return "middle" if abs(v) < 0.005 else "%.0f%s" % (abs(v) * 100, "L" if v < 0 else "R")
    return "%.0f%%" % (v * 100)


def title(name):
    """A setting's full name, for where its page is not on the screen."""
    p = BY_ID[name]
    return p["page"] + " " + p["label"].lower() if p["page"][:3] in ("Osc", "LFO", "Env", "Fil") else p["label"]


def upgrade(data):
    """Presets of version 0.1.0 had a few fixed connections instead of a list."""
    targets = {1: [("osc1_semi", 0.25), ("osc2_semi", 0.25)], 2: [("cutoff", 0.41)], 3: [("osc1_pos", 1)], 4: [("osc2_pos", 1)], 5: [("master", 0.3)]}
    mods = [["env2", "cutoff", data.get("env_cutoff", 2) / 9.81]]
    mods += [["env2", "osc%d_pos" % n, data["env2_pos%d" % n]] for n in (1, 2) if data.get("env2_pos%d" % n)]
    for n in (1, 2):
        amount = data.get("lfo%d_amount" % n, 0.2)
        for target, scale in targets.get(int(data.get("lfo%d_target" % n, 0)), ()):
            mods.append(["lfo%d" % n, target, amount * scale * (amount if "semi" in target else 1)])
    return mods + [m for m in USUAL if m[0] != "env2"]


class Patch:
    def __init__(self, send):
        """send: takes a line for the engine."""
        self.send, self.values, self.mods = send, {}, []
        self.past, self.future, self.tag, self.changed = [], [], None, False
        self.put({})

    # ------------------------------------------------------------ whole sounds
    def put(self, data):
        """Takes over a preset, which only says what differs from the usual. Anything odd in it is dropped."""
        number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v      # noqa: E731
        for p in PARAMS:
            v = data.get(p["id"], p["default"])
            self.values[p["id"]] = min(max(float(v), p["min"]), p["max"]) if number(v) else p["default"]
        mods = data.get("mods")
        if mods is None:
            try:
                mods = upgrade(data) if any(k in data for k in ("env_cutoff", "env2_pos1", "env2_pos2", "lfo1_target", "lfo2_target")) else USUAL
            except (TypeError, ValueError):
                mods = USUAL
        self.mods = []
        for m in mods if isinstance(mods, list) else []:
            if isinstance(m, list) and len(m) == 3 and m[0] in SOURCES and m[1] in TARGETS and number(m[2]) and m[2] and \
                    len(self.mods) < MOST and not self.find(m[0], m[1]):
                self.mods.append([m[0], m[1], min(max(float(m[2]), -1.0), 1.0)])
        self.send_all()

    def get(self):
        out = {p["id"]: round(self.values[p["id"]], 5) for p in PARAMS if abs(self.values[p["id"]] - p["default"]) > 1e-6}
        out["mods"] = [[a, b, round(c, 4)] for a, b, c in self.mods]
        return out

    def send_all(self):
        for name, value in self.values.items():
            self.send("p %s %.6g" % (name, value))
        self.send_mods()

    def send_mods(self):
        for i in range(MOST):
            self.send("m %d %s %s %.5g" % ((i,) + tuple(self.mods[i])) if i < len(self.mods) else "m %d env2 cutoff 0" % i)

    # ------------------------------------------------------------ changes
    def remember(self, tag, now):
        """Before a change. Turning one knob is one step back, however long it takes."""
        if self.tag is None or self.tag[0] != tag or now - self.tag[1] > 0.9:
            self.past = self.past[-60:] + [(dict(self.values), [list(m) for m in self.mods])]
            self.future = []
        self.tag, self.changed = (tag, now), True

    def back(self, redo=False):
        """Undo, or the other way. False if there is nothing."""
        source, other = (self.future, self.past) if redo else (self.past, self.future)
        if not source:
            return False
        other.append((dict(self.values), [list(m) for m in self.mods]))
        self.values, self.mods = source.pop()
        self.tag = None
        self.send_all()
        return True

    def set(self, name, value):
        p = BY_ID[name]
        value = min(max(value, p["min"]), p["max"])
        self.values[name] = value if smooth(p) else float(round(value))
        self.send("p %s %.6g" % (name, self.values[name]))

    def part(self, name):
        return part(BY_ID[name], self.values[name])

    def find(self, source, target):
        return next((m for m in self.mods if m[0] == source and m[1] == target), None)

    def connect(self, source, target, amount):
        """Sets how far a source moves a knob; 0 takes the connection away."""
        m, amount = self.find(source, target), min(max(amount, -1.0), 1.0)
        if m and amount:
            m[2] = amount
            self.send("m %d %s %s %.5g" % (self.mods.index(m), source, target, amount))
        elif m:
            self.mods.remove(m)
            self.send_mods()
        elif amount and len(self.mods) < MOST:
            self.mods.append([source, target, amount])
            self.send_mods()

    def dice(self, luck=random):
        """A relative of this sound."""
        for p in PARAMS:
            name = p["id"]
            if name in ("master", "glide", "bend", "velocity") or name.startswith("macro"):
                continue
            if choices(p):
                if name not in ("filter_type", "lfo1_restart", "lfo2_restart") and luck.random() < 0.3:
                    self.values[name] = float(luck.randrange(len(choices(p))))
            elif name.endswith("_semi"):
                if luck.random() < 0.15:
                    self.values[name] = float(luck.choice((-12, 0, 0, 7, 12)))
            elif not name.endswith(("_pan", "_fine")) and luck.random() < 0.6:
                self.values[name] = at(p, part(p, self.values[name]) + luck.gauss(0, 0.14))
        # Never silent, never closed, and not half a minute until it is heard.
        self.values["osc1_level"] = max(self.values["osc1_level"], 0.4)
        self.values["cutoff"] = max(self.values["cutoff"], 250.0)
        self.values["env1_a"] = min(self.values["env1_a"], 1.0)
        for m in self.mods:
            m[2] = min(max(m[2] + luck.gauss(0, 0.08), -1.0), 1.0) or 0.05
        if luck.random() < 0.5 and len(self.mods) < MOST:
            a, b = luck.choice(SOURCES[:3]), luck.choice(("osc1_pos", "osc2_pos", "cutoff", "osc1_detune", "reso"))
            if not self.find(a, b):
                self.mods.append([a, b, luck.choice((-0.3, 0.2, 0.3, 0.5))])
        self.send_all()


def name_for(taken, luck=random):
    """A name nobody has to type."""
    while True:
        name = "%s %s" % (luck.choice(FIRST), luck.choice(SECOND))
        if name not in taken:
            return name
