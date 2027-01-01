"""R36S Synth: what the buttons and sticks do. The pictures are in stages.py, the sound comes from engine-ARCH."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
if __name__ == "__main__":
    import update
    update.finish()                     # before anything else is loaded: it may replace all of it

import json
import math
import threading
import time

import patch
import sdl
import update
from patch import BY_ID
from sound import Engine, Mixer
from stages import CHANNELS, PAGES, Painter, short

HERE = os.path.dirname(os.path.realpath(__file__))
DATA = os.environ.get("SYNTH_DATA", HERE)
NAME = "R36S Synth"
SPEEDS = (("Fast, 9 ms", 128), ("Safe, 17 ms", 256), ("Very safe, 35 ms", 512))       # three periods each
CHORDS = (("one note", (0,)), ("octaves", (0, 12)), ("fifth", (0, 7, 12)), ("minor", (0, 3, 7, 12)), ("major", (0, 4, 7, 12)))
NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
PICTURE = 1 / 30.0                      # seconds between two, while something moves


def read_json(name, default, folder=DATA):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


class App:
    def __init__(self, windowed=False):
        self.factory = read_json("presets.json", {}, HERE)
        self.mine = {k: v for k, v in read_json("my-presets.json", {}).items() if isinstance(v, dict)}
        self.settings = {"preset": "Super saw", "values": None, "speed": 0, "voices": 16, "headphones": True, "network": True,
                         "updates": True, "checked": 0, "latest": "", "spring": [False, True], "welcomed": False}
        self.settings.update({k: v for k, v in read_json("settings.json", {}).items()
                              if k in self.settings and (self.settings[k] is None or isinstance(v, type(self.settings[k])) or k == "checked")})
        self.settings["speed"] = min(max(self.settings["speed"], 0), len(SPEEDS) - 1)
        self.page, self.picks, self.channel, self.route = 0, {}, 0, 0
        self.list, self.wheel, self.guide, self.running = None, None, not self.settings["welcomed"], True
        self.key, self.chord, self.playing, self.latched = 48, 0, (), False
        self.springs = [0.0] * 4        # how far each macro is pushed right now, where a stick springs back
        self.flicked = [0.0] * 4        # when a stick that goes step by step may step again
        self.notice, self.shown, self.midi_at, self.messages, self.level = ("", 0), None, 0, 0, 0.0
        self.now, self.live, self.seen, self.fresh_at = None, None, "", 0
        self.began, self.drawn, self.moved, self.times = 0.0, 0.0, time.monotonic(), [0, 0.0, 0.0]
        self.turned, self.engine = [], None
        self.patch = patch.Patch(lambda line: self.engine and self.engine.send(line))
        self.patch.put(self.settings["values"] if isinstance(self.settings["values"], dict) else self.presets().get(self.settings["preset"], {}))
        self.patch.changed = isinstance(self.settings["values"], dict)
        self.mixer = Mixer(self.settings["headphones"])
        self.screen = sdl.Screen(NAME, os.path.join(HERE, "fonts"), windowed)
        self.input = sdl.Input(self.screen)
        self.painter = Painter(self)
        self.start_engine()
        result = os.environ.pop("SYNTH_UPDATE", "")
        if result:
            self.say("This is version %s now." % update.current() if result == "updated" else "The new version did not start. This is the old one.", 8)
        if self.settings["updates"] and update.current() and abs(time.time() - self.settings["checked"]) > 20 * 3600:
            threading.Thread(target=self.look, daemon=True).start()

    clock = staticmethod(time.monotonic)

    # ------------------------------------------------------------ sound
    def start_engine(self):
        self.engine = Engine(SPEEDS[self.settings["speed"]][1], self.settings["network"], lambda name, value: self.turned.append((name, value)))
        self.engine.send("v %d" % self.settings["voices"])
        self.patch.send_all()
        self.playing, self.latched, self.messages = (), False, 0

    def restart_engine(self):
        self.engine.stop()
        self.start_engine()

    def play(self, on):
        """The notes of the button."""
        for note in self.playing:
            self.engine.send("n %d 0" % note)
        self.playing = tuple(min(self.key + n, 127) for n in CHORDS[self.chord][1]) if on else ()
        for note in self.playing:
            self.engine.send("n %d 100" % note)

    def chord_name(self):
        return CHORDS[self.chord][0]

    def presets(self):
        out = dict(self.factory)
        out.update(self.mine)
        return out

    def load(self, name):
        self.settings["preset"] = name
        self.patch.past, self.patch.future, self.patch.tag, self.patch.changed = [], [], None, False
        self.patch.put(self.presets().get(name, {}))
        if self.playing:
            self.play(True)

    # ------------------------------------------------------------ what the pictures ask
    def row(self):
        """The knobs of this page: settings, and behind them what an envelope or LFO moves."""
        page = PAGES[self.page][0]
        cells = [("p", p["id"]) for p in patch.PARAMS if p["page"] == page]
        if page == "Play":
            cells += [("p", "master")]
        elif page == "Mix":
            cells = [("p", "osc1_level"), ("p", "osc2_level")] + cells
        elif self.source():             # and room for one more
            cells += [("m", m[0], m[1]) for m in self.routes(self.source())[:8 - len(cells)]] + [("+", self.source())]
        return cells

    def selected(self):
        return min(self.picks.get(self.page, 0), len(self.row()) - 1)

    def routes(self, source):
        return [m for m in self.patch.mods if m[0] == source]

    def source(self):
        """The page's own source of movement, if it has one."""
        name = PAGES[self.page][0].lower().replace(" ", "")
        return name if name in patch.SOURCES else None

    def label(self, name):
        """Macros are called what they move."""
        if name.startswith("macro"):
            moved = self.routes(name)
            return short(moved[0][1]) if moved else "Macro " + name[-1]
        return BY_ID[name]["page"] if PAGES[self.page][0] == "Mix" and name[:3] == "osc" else BY_ID[name]["label"]

    def described(self, what):
        """(name, value) of what a stick changes."""
        if what == "@channel":
            return "Channel", CHANNELS[self.channel][1]
        if what == "@level":
            what = CHANNELS[self.channel][0]
            return "Level", patch.words(BY_ID[what], self.patch.values[what])
        if what[0] == "@":
            routes = self.routes(self.source())
            m = routes[min(self.route, len(routes) - 1)] if routes else None
            return ("Target", short(m[1]) if m else "none") if what == "@route" else ("Amount", "%+.0f%%" % (m[2] * 100) if m else "-")
        value = self.macro(int(what[-1])) if what.startswith("macro") else self.patch.values[what]
        return self.label(what) if what.startswith("macro") else BY_ID[what]["label"], patch.words(BY_ID[what], value)

    def macro(self, n):
        return min(max(self.patch.values["macro%d" % n] + self.springs[n - 1], 0.0), 1.0)

    def note_name(self):
        """Of the newest note, by what the engine plays."""
        return self.name_now

    name_now = ""

    def wave_now(self):
        """The latest sound as 96 numbers up to 1, or nothing."""
        if not self.now or not self.engine.wave:
            return None, 0
        points = [int(w) for w in self.engine.wave.split()]
        top = max(max(points), -min(points))
        if len(points) != 96 or top < 3:
            return None, 0
        scale = min(1.0, 0.45 + top / 500.0) / top      # quiet sounds small, but never too small to see
        return [p * scale for p in points], top

    def take(self):
        """What the engine and MIDI said since the last picture."""
        now = self.clock()
        if self.engine.live is not self.seen:
            self.seen = self.engine.live
            try:
                numbers = [int(w) for w in self.seen.split()]
                if len(numbers) == 9 + len(patch.TARGETS):
                    self.live, self.now, self.fresh_at = numbers[:8], [n / 1000.0 for n in numbers[9:]], now
                    self.name_now = "%s%d" % (NOTES[numbers[8] % 12], numbers[8] // 12 - 1)
            except ValueError:
                pass
        elif now - self.fresh_at > 0.15:
            self.live = self.now = None
        while self.turned:
            name, value = self.turned.pop(0)
            if name in BY_ID:
                self.patch.values[name], self.patch.changed = value, True
        status = self.engine.status
        if status[5] != self.messages:
            self.messages, self.midi_at = status[5], now
        self.level = max(status[6], self.level * 0.9) if self.now else 0.0

    # ------------------------------------------------------------ files
    def save(self, name, data):
        try:
            update._write(os.path.join(DATA, name), json.dumps(data, indent=1).encode("utf-8"))
            return True
        except OSError as exc:
            print("cannot save:", exc)
            self.say("Cannot write to the card.")
            return False

    def store(self, name):
        self.mine[name] = self.patch.get()
        if self.save("my-presets.json", self.mine):
            self.settings["preset"], self.patch.changed = name, False
            self.say("Saved as %s" % name)

    # ------------------------------------------------------------ lists
    def open(self, title, items, pick=0, **more):
        """items: (text, text on the right, what to do). more: "go", what A does; "move", called with the entry
        that was moved to; "back", called if nothing was chosen; "x", what X does."""
        self.list = dict(title=title, items=items, pick=min(max(pick, 0), len(items) - 1), **more)

    def choose_preset(self):
        """Every sound can be heard while choosing. B goes back to what was there."""
        names, now = list(self.presets()), self.settings["preset"]
        before = (now, self.patch.get(), self.patch.changed, self.patch.past, self.patch.future)

        def back():
            self.settings["preset"] = before[0]
            self.patch.put(before[1])
            self.patch.changed, self.patch.past, self.patch.future = before[2:]
        self.open("Sounds", [(n, "yours" if n in self.mine else "", lambda: None) for n in names], names.index(now) if now in names else 0,
                  move=lambda i: self.load(names[i]), back=back, go="take it")

    def save_as(self):
        name = patch.name_for(self.presets())
        items = [("Save as %s" % name, "", lambda: self.store(name)), ("Another name", "", self.save_as)]
        now = self.settings["preset"]
        if now in self.mine:
            items += [("Save over %s" % now, "", lambda: self.store(now)), ("Delete %s" % now, "", lambda: self.ask_delete(now))]
        self.open("Save this sound", items)

    def ask_delete(self, name):
        def delete():
            del self.mine[name]
            self.save("my-presets.json", self.mine)
            self.load("Init")
        self.open("Delete %s?" % name, [("No, keep it", "", lambda: None), ("Yes, delete it", "", delete)])

    def menu(self, pick=0):
        s = self.settings
        again = lambda change: lambda: (change(), self.menu(self.list_at))      # noqa: E731

        def flip(key, restart=False):
            s[key] = not s[key]
            if restart:
                self.restart_engine()

        def speed():
            s["speed"] = (s["speed"] + 1) % len(SPEEDS)
            self.restart_engine()

        def voices():
            s["voices"] = {8: 12, 12: 16, 16: 24, 24: 32}.get(s["voices"], 8)
            self.engine.send("v %d" % s["voices"])

        def jack():
            flip("headphones")
            self.mixer.choose(s["headphones"])

        version = "version %s is out" % s["latest"] if update.newer(s["latest"]) else "version %s" % (update.current() or "from source")
        self.open("Menu", [
            ("Save this sound", s["preset"], self.save_as),
            ("Sound delay", SPEEDS[s["speed"]][0], again(speed)),
            ("Most voices", str(s["voices"]), again(voices)),
            ("Output", "jack only" if s["headphones"] else "jack and speaker", again(jack)),
            ("MIDI over Wi-Fi", "on" if s["network"] else "off", again(lambda: flip("network", True))),
            ("Look for updates", version, self.updates),
            ("Look for updates daily", "on" if s["updates"] else "off", again(lambda: flip("updates"))),
            ("Stop all notes", "", self.panic),
            ("Quit", "", self.quit)], pick)

    def panic(self):
        self.playing, self.latched = (), False
        self.engine.send("panic")

    def quit(self):
        self.running = False

    def pick_target(self):
        """From the source's side: what should this LFO, envelope or macro move?"""
        cell = self.row()[self.selected()]
        source = cell[1] if cell[1] in patch.SOURCES else self.source()
        names = [t for t in patch.TARGETS if not self.patch.find(source, t)]
        linked = [m[1] for m in self.routes(source)]

        def chosen(t):
            if not self.patch.find(source, t):
                self.patch.remember("connect", self.clock())
                self.patch.connect(source, t, 0.25)
                self.route = len(self.routes(source)) - 1
            self.open_wheel(t, source, True)
        self.open("What should %s move?" % (self.label(source) if source.startswith("macro") and not linked else source.replace("macro", "macro ").replace("lfo", "LFO ").replace("env", "envelope ")),
                  [(patch.title(t), "connected", lambda t=t: chosen(t)) for t in linked] + [(patch.title(t), "", lambda t=t: chosen(t)) for t in names], len(linked) if names else 0)

    def open_wheel(self, target, source=None, known=False):
        if not known:
            self.patch.remember("wheel", self.clock())
        first = source or next((m[0] for m in self.patch.mods if m[1] == target), "lfo1")
        self.wheel = {"target": target, "pick": patch.SOURCES.index(first)}
        self.patch.tag = ("wheel", self.clock() + 1e9)          # all that happens there is one step back

    # ------------------------------------------------------------ updates
    def look(self):
        """Once a day, on a thread of its own, without a word if it does not work."""
        try:
            self.settings["latest"] = update.latest().version
            self.settings["checked"] = time.time()
            if update.newer(self.settings["latest"]):
                self.say("Version %s is out: Start > Look for updates" % self.settings["latest"], 8)
        except update.UpdateError as exc:
            print("update:", exc)

    def updates(self):
        if not update.current():
            self.say("This runs from the source code. Update it with git.")
            return
        self.busy("Looking for updates...")
        try:
            release = update.latest()
            self.settings["latest"], self.settings["checked"] = release.version, time.time()
        except update.UpdateError as exc:
            self.say(str(exc), 6)
            return
        if not update.newer(release.version):
            self.say("Version %s is the newest." % update.current())
            return
        self.open("Version %s is out. You have %s." % (release.version, update.current()),
                  [("Update now", "%.1f MB" % (release.size / 1e6), lambda: self.install(release)), ("Later", "", lambda: None)])

    def install(self, release):
        self.panic()
        last = [0.0]

        def progress(done):
            if self.clock() - last[0] > 0.2:
                last[0] = self.clock()
                self.busy("Downloading %s: %d%%" % (release.version, 100 * done // max(release.size, done, 1)))
        try:
            update.stage(release, progress)
        except update.UpdateError as exc:
            self.say(str(exc), 6)
            return
        self.close()
        update.restart()

    # ------------------------------------------------------------ buttons
    def press(self, name, count):
        """count: 0 when pressed, then how often it repeated; None when let go."""
        if name == "quit":
            self.running = False
        elif name == "r2":
            if count is None:
                if not self.latched:
                    self.play(False)
            else:
                self.latched = False
                self.play(True)
        elif name == "select" and count is None and not self.guide and self.help_armed:
            self.guide = True
        elif count is None:
            return
        elif self.guide:
            self.guide, self.settings["welcomed"] = False, True
            self.help_armed = False
        elif name == "select":
            self.help_armed = True      # shown when let go, as Start + Select quits
        elif self.list:
            self.press_list(name, count)
        elif self.wheel:
            self.press_wheel(name, count)
        elif "r2" in self.input.down and name in ("a", "up", "down", "left", "right"):
            if name == "a":
                self.latched = True
            elif name in ("up", "down"):
                self.key = min(max(self.key + (12 if name == "up" else -12), 24), 96)
            else:
                self.chord = (self.chord + (1 if name == "right" else -1)) % len(CHORDS)
            if name != "a":
                self.play(True)
        elif name == "start":
            self.menu()
        elif name == "y":
            self.choose_preset()
        elif name in ("l1", "r1"):
            self.page, self.route = (self.page + (1 if name == "r1" else -1)) % len(PAGES), 0
        elif name == "b":
            redo = "l2" in self.input.down
            if not self.patch.back(redo):
                self.say("Nothing to %s." % ("do again" if redo else "undo"), 1.2)
        elif name in ("l3", "r3"):
            self.press_stick(0 if name == "l3" else 1)
        elif name in ("left", "right"):
            n = len(self.row())
            self.picks[self.page] = (self.selected() + (1 if name == "right" else -1)) % n
        else:
            self.press_knob(name, count)

    help_armed = False

    def press_knob(self, name, count):
        cell, way = self.row()[self.selected()], {"up": 1, "down": -1}.get(name, 0)
        now = self.clock()
        if name == "x" and PAGES[self.page][0] == "Play":
            self.patch.remember("dice", now)
            self.patch.tag = None
            self.patch.dice()
            self.say("A relative of %s. B brings it back." % self.settings["preset"], 2)
        elif cell[0] == "+":
            if name == "a":
                self.pick_target()
        elif cell[0] == "m":
            m = self.patch.find(cell[1], cell[2])
            if name == "a":
                self.open_wheel(cell[2], cell[1])
            else:
                self.patch.remember(cell, now)
                self.patch.connect(cell[1], cell[2], 0 if name == "x" else m[2] + way * self.step(count) or way * 0.002)
        elif name == "a":
            if cell[1].startswith("macro") or self.source() and not BY_ID[cell[1]]["mod"]:
                self.pick_target()
            elif BY_ID[cell[1]]["mod"]:
                self.open_wheel(cell[1])
            else:
                self.say("Nothing can move %s. Try a knob like Cutoff." % BY_ID[cell[1]]["label"], 2)
        elif name == "x":
            self.patch.remember("reset " + cell[1], now)
            self.patch.set(cell[1], BY_ID[cell[1]]["default"])
        elif way:
            p = BY_ID[cell[1]]
            self.patch.remember(cell[1], now)
            if patch.smooth(p):
                self.patch.set(cell[1], patch.at(p, self.patch.part(cell[1]) + way * self.step(count)))
            elif patch.choices(p):
                if count % 4 == 0:
                    n = len(patch.choices(p))
                    self.patch.set(cell[1], (self.patch.values[cell[1]] + way) % n if count == 0 else self.patch.values[cell[1]] + way)
            else:
                self.patch.set(cell[1], self.patch.values[cell[1]] + way)

    def step(self, count):
        """How far a knob goes with one press. Held longer, it goes faster."""
        return 0.002 if "l2" in self.input.down else 0.01 if count < 12 else 0.02 if count < 30 else 0.04

    def press_stick(self, side):
        page = PAGES[self.page]
        if page[0] == "Play":
            self.settings["spring"][side] = not self.settings["spring"][side]
            return
        self.patch.remember("sticks %d" % side, self.clock())
        self.patch.tag = None
        for what in page[3 + side]:
            if what == "@level":
                what = CHANNELS[self.channel][0]
            if what[0] != "@":
                self.patch.set(what, BY_ID[what]["default"])

    def press_list(self, name, count):
        box, n = self.list, len(self.list["items"])
        if name in ("up", "down", "l1", "r1"):
            to = box["pick"] + {"up": -1, "down": 1, "l1": -8, "r1": 8}[name]
            to = to % n if count == 0 and name in ("up", "down") else min(max(to, 0), n - 1)
            if to != box["pick"]:
                box["pick"] = to
                if "move" in box:
                    box["move"](to)
        elif name == "a":
            self.list, self.list_at = None, box["pick"]
            box["items"][box["pick"]][2]()
        elif name in ("b", "start", "y"):
            self.list = None
            if "back" in box:
                box["back"]()

    def press_wheel(self, name, count):
        wheel = self.wheel
        source = patch.SOURCES[wheel["pick"]]
        m = self.patch.find(source, wheel["target"])
        if name in ("left", "right"):
            wheel["pick"] = (wheel["pick"] + (1 if name == "right" else -1)) % len(patch.SOURCES)
        elif name in ("up", "down"):
            self.patch.connect(source, wheel["target"], (m[2] if m else 0) + (1 if name == "up" else -1) * self.step(count))
        elif name == "x":
            self.patch.connect(source, wheel["target"], 0)
        elif name in ("a", "b", "start"):
            self.wheel, self.patch.tag = None, None
            if name == "b":
                self.patch.back()

    # ------------------------------------------------------------ sticks
    def sticks(self, seconds):
        """Pushing a stick moves things, faster the further it goes; letting go leaves them there."""
        axes = list(self.input.axes)
        if self.guide or self.list:
            return
        if self.wheel:
            x, y = axes[:2]
            if math.hypot(x, y) > 0.6:
                self.wheel["pick"] = int(round((math.atan2(y, x) + math.pi / 2) / (math.pi / 4))) % 8
            if axes[3]:
                source = patch.SOURCES[self.wheel["pick"]]
                m = self.patch.find(source, self.wheel["target"])
                self.patch.connect(source, self.wheel["target"], (m[2] if m else 0) + self.speed(-axes[3]) * seconds)
            return
        page = PAGES[self.page]
        for side in (0, 1):
            x, y = axes[side * 2], -axes[side * 2 + 1]          # up is more
            if page[0] == "Play" and self.settings["spring"][side]:
                for n, d in ((side * 2, x), (side * 2 + 1, y)):
                    if d != self.springs[n]:
                        self.springs[n] = d
                        self.engine.send("p macro%d %.4g" % (n + 1, self.macro(n + 1)))
                continue
            if any(self.springs[side * 2:side * 2 + 2]):        # left the page with the stick pushed
                for n in (side * 2, side * 2 + 1):
                    self.springs[n] = 0.0
                    self.engine.send("p macro%d %.4g" % (n + 1, self.macro(n + 1)))
            # Mostly across or mostly up: the thumb meant only that.
            if abs(x) > 1.7 * abs(y):
                y = 0.0
            elif abs(y) > 1.7 * abs(x):
                x = 0.0
            for i, d in ((0, x), (1, y)):
                self.axis(side * 2 + i, page[3 + side][i], d, seconds)

    def speed(self, d):
        """Of a stick, in knob turns a second."""
        return math.copysign(abs(d) ** 2.2, d) * (0.12 if "l2" in self.input.down else 0.95)

    def axis(self, n, what, d, seconds):
        now = self.clock()
        stepping = what in ("@channel", "@route") or what[0] != "@" and not patch.smooth(BY_ID[what])
        if stepping:
            if abs(d) < 0.3:
                self.flicked[n] = 0.0
            elif abs(d) > 0.6 and now > self.flicked[n]:
                self.flicked[n] = now + (0.22 if self.flicked[n] else 0.45)
                way = 1 if d > 0 else -1
                if what == "@channel":
                    self.channel = (self.channel + way) % len(CHANNELS)
                elif what == "@route":
                    self.route = (self.route + way) % max(len(self.routes(self.source())), 1)
                else:
                    self.patch.remember("stick " + what, now)
                    self.patch.set(what, (self.patch.values[what] + way) % (BY_ID[what]["max"] + 1))
            return
        if not d:
            return
        if what == "@amount":
            routes = self.routes(self.source())
            if routes:
                m = routes[min(self.route, len(routes) - 1)]
                self.patch.remember("stick " + m[1], now)
                self.patch.connect(m[0], m[1], m[2] + self.speed(d) * seconds or math.copysign(0.001, d))
            return
        if what == "@level":
            what = CHANNELS[self.channel][0]
        self.patch.remember("stick " + what, now)
        self.patch.set(what, patch.at(BY_ID[what], self.patch.part(what) + self.speed(d) * seconds))

    # ------------------------------------------------------------ running
    def say(self, text, seconds=3):
        self.notice = (text, self.clock() + seconds)

    def busy(self, text):
        self.say(text, 60)
        self.draw()
        self.notice = ("", 0)

    def draw(self):
        self.began = start = self.clock()
        self.painter.draw()
        took = self.clock() - start
        self.times = [self.times[0] + 1, self.times[1] + took, max(self.times[2], took if self.times[0] > 20 else 0)]
        self.drawn = self.clock()

    def look_of_it(self):
        """If this stays the same, so does the picture."""
        st = self.engine.status
        now = self.clock()
        return (int(st[0] * 50), st[2], st[4], self.engine.error, now < self.notice[1], now - self.midi_at < 0.15, self.now is None)

    def turn(self, wait=0.1):
        """Waits for buttons, or for the time of the next picture; then does and shows what is new."""
        moving = any(self.input.axes) or self.now
        until = max(self.began + PICTURE, self.drawn + 0.006) if moving else self.clock() + wait
        events = []
        while True:
            events += self.input.get(max(1, int((until - self.clock()) * 1000)))
            if self.clock() >= until or not moving and (events or any(self.input.axes)):
                break
        now = self.clock()
        for name, count in events:
            self.press(name, count)
        self.sticks(min(now - self.moved, 0.1) if moving else 0.02)
        self.moved = now
        self.take()
        self.mixer.look()
        look = self.look_of_it()
        if events or moving or any(self.input.axes) or look != self.shown:
            self.shown = look
            if self.running:
                self.draw()
        if self.engine.ready or self.engine.error.startswith("no sound"):       # the new version works, whatever the jack does
            update.proven()

    def run(self):
        try:
            while self.running:
                self.turn()
        finally:
            self.close()

    def close(self):
        if self.times[0]:
            print("screen: %d pictures, %.1f ms each, %.1f ms at worst" % (self.times[0], self.times[1] * 1000 / self.times[0], self.times[2] * 1000))
        self.engine.stop()
        self.mixer.restore()
        self.settings["values"] = self.patch.get() if self.patch.changed else None
        self.save("settings.json", self.settings)
        sdl.Quit()


if __name__ == "__main__":
    App(windowed="--window" in sys.argv).run()
