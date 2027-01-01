"""The pictures: a live one for each thumbstick, the knobs, and the strip of all parts of the sound.

One rule holds everywhere: what is cyan belongs to the left stick, what is orange to the right one.
"""

import json
import math
import subprocess

import patch
from patch import BY_ID, TARGETS
from sound import ENGINE

BG, PANEL, RAISED, TRACK = (12, 14, 21), (21, 24, 35), (34, 39, 56), (50, 57, 80)
TEXT, SOFT, DIM = (240, 243, 252), (186, 194, 218), (128, 138, 168)
LEFT, RIGHT, RED, GOOD = (72, 214, 255), (255, 158, 74), (255, 92, 98), (120, 226, 150)
SOURCE = {"env2": ((196, 240, 92), "Env 2"), "lfo1": ((178, 140, 255), "LFO 1"), "lfo2": ((255, 116, 190), "LFO 2"),
          "velocity": ((226, 231, 246), "Velocity"), "macro1": (LEFT, "Macro 1"), "macro2": (LEFT, "Macro 2"),
          "macro3": (RIGHT, "Macro 3"), "macro4": (RIGHT, "Macro 4")}
WAVES = json.loads(subprocess.check_output([ENGINE, "--waves"]).decode("utf-8"))

# page: name on the strip, color, and what each stick does (across, up and down). "@": not a setting, see App.axis().
PAGES = (("Play", "PLAY", TEXT, ("macro1", "macro2"), ("macro3", "macro4")),
         ("Osc 1", "OSC 1", TEXT, ("osc1_wave", "osc1_pos"), ("osc1_width", "osc1_detune")),
         ("Osc 2", "OSC 2", TEXT, ("osc2_wave", "osc2_pos"), ("osc2_width", "osc2_detune")),
         ("Mix", "MIX", TEXT, ("@channel", "@level"), ("glide", "master")),
         ("Filter", "FILTER", TEXT, ("cutoff", "reso"), ("key_cutoff", "drive")),
         ("Env 1", "AMP", TEXT, ("env1_a", "env1_d"), ("env1_r", "env1_s")),
         ("Env 2", "ENV 2", SOURCE["env2"][0], ("env2_a", "env2_d"), ("env2_r", "env2_s")),
         ("LFO 1", "LFO 1", SOURCE["lfo1"][0], ("lfo1_rate", "lfo1_shape"), ("@route", "@amount")),
         ("LFO 2", "LFO 2", SOURCE["lfo2"][0], ("lfo2_rate", "lfo2_shape"), ("@route", "@amount")))
SPLIT = {"Play": 200, "Osc 1": 428, "Osc 2": 428, "Mix": 360, "Filter": 428, "Env 1": 308, "Env 2": 308, "LFO 1": 320, "LFO 2": 320}
CHANNELS = (("osc1_level", "Osc 1"), ("osc2_level", "Osc 2"), ("sub_level", "Sub"), ("noise_level", "Noise"))
STAGE, KNOBS, HINTS, STRIP = 42, 252, 370, 398          # where each part begins


def mix(a, b, x):
    return tuple(int(p + (q - p) * x) for p, q in zip(a, b))


def short(name):
    """A target's name, short enough to stand under a knob."""
    p = BY_ID[name]
    return p["label"].replace("Position", "Pos") + (" " + name[3] if name.startswith("osc") else "")


# ---------------------------------------------------------------- shapes, as points
def wave(table, pos):
    frames = WAVES[int(table)]
    x = min(max(pos, 0.0), 1.0) * (len(frames) - 1)
    a, b, part = frames[int(x)], frames[min(int(x) + 1, len(frames) - 1)], x - int(x)
    return [p + (q - p) * part for p, q in zip(a, b)]


def wave_line(values, x, y, w, h):
    """y: the middle. h: how far it goes from there."""
    step = w / float(len(values) - 1)
    return [(x + i * step, y - v * h / 100.0) for i, v in enumerate(values)]


RATIOS = [900 ** (i / 71.0) * 20 for i in range(72)]


def filter_line(kind, cutoff, reso, x, y, w, h):
    """The filter's answer from 20 Hz to 18 kHz, from +20 to -44 dB. The same formulas as in the engine."""
    fc = 20 * 900 ** cutoff
    k1, k2 = (1.85 - 0.9 * reso if kind == 2 else 1.42 - 1.38 * reso), 0.77 - 0.72 * reso
    out = []
    for i, f in enumerate(RATIOS):
        r = f / fc
        a = (1 - r * r) ** 2
        gain = 1 / (a + (k1 * r) ** 2)
        if kind == 2:
            gain /= a + (k2 * r) ** 2
        elif kind == 3:
            gain *= r * r
        elif kind == 4:
            gain *= r ** 4
        db = 10 * math.log10(gain + 1e-9) if kind else 0
        out.append((x + w * i / 71.0, y + h * min(max((20 - db) / 64.0, 0), 1)))
    return out


def envelope(a, d, s, r, x, y, w, h):
    """All of it in one line, for the strip. a, d and r as places of their knobs."""
    low, top = y + h, y
    sus = low - h * s
    x1 = x + 1 + a * w * 0.3
    x2 = x1 + 2 + d * w * 0.3
    x3 = x2 + w * 0.12
    x4 = x3 + 2 + r * w * 0.24
    points = [(x, low), (x1, top)] + [(x1 + (x2 - x1) * t / 5.0, sus + (top - sus) * (1 - t / 5.0) ** 3) for t in range(1, 6)]
    return points + [(x3, sus)] + [(x3 + (x4 - x3) * t / 5.0, low + (sus - low) * (1 - t / 5.0) ** 3) for t in range(1, 6)]


STEPS = (0.3, -0.7, 0.9, -0.2, 0.55, -0.95, 0.1, 0.7)


def lfo(shape, x):
    if shape == 0:
        return math.sin(2 * math.pi * x)
    if shape == 1:
        return 4 * x if x < 0.25 else 2 - 4 * x if x < 0.75 else 4 * x - 4
    if shape == 2:
        return 1 - 2 * x
    if shape == 3:
        return 1.0 if x < 0.5 else -1.0
    return STEPS[min(int(x * 8), 7)]


def lfo_line(shape, x, y, w, h, n=64):
    points = []
    for i in range(n + 1):
        v, before = lfo(shape, min(i / float(n), 0.9999)), points[-1][1] if points else None
        if before is not None and abs(y - v * h - before) > h * 0.35:       # straight up or down
            points.append((x + w * i / float(n), before))
        points.append((x + w * i / float(n), y - v * h))
    return points


# ---------------------------------------------------------------- the painter
class Painter:
    """Draws an App. Nothing in here changes the sound."""

    def __init__(self, app):
        self.app, self.s, self.trail = app, app.screen, []

    def value(self, name):
        """A knob's place, with modulation while something sounds."""
        now = self.app.now
        return now[TARGETS.index(name)] if now and name in TARGETS else self.app.patch.part(name)

    # ------------------------------------------------------------ small things
    def chip(self, x, y, letter, color=SOFT, text=BG):
        """A button. Gives the place after it."""
        w = max(20, self.s.measure(letter, 13, True) + 12)
        self.s.box(x, y, w, 20, color, 10)
        self.s.text(x + w / 2, y + 2, letter, 13, text, True, 1)
        return x + w

    def handle(self, x, y, color, live):
        """What a stick holds."""
        self.s.disc(x, y, 7, color, 255, 16 if live else 9)
        self.s.disc(x, y, 3.2, BG)

    def knob(self, cx, cy, r, place, color, zero=0.0):
        """Value as an arc, and a hand."""
        s = self.s
        s.disc(cx, cy, r * 0.76, RAISED)
        s.arc(cx, cy, r, 0.375, 1.125, TRACK, 3.5)
        if abs(place - zero) > 0.004:
            s.arc(cx, cy, r, 0.375 + 0.75 * zero, 0.375 + 0.75 * place, color, 3.5)
        a = 2 * math.pi * (0.375 + 0.75 * place)
        s.line([(cx + math.cos(a) * r * 0.25, cy + math.sin(a) * r * 0.25), (cx + math.cos(a) * r * 0.66, cy + math.sin(a) * r * 0.66)], color, 3)

    def rings(self, cx, cy, r, name, step=4.5, width=3.0):
        """Around the knob: how far each source moves it, in the source's color."""
        place = self.app.patch.part(name)
        for source, target, amount in self.app.patch.mods:
            if target == name:
                low = place - abs(amount) if source in patch.BOTH_WAYS else place
                high = place + abs(amount) if source in patch.BOTH_WAYS else place + amount
                self.s.arc(cx, cy, r, 0.375 + 0.75 * min(max(low, 0), 1), 0.375 + 0.75 * min(max(high, 0), 1), SOURCE[source][0], width)
                r += step

    def live_dot(self, cx, cy, r, name, size=3.5):
        if self.app.now and name in TARGETS and any(m[1] == name for m in self.app.patch.mods):
            a = 2 * math.pi * (0.375 + 0.75 * self.value(name))
            self.s.disc(cx + math.cos(a) * r, cy + math.sin(a) * r, size, TEXT, 255, 4)

    # ------------------------------------------------------------ everything
    def draw(self):
        app, s = self.app, self.s
        if app.guide:
            self.guide()
            s.show()
            return
        page = PAGES[app.page]
        widths = (SPLIT[page[0]], 200 if page[0] == "Play" else 616 - SPLIT[page[0]])
        if s.keys.get("frame") != page[0]:
            s.keys.pop("still", None)
        s.area("frame", page[0], 0, 0, 640, KNOBS, BG, lambda: self.frame(page, widths))
        static = getattr(self, "still_" + page[0].split()[0].lower(), None)
        if static:
            static(page[0])
        cells = app.row()
        wide = min(624 // max(len(cells), 1), 84)
        x0 = (640 - wide * len(cells)) // 2
        s.area("rest", (page[0], len(cells)), 0, KNOBS, 640, HINTS - KNOBS, BG, lambda: None)
        if s.keys.get("cells") != (page[0], len(cells)):
            s.keys["cells"] = (page[0], len(cells))
            for i in range(12):
                s.keys.pop(("cell", i), None)
        for i, cell in enumerate(cells):
            self.cell(i, cell, x0 + i * wide, wide, page)
        self.strip()
        self.hints()
        s.begin()
        self.bar()
        for side, w, x in ((0, widths[0], 8), (1, widths[1], 632 - widths[1])):
            self.head(side, x, page)
        getattr(self, "live_" + page[0].split()[0].lower())(page[0], widths)
        for i, cell in enumerate(cells):
            if cell[0] == "p":              # where it really is just now
                self.live_dot(x0 + i * wide + wide // 2, KNOBS + 54, 24, cell[1])
        if app.wheel:
            self.wheel()
        elif app.list:
            self.list()
        text = app.notice[0] if app.clock() < app.notice[1] else app.engine.error
        if text:
            bad = text == app.engine.error
            s.box(40, 216, 560, 36, RED if bad else RIGHT, 10)
            s.text(320, 224, text, 16, BG, True, 1)
        s.show()

    def frame(self, page, widths):
        s = self.s
        s.fill(0, 0, 640, 36, PANEL)
        for side, w, x in ((0, widths[0], 8), (1, widths[1], 632 - widths[1])):
            color = (LEFT, RIGHT)[side]
            s.box(x, STAGE, w, KNOBS - STAGE - 8, PANEL, 10, 255, mix(PANEL, color, 0.4))
            s.disc(x + 21, STAGE + 21, 12, color)
            s.text(x + 21, STAGE + 12, "LR"[side], 15, BG, True, 1)

    def head(self, side, x, page):
        """Which way the stick changes what, and to what."""
        app, s = self.app, self.s
        color, held = (LEFT, RIGHT)[side], app.input.axes[side * 2:side * 2 + 2] if not (app.wheel or app.list) else (0, 0)
        for i, (arrow, what) in enumerate(zip("\u2194\u2195", page[3 + side])):
            label, value = app.described(what)
            on = bool(held[i])
            y = STAGE + 4 + i * 17
            s.text(x + 39, y, arrow, 15, color, True)
            s.text(x + 56, y, label, 14, color if on else DIM, on)
            s.text(x + 62 + s.measure(label, 14, on), y, value, 14, TEXT if on else SOFT, on)

    def bar(self):
        """The top: the sound's name, and how the engine is doing."""
        app, s = self.app, self.s
        load, _, voices, lost, devices, _, level = (app.engine.status + [0.0] * 7)[:7]
        x = self.chip(10, 8, "Y") + 8
        name = app.settings["preset"] + (" *" if app.patch.changed else "")
        s.text(x, 6, name, 19, TEXT, True)
        x += s.measure(name, 19, True) + 12
        if app.latched:
            s.box(x, 8, 52, 20, GOOD, 10)
            s.text(x + 26, 10, "HELD", 13, BG, True, 1)
        lit = app.clock() - app.midi_at < 0.15
        s.disc(624, 18, 4.5, GOOD if lit else TRACK, 255, 6 if lit else 0)
        s.text(612, 10, "USB MIDI" if devices else "Wi-Fi MIDI" if app.settings["network"] else "MIDI", 13, SOFT if lit else DIM, align=2)
        s.text(520, 10, "%d%%" % (load * 100), 13, RED if load > 0.8 else DIM, align=2)
        s.text(484, 10, "CPU", 13, DIM, align=2)
        most = min(int(app.settings["voices"]), 16)
        for i in range(most):           # a light for each voice
            s.fill(450 - (most - i) * 7, 14, 5, 9, GOOD if i < voices else TRACK)
        s.fill(0, 36, 640 * min(level, 1), 2, RED if level > 0.97 else GOOD)

    def cell(self, i, cell, x, w, page):
        """One knob with its name and value."""
        app, s, on = self.app, self.s, app_selected(self.app, i)
        cx, cy = x + w // 2, KNOBS + 54
        if cell[0] == "p":
            p, name = BY_ID[cell[1]], cell[1]
            value = app.patch.values[name]
            label, text, place = app.label(name), patch.words(p, value), app.patch.part(name)
            zero = -p["min"] / (p["max"] - p["min"]) if p["min"] < 0 < p["max"] else 0.0
            mods = tuple(tuple(m) for m in app.patch.mods if m[1] == name)
        elif cell[0] == "+":
            return self.plus(i, cell, x, w, on)
        else:
            source, name = cell[1], cell[2]
            amount = (app.patch.find(source, name) or (0, 0, 0))[2]
            label, text, place, zero, mods = short(name), "%+.0f%%" % (amount * 100), 0.5 + amount / 2, 0.5, ()

        def paint():
            if on:
                s.box(x + 1, KNOBS, w - 2, 112, RAISED, 9, 130, TEXT)
            s.text(cx, KNOBS + 2, label, 14, TEXT if on else SOFT, on, 1)
            color = SOURCE[cell[1]][0] if cell[0] == "m" else TEXT if on else SOFT
            self.knob(cx, cy, 24, place, color, zero)
            if cell[0] == "p":
                self.rings(cx, cy, 29, name, 3.4, 2.6)
            s.text(cx, KNOBS + 91, text, 14, TEXT if on else DIM, on, 1)
            for side in (0, 1):         # the stick that turns it, and which way
                for arrow, what in zip("\u2194\u2195", page[3 + side]):
                    if cell[0] == "p" and what == name:
                        s.text(cx, cy + 13, arrow, 15, (LEFT, RIGHT)[side], True, 1)
        s.area(("cell", i), (cell, label, value if cell[0] == "p" else place, mods, on), x, KNOBS, w, 114, BG, paint)

    def plus(self, i, cell, x, w, on):
        """Where a knob would be if this source moved one more."""
        s, tint = self.s, SOURCE[cell[1]][0]

        def paint():
            if on:
                s.box(x + 1, KNOBS, w - 2, 112, RAISED, 9, 130, TEXT)
            cx, cy = x + w // 2, KNOBS + 54
            s.text(cx, KNOBS + 2, "Connect", 14, TEXT if on else SOFT, on, 1)
            s.arc(cx, cy, 24, 0, 1, tint if on else mix(BG, tint, 0.5), 2)
            s.fill(cx - 9, cy - 1, 19, 3, tint)
            s.fill(cx - 1, cy - 9, 3, 19, tint)
            s.text(cx, KNOBS + 91, "press A", 14, TEXT if on else DIM, on, 1)
        s.area(("cell", i), (cell, on), x, KNOBS, w, 114, BG, paint)

    def hints(self):
        app, s = self.app, self.s
        down = app.input.down
        if app.wheel:
            hints = (("\u2190\u2192", "source"), ("\u2191\u2193", "how far"), ("X", "disconnect"), ("A", "done"), ("B", "cancel"))
        elif app.list:
            hints = (("\u2191\u2193", "choose"), ("A", app.list.get("go", "OK")), ("B", "back"), ("R2", "play"))
        elif "r2" in down:
            hints = (("A", "keep it playing"), ("\u2191\u2193", "octave: C%d" % (app.key // 12 - 1)), ("\u2190\u2192", "chord: %s" % app.chord_name()))
        elif "l2" in down:
            hints = (("L2", "fine steps"), ("B", "redo"))
        elif PAGES[app.page][0] == "Play":
            hints = (("R2", "play"), ("X", "surprise me"), ("A", "connect"), ("B", "undo"), ("SELECT", "guide"), ("START", "menu"))
        else:
            hints = (("R2", "play"), ("A", "connect"), ("X", "reset"), ("B", "undo"), ("L1 R1", "part"), ("SELECT", "guide"))

        def paint():
            total = sum(max(20, s.measure(a, 13, True) + 12) + 6 + s.measure(b, 14) + 13 for a, b in hints) - 13
            x = (640 - total) // 2
            for a, b in hints:
                x = self.chip(x, HINTS + 2, a, TRACK, TEXT) + 6
                s.text(x, HINTS + 3, b, 14, SOFT)
                x += s.measure(b, 14) + 13
        s.area("hints", hints, 0, HINTS, 640, STRIP - HINTS, BG, paint)

    # ------------------------------------------------------------ the strip of parts
    def strip(self):
        app, s, v = self.app, self.s, self.app.patch.values
        s.area("strip", 0, 0, STRIP, 640, 480 - STRIP, BG, lambda: None)
        for i, (page, label, color, _, _) in enumerate(PAGES):
            on, x, y = i == app.page, 6 + i * 70, STRIP + 2
            pre = page[:3].lower() + page[-1]
            quiet = False
            if page[:3] == "Osc":
                key = (v[pre + "_wave"], round(v[pre + "_pos"], 2))
                quiet = v[pre + "_level"] < 0.01 and not any(m[1] == pre + "_level" for m in app.patch.mods)
            elif page == "Mix":
                key = tuple(round(v[c], 2) for c, _ in CHANNELS)
            elif page == "Filter":
                key = (v["filter_type"], round(app.patch.part("cutoff"), 2), round(v["reso"], 2))
                quiet = not v["filter_type"]
            elif page[:3] == "Env":
                key = tuple(round(app.patch.part(pre + k), 2) for k in ("_a", "_d", "_s", "_r"))
                quiet = page == "Env 2" and not any(m[0] == "env2" for m in app.patch.mods)
            elif page[:3] == "LFO":
                key = (v[pre + "_shape"],)
                quiet = not any(m[0] == pre for m in app.patch.mods)
            else:
                key = tuple(round(v["macro%d" % n], 2) for n in range(1, 5))

            def paint():
                ink = mix(PANEL, color, 0.45) if quiet else color if on or color != TEXT else SOFT
                s.box(x, y, 68, 76, RAISED if on else PANEL, 8, 255, TEXT if on else None)
                s.text(x + 34, y + 56, label, 13, TEXT if on else mix(PANEL, DIM, 0.6) if quiet else DIM, True, 1)
                px, py, w, h = x + 9, y + 11, 50, 40
                if page[:3] == "Osc":
                    s.line(wave_line(wave(*key)[::2], px, py + h / 2, w, h / 2), ink)
                elif page == "Mix":
                    for n, part in enumerate(key):
                        s.fill(px + 3 + n * 12, py, 8, h, TRACK)
                        s.fill(px + 3 + n * 12, py + h * (1 - part), 8, h * part, ink)
                elif page == "Filter":
                    s.line(filter_line(int(key[0]), key[1], key[2], px, py, w, h)[::3], ink)
                elif page[:3] == "Env":
                    s.line(envelope(*(key + (px, py, w, h))), ink)
                elif page[:3] == "LFO":
                    s.line(lfo_line(key[0], px, py + h / 2, w, h / 2 - 1, 32), ink)
                else:
                    for n, tint in ((0, LEFT), (1, RIGHT)):
                        s.box(px - 2 + n * 28, py + 7, 26, 26, TRACK, 5)
                        s.disc(px + 2 + n * 28 + key[n * 2] * 18, py + 29 - key[n * 2 + 1] * 18, 3.5, tint)
            s.area(("tile", i), (on, quiet, key), x, y, 68, 76, BG, paint)

    # ------------------------------------------------------------ oscillators
    TERRAIN = (8 + 14, STAGE + 176, 300, 5.4, 7.2, 21)        # x, y of the first wave, width, how far back each next one, height

    def _terrain(self, values, depth):
        x, y, w, dx, dy, h = self.TERRAIN
        return wave_line(values, x + depth * dx * 1.0, y - depth * dy, w, h)

    def still_osc(self, page):
        pre, s = page[:3].lower() + page[-1], self.s
        table = int(self.app.patch.values[pre + "_wave"])

        def paint():
            for f in range(15, -1, -1):
                line = self._terrain(WAVES[table][f], f)
                s.under(line, line[0][1] + 24, PANEL, 255, 255)
                s.line(line, mix(PANEL, LEFT, 0.55 - 0.022 * f), 1.3)
            s.text(426, STAGE + 180, patch.choices(BY_ID[pre + "_wave"])[table], 15, SOFT, True, 2)
        s.area("still", (page[:3], table), 12, STAGE + 42, 420, KNOBS - STAGE - 54, PANEL, paint)

    def live_osc(self, page, widths):
        app, s, pre = self.app, self.s, page[:3].lower() + page[-1]
        v = app.patch.values
        place, now = app.patch.part(pre + "_pos"), self.value(pre + "_pos")
        if abs(now - place) > 0.004:
            s.line(self._terrain(wave(v[pre + "_wave"], place), place * 15), LEFT, 1.6, 0, 120)
        line = self._terrain(wave(v[pre + "_wave"], now), now * 15)
        s.under(line, line[0][1], LEFT, 70, 20)
        s.line(line, mix(LEFT, TEXT, 0.35), 2.6, 7)
        x, y, w, dx, dy, _ = self.TERRAIN       # the rail, from the first wave to the last
        s.line([(x + w + 12, y), (x + w + 12 + 15 * dx, y - 15 * dy)], TRACK, 3)
        self.handle(x + w + 12 + place * 15 * dx, y - place * 15 * dy, LEFT, app.input.axes[1])
        # Unison: each voice at its place between the speakers, and above or below the note.
        x, w = 632 - widths[1], widths[1]
        cx, cy, rx, ry = x + w / 2, STAGE + 122, w / 2 - 30, 60
        count, width, detune = int(v[pre + "_unison"]), v[pre + "_width"], self.value(pre + "_detune")
        s.fill(x + 14, cy, w - 28, 1, TRACK)
        s.fill(cx, cy - ry, 1, 2 * ry, TRACK)
        s.text(x + 9, cy - 9, "L", 13, DIM, True)
        s.text(x + w - 9, cy - 9, "R", 13, DIM, True, 2)
        for u in range(count):
            side = 2.0 * u / (count - 1) - 1 if count > 1 else 0.0
            px, py = cx + (-side if u & 1 else side) * width * rx, cy - side * detune * ry
            s.line([(cx, cy), (px, py)], RIGHT, 1.5, 0, 90)
            s.disc(px, py, 5, RIGHT, 255, 8)
        s.text(cx, STAGE + 184, "%d voices" % count if count > 1 else "1 voice: turn Voices up", 13, DIM, False, 1)

    # ------------------------------------------------------------ mix
    def live_mix(self, page, widths):
        app, s = self.app, self.s
        for i, (name, label) in enumerate(CHANNELS):
            x, on = 24 + i * 84, i == app.channel
            place, now = app.patch.part(name), self.value(name)
            if on:
                s.box(x - 6, STAGE + 42, 78, 154, RAISED, 8, 255, LEFT)
            s.box(x + 8, STAGE + 52, 50, 112, BG, 6)
            if now > 0.01:
                s.box(x + 8, STAGE + 164 - 112 * now, 50, max(112 * now, 4), LEFT if on else mix(PANEL, LEFT, 0.55), 6 if now > 0.12 else 2)
            if on:
                self.handle(x + 33, STAGE + 164 - 112 * place, LEFT, app.input.axes[1])
            s.text(x + 33, STAGE + 172, label, 14, TEXT if on else DIM, on, 1)
        # Volume: bars that light up with the sound, as far as the volume lets them.
        x, w, level = 632 - widths[1] + 16, widths[1] - 32, app.level
        volume = app.patch.part("master")
        for i in range(20):
            h, at = 26 + i * 4.6, (i + 0.5) / 20
            color = mix(PANEL, RIGHT, 0.45) if at <= volume else TRACK
            if at <= level:
                color = RED if at > 0.95 else GOOD
            s.box(x + i * w / 20.0, STAGE + 182 - h, w / 20.0 - 3, h, color, 2)
        self.handle(x + volume * w, STAGE + 182 - 26 - volume * 92, RIGHT, app.input.axes[3])

    # ------------------------------------------------------------ filter
    PLOT = (20, STAGE + 46, 404, 142)

    def still_filter(self, page):
        x, y, w, h = self.PLOT

        def paint():
            for hz, label in ((100, "100"), (1000, "1k"), (10000, "10k")):
                at = x + w * math.log(hz / 20.0) / math.log(900)
                self.s.fill(at, y, 1, h, TRACK)
                self.s.text(at + 4, y, label, 13, DIM)
            self.s.fill(x, y + h * 20 // 64, w, 1, TRACK)
        self.s.area("still", "filter", x - 4, y - 2, w + 8, h + 10, PANEL, paint)

    def live_filter(self, page, widths):
        app, s, v = self.app, self.s, self.app.patch.values
        x, y, w, h = self.PLOT
        kind = int(v["filter_type"])
        if app.now and app.engine.bars:
            for i, bar in enumerate(app.engine.bars.split()):
                size = int(bar) * h // 110
                if size > 1:
                    s.fill(x + i * w / 48.0, y + h - size, w / 48.0 - 2, size, LEFT, 62)
        place, reso = app.patch.part("cutoff"), v["reso"]
        now, rnow = self.value("cutoff"), self.value("reso")
        if kind and (abs(now - place) > 0.004 or abs(rnow - reso) > 0.004):
            s.line(filter_line(kind, place, reso, x, y, w, h), LEFT, 1.6, 0, 110)
        line = filter_line(kind, now, rnow, x, y, w, h)
        s.under(line, y + h, LEFT, 80 if kind else 25, 5)
        s.line(line, mix(LEFT, TEXT, 0.35) if kind else DIM, 2.8, 7 if kind else 0)
        if kind:
            self.handle(x + w * place, filter_line(kind, place, reso, x, y, w, h)[int(place * 71)][1], LEFT, any(app.input.axes[:2]))
        else:
            s.text(x + w / 2, y + 74, "The filter is off. Turn Type.", 15, SOFT, True, 1)
        # Drive: how loud it comes out for how loud it goes in.
        x, w = 632 - widths[1] + 16, widths[1] - 32
        cy, drive = STAGE + 118, self.value("drive")
        s.fill(x, cy, w, 1, TRACK)
        s.fill(x + w / 2, cy - 66, 1, 132, TRACK)
        push = 1 + 9 * drive * drive

        def bent(a):
            a = min(max(a * push, -3), 3)
            return a * (27 + a * a) / (27 + 9 * a * a) if drive > 0.001 else a
        scale = 60 / max(bent(1.2), 0.01)
        line = [(x + w * i / 32.0, cy - bent((i - 16) / 16.0 * 1.2) * scale) for i in range(33)]
        s.line([(x, cy + 60), (x + w, cy - 60)], TRACK, 1.2)
        s.line(line, RIGHT, 2.6, 6)
        spot = (0.5 - 0.5 * app.patch.part("drive")) * 32
        self.handle(line[32 - int(spot)][0], line[32 - int(spot)][1], RIGHT, app.input.axes[3])

    # ------------------------------------------------------------ envelopes
    def live_env(self, page, widths):
        app, s, pre = self.app, self.s, page[:3].lower() + page[-1]
        v, part = app.patch.values, app.patch.part
        tint = PAGES[app.page][2] if page == "Env 2" else SOFT
        y, h = STAGE + 54, 124
        low, sus = y + h, y + h * (1 - v[pre + "_s"])
        x, w = 22, widths[0] - 28
        x1 = x + 4 + part(pre + "_a") * w * 0.5
        x2 = x1 + 6 + part(pre + "_d") * w * 0.42
        fall = [(x1 + (x2 - x1) * t / 16.0, sus + (y - sus) * (1 - t / 16.0) ** 3) for t in range(17)]
        line = [(x, low), (x1 - 0.5, y)] + fall + [(x + w, sus)]
        s.fill(x, low, w, 1, TRACK)
        s.under(line, low, tint, 60, 8)
        s.line(line, tint, 2.6, 6)
        rx, rw = 632 - widths[1] + 6, widths[1] - 28
        x3 = rx + rw * 0.2
        x4 = x3 + 6 + part(pre + "_r") * rw * 0.74
        gone = [(x3 + (x4 - x3) * t / 16.0, low + (sus - low) * (1 - t / 16.0) ** 3) for t in range(17)]
        s.fill(rx, low, rw, 1, TRACK)
        s.under([(rx, sus)] + gone, low, tint, 60, 8)
        s.line([(rx, sus)] + gone, tint, 2.6, 6)
        s.text(x3, low + 4, "key up", 13, DIM, False, 1)
        s.fill(x3, sus, 1, low - sus, TRACK)
        s.text(x1, low + 4, patch.words(BY_ID[pre + "_a"], v[pre + "_a"]), 13, LEFT, False, 1 if x1 > 50 else 0)
        s.text(x2 + 6, low + 4, patch.words(BY_ID[pre + "_d"], v[pre + "_d"]), 13, LEFT) if x2 - x1 > 46 else None
        s.text(x4, low + 4, patch.words(BY_ID[pre + "_r"], v[pre + "_r"]), 13, RIGHT, False, 1) if x4 - x3 > 60 else None
        s.disc(x2, sus, 4, LEFT, 150)
        s.disc(x4, low, 4, RIGHT, 150)
        self.handle(x1, y, LEFT, any(app.input.axes[:2]))
        self.handle(x3, sus, RIGHT, any(app.input.axes[2:]))
        if app.live:                    # where the newest note is
            stage, value = app.live[0 if pre == "env1" else 2], app.live[1 if pre == "env1" else 3] / 1000.0
            s_, at = v[pre + "_s"], None
            if stage == 1:
                at = (x + (x1 - x) * value, low - h * value)
            elif stage == 2:
                over = min(max((value - s_) / max(1 - s_, 0.001), 0), 1)
                t = 1 - over ** (1 / 3.0)
                at = (x1 + (x2 - x1) * t, low - h * value) if t < 0.9 else (x + w, low - h * value)
            elif stage == 3:
                t = 1 - min(max(value / max(s_, 0.001), 0), 1) ** (1 / 3.0)
                at = (x3 + (x4 - x3) * t, low - h * min(value, s_ or value))
            if at:
                s.disc(at[0], at[1], 5, TEXT, 255, 12)

    # ------------------------------------------------------------ LFOs
    def live_lfo(self, page, widths):
        app, s, pre = self.app, self.s, page[:3].lower() + page[-1]
        tint, shape = PAGES[app.page][2], int(app.patch.values[pre + "_shape"])
        x, w, mid, h = 24, widths[0] - 62, STAGE + 118, 62
        s.fill(x, mid, w, 1, TRACK)
        line = lfo_line(shape, x, mid, w, h)
        s.under(line, mid, tint, 50, 10)
        s.line(line, tint, 2.8, 7)
        rail = x + w + 24
        s.line([(rail, mid - h), (rail, mid + h)], TRACK, 4)
        value = 0.0
        if app.live:
            at = 4 if pre == "lfo1" else 6
            phase, value = app.live[at] / 1000.0, app.live[at + 1] / 1000.0
            if shape < 4:
                s.disc(x + w * phase, mid - value * h, 6, TEXT, 255, 12)
        s.disc(rail, mid - value * h, 7, tint, 255, 10)
        # What it moves.
        x, w = 632 - widths[1] + 12, widths[1] - 24
        routes = app.routes(pre)
        if not routes:
            s.text(x + w / 2, STAGE + 96, "It moves nothing yet.", 15, SOFT, True, 1)
            self.chip(x + w / 2 - 58, STAGE + 122, "A", TRACK, TEXT)
            s.text(x + w / 2 - 32, STAGE + 123, "connect it", 15, SOFT)
            return
        first = min(max(app.route - 3, 0), max(len(routes) - 4, 0))
        for i, (_, target, amount) in enumerate(routes[first:first + 4]):
            y, on = STAGE + 44 + i * 39, first + i == app.route
            if on:
                s.box(x - 4, y, w + 8, 37, RAISED, 7, 255, RIGHT)
            s.text(x + 4, y + 2, patch.title(target), 14, TEXT if on else SOFT, on)
            s.text(x + w - 4, y + 2, "%+.0f%%" % (amount * 100), 14, TEXT if on else DIM, on, 2)
            mid_x, half = x + w / 2, w / 2 - 8
            s.fill(mid_x - half, y + 26, 2 * half, 4, TRACK)
            s.fill(mid_x - abs(amount) * half, y + 26, 2 * abs(amount) * half, 4, mix(PANEL, tint, 0.7))
            s.disc(mid_x + value * amount * half, y + 28, 5, RIGHT if on else tint, 255, 6)

    # ------------------------------------------------------------ playing
    def live_play(self, page, widths):
        app, s = self.app, self.s
        for side in (0, 1):
            color, x = (LEFT, RIGHT)[side], 8 if side == 0 else 432
            px, py, size = x + 36, STAGE + 44, 128
            s.box(px - 6, py - 2, size + 12, size + 8, BG, 8)
            for n in range(1, 4):
                s.fill(px + size * n // 4, py, 1, size, PANEL)
                s.fill(px, py + size * n // 4, size, 1, PANEL)
            a, b = app.macro(1 + side * 2), app.macro(2 + side * 2)
            dx, dy = px + a * size, py + (1 - b) * size
            s.fill(dx, py, 1, size, color, 110)
            s.fill(px, dy, size, 1, color, 110)
            self.handle(dx, dy, color, any(app.input.axes[side * 2:side * 2 + 2]))
            end = self.chip(x + 12, STAGE + 181, ("L3", "R3")[side], TRACK, TEXT)
            s.text(end + 6, STAGE + 182, "springs back" if app.settings["spring"][side] else "stays there", 14, SOFT)
        # The sound itself, bent around a circle. Three turns of the wave, so it closes.
        cx, cy = 320, STAGE + 100
        points, top = app.wave_now()
        if points:
            self.trail = [points] + self.trail[:3]
        elif self.trail:
            self.trail = self.trail[:-1]
        bright = self.value("cutoff")
        color = mix(RIGHT, LEFT, bright)
        base = 46 + 8 * min(app.level, 1)
        for age in range(len(self.trail) - 1, -1, -1):
            ring = []
            for i, v in enumerate(self.trail[age] + self.trail[age][:1]):
                c, sn = CIRCLE[i]
                r = base + age * 7 + v * 24
                ring.append((cx + c * r, cy + sn * r))
            if age == 0:
                s.line(ring, mix(color, TEXT, 0.3), 2.8, 9)
            else:
                s.line(ring, color, 1.6, 0, 150 - age * 38)
        if not self.trail:              # silent: the wave it would start with
            v = app.patch.values
            pre = "osc1" if v["osc1_level"] >= v["osc2_level"] else "osc2"
            still = wave(v[pre + "_wave"], app.patch.part(pre + "_pos"))
            ring = [(cx + CIRCLE[i][0] * (54 + still[i * 2 % 64] * 0.12), cy + CIRCLE[i][1] * (54 + still[i * 2 % 64] * 0.12)) for i in range(97)]
            s.line(ring, mix(PANEL, color, 0.6), 2.2)
            self.chip(cx - 14, cy - 18, "R2", TRACK, TEXT)
            s.text(cx, cy + 4, "play", 14, SOFT, False, 1)
        else:
            s.text(cx, cy - 13, app.note_name(), 21, TEXT, True, 1)

    # ------------------------------------------------------------ on top: lists, the wheel, the guide
    def list(self):
        s, box = self.s, self.app.list
        s.box(60, STAGE, 520, HINTS - STAGE - 6, PANEL, 12, 255, TRACK)
        s.text(80, STAGE + 10, box["title"], 18, TEXT, True)
        n, count = len(box["items"]), 9
        first = min(max(box["pick"] - 4, 0), max(n - count, 0))
        for i, (text, right, _) in enumerate(box["items"][first:first + count]):
            y, on = STAGE + 40 + i * 30, first + i == box["pick"]
            if on:
                s.box(70, y, 500, 28, LEFT, 7)
            s.text(84, y + 4, text, 16, BG if on else SOFT, on)
            s.text(556, y + 5, right, 14, BG if on else DIM, on, 2)
        if n > count:
            s.fill(574, STAGE + 40 + 268 * first / n, 3, 268 * count / n, DIM)

    def wheel(self):
        """What moves this knob: sources around, the knob beside."""
        app, s = self.app, self.s
        target, pick = app.wheel["target"], patch.SOURCES[app.wheel["pick"]]
        s.box(20, STAGE - 2, 600, HINTS - STAGE - 2, PANEL, 14, 255, TRACK)
        cx, cy, far = 176, STAGE + 166, 112
        s.text(40, STAGE + 8, "What should move it?", 17, TEXT, True)
        s.disc(cx, cy, 34, RAISED)
        color = SOURCE[pick][0]
        a = -math.pi / 2 + app.wheel["pick"] * math.pi / 4
        s.line([(cx, cy), (cx + math.cos(a) * 68, cy + math.sin(a) * 68)], color, 5, 8)
        s.disc(cx, cy, 20, LEFT)
        s.text(cx, cy - 11, "L", 18, BG, True, 1)
        for i, source in enumerate(patch.SOURCES):
            a = -math.pi / 2 + i * math.pi / 4
            x, y = cx + math.cos(a) * far * 1.02, cy + math.sin(a) * far
            tint, label = SOURCE[source]
            link, on = app.patch.find(source, target), source == pick
            s.box(x - 37, y - 18, 74, 36, tint if on else RAISED, 10, 255, None if on else tint if link else None)
            s.text(x, y - (16 if link else 9), label, 14, BG if on else tint, True, 1)
            if link:
                s.text(x, y, "%+.0f%%" % (link[2] * 100), 13, BG if on else TEXT, False, 1)
        kx, ky = 464, STAGE + 150
        s.text(kx, STAGE + 30, patch.title(target), 18, TEXT, True, 1)
        self.knob(kx, ky, 56, app.patch.part(target), TEXT, 0)
        self.rings(kx, ky, 67, target, 8, 6)
        self.live_dot(kx, ky, 56, target, 6)
        link = app.patch.find(pick, target)
        s.disc(kx - 92, STAGE + 254, 12, RIGHT)
        s.text(kx - 92, STAGE + 245, "R", 15, BG, True, 1)
        s.text(kx - 74, STAGE + 245, "\u2195", 15, RIGHT, True)
        text = "%s moves it %+.0f%%" % (SOURCE[pick][1], link[2] * 100) if link else "push to connect %s" % SOURCE[pick][1]
        s.text(kx - 58, STAGE + 245, text, 15, color if link else SOFT, True)
        if link:
            way = "up and down around the value" if pick in patch.BOTH_WAYS else "from the value, %s" % ("upwards" if link[2] > 0 else "downwards")
            s.text(kx, STAGE + 272, way, 14, DIM, False, 1)

    def guide(self):
        """What every button does on this page."""
        app, s, page = self.app, self.s, PAGES[self.app.page]
        s.clear(BG)
        s.text(24, 14, "Your hands on %s" % {"PLAY": "the sound", "AMP": "the loudness"}.get(page[1], page[1].title().replace("Lfo", "LFO")), 21, TEXT, True)
        s.text(616, 19, "any button: back", 14, DIM, False, 2)
        for x, w, keys in ((20, 292, (("L2", "hold: fine steps"), ("L1", "part before"))), (328, 292, (("R1", "next part"), ("R2", "hold: play")))):
            s.box(x, 52, w, 42, PANEL, 10)
            at = x + 10
            for key, text in keys:
                at = self.chip(at, 63, key, SOFT) + 6
                s.text(at, 64, text, 14, TEXT)
                at += s.measure(text, 14) + 14
        s.box(20, 104, 292, 118, PANEL, 12)
        for dx, dy, w, h in ((-12, -36, 24, 72), (-36, -12, 72, 24)):
            s.box(72 + dx, 163 + dy, w, h, SOFT, 5)
        s.text(126, 126, "\u2190 \u2192  choose a knob", 15, TEXT)
        s.text(126, 150, "\u2191 \u2193  turn it", 15, TEXT)
        s.text(126, 178, "with R2 held: note, chord", 14, DIM)
        s.box(328, 104, 292, 118, PANEL, 12)
        for dx, dy, letter in ((0, -30, "X"), (30, 0, "A"), (0, 30, "B"), (-30, 0, "Y")):
            s.disc(378 + dx, 163 + dy, 14, SOFT)
            s.text(378 + dx, 153 + dy, letter, 16, BG, True, 1)
        for i, (letter, text) in enumerate((("A", "connect a source"), ("B", "undo  (L2+B: redo)"), ("X", "surprise me" if page[0] == "Play" else "reset the knob"), ("Y", "all sounds"))):
            s.text(430, 113 + i * 25, letter, 15, LEFT if letter == "?" else TEXT, True)
            s.text(450, 113 + i * 25, text, 15, TEXT)
        for side, x in ((0, 20), (1, 328)):
            color = (LEFT, RIGHT)[side]
            s.box(x, 232, 292, 118, PANEL, 12, 255, mix(PANEL, color, 0.6))
            s.disc(x + 52, 291, 34, TRACK)
            s.disc(x + 52, 291, 24, color, 255, 10)
            s.text(x + 52, 279, "LR"[side], 20, BG, True, 1)
            for i, (arrow, what) in enumerate(zip("\u2194\u2195", page[3 + side])):
                s.text(x + 104, 246 + i * 26, arrow, 17, color, True)
                s.text(x + 126, 247 + i * 26, app.described(what)[0], 15, TEXT, True)
            s.text(x + 104, 304, "press: stay or spring" if page[0] == "Play" else "press: reset both", 14, DIM)
        s.box(20, 360, 600, 106, PANEL, 12)
        s.arc(60, 412, 20, 0.375, 1.125, TRACK, 3.5)
        s.arc(60, 412, 20, 0.375, 0.75, SOFT, 3.5)
        s.arc(60, 412, 26, 0.6, 0.95, SOURCE["lfo1"][0], 4)
        s.text(104, 374, "A colored ring shows what moves a knob, and how far.", 15, TEXT)
        x = 104
        for name in ("env2", "lfo1", "lfo2", "velocity"):
            s.disc(x + 6, 408, 6, SOURCE[name][0])
            s.text(x + 18, 399, SOURCE[name][1], 14, SOFT)
            x += 96
        x = self.chip(104, 430, "START", SOFT) + 8
        s.text(x, 431, "menu, save, updates", 14, TEXT)
        x = self.chip(330, 430, "SELECT", SOFT) + 8
        s.text(x, 431, "this guide", 14, TEXT)


def app_selected(app, i):
    return i == app.selected()


CIRCLE = [(math.cos(2 * math.pi * i / 96 - math.pi / 2), math.sin(2 * math.pi * i / 96 - math.pi / 2)) for i in range(98)]
