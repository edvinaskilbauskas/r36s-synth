"""R36S Synth: the screen and the buttons. The sound comes from a process of its own, engine-ARCH."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
if __name__ == "__main__":
    import update
    update.finish()                     # before anything else is loaded: it may replace all of it

import json
import math
import platform
import shutil
import subprocess
import threading
import time

import sdl
import update

HERE = os.path.dirname(os.path.realpath(__file__))
DATA = os.environ.get("SYNTH_DATA", HERE)
ENGINE = os.path.join(HERE, "engine-" + {"arm64": "aarch64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine()))
NAME = "R36S Synth"

BG, PANEL, LINE, TEXT, DIM = (16, 18, 26), (27, 30, 43), (52, 58, 80), (235, 238, 250), (140, 148, 175)
ACCENT, WARM, RED = (77, 208, 190), (255, 179, 92), (255, 99, 99)
ROWS = 9                                # settings that fit on the screen
SPEEDS = (("Fast, 9 ms", 128), ("Safe, 17 ms", 256), ("Very safe, 35 ms", 512))       # three periods each


def read_json(name, default, folder=DATA):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


class Engine:
    """Starts the sound process and keeps what it says."""

    def __init__(self, period, network, test=None):
        self.ready, self.error, self.status, self.proc = None, "", [0.0] * 7, None
        command = test or self.command(period, network)
        try:
            self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        except OSError as exc:
            self.error = "The sound engine does not start: %s" % exc
            return
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    @staticmethod
    def command(period, network):
        words = [ENGINE, "--period", str(period)] + ([] if network else ["--no-network"])
        words += ["--device", os.environ.get("SYNTH_DEVICE", "hw:0,0")]
        # As root only until it runs in real time; see give_up_root() in engine/main.cpp.
        if os.geteuid() != 0 and "SYNTH_DEVICE" not in os.environ and shutil.which("sudo") and \
                subprocess.call(["sudo", "-n", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
            words = ["sudo", "-n"] + words
        return words

    def _read(self):
        for line in self.proc.stdout:
            kind, _, rest = line.strip().partition(" ")
            if kind == "s":
                try:
                    self.status = [float(w) for w in rest.split()]
                except ValueError:
                    pass
            else:
                print("engine:", line.strip())
                if kind == "ready":
                    self.ready = rest.split()
                elif kind == "error":
                    self.error = rest
        if not self.error:
            self.error = "The sound engine stopped."

    def send(self, line):
        try:
            self.proc.stdin.write(line + "\n")
        except (OSError, ValueError, AttributeError):
            pass                        # gone; self.error says so

    def stop(self):
        if self.proc:
            self.send("quit")
            try:
                self.proc.stdin.close()
                self.proc.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait()


class Mixer:
    """Sends the sound to the jack, and puts things back at the end."""

    def __init__(self, headphones):
        self.before = self._run("sget", "Playback Path")
        if self.before and headphones:
            self._run("sset", "Playback Path", "HP")

    @staticmethod
    def _run(*words):
        try:
            out = subprocess.run(["amixer"] + list(words), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout
            return out.decode("utf-8", "replace").partition("Item0: '")[2].partition("'")[0]
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def restore(self):
        if self.before:
            self._run("sset", "Playback Path", self.before)


class App:
    def __init__(self, windowed=False, engine=None):
        self.params = json.loads(subprocess.check_output([ENGINE, "--params"]).decode("utf-8"))
        self.by_id = {p["id"]: p for p in self.params}
        self.waves = json.loads(subprocess.check_output([ENGINE, "--waves"]).decode("utf-8"))
        self.pages = list(dict.fromkeys(p["page"] for p in self.params))
        self.factory = read_json("presets.json", {}, HERE)
        self.mine = read_json("my-presets.json", {})
        self.settings = {"preset": "Super saw", "values": None, "speed": 0, "voices": 16, "headphones": True,
                         "network": True, "updates": True, "checked": 0, "latest": ""}
        self.settings.update({k: v for k, v in read_json("settings.json", {}).items() if k in self.settings})
        self.settings["speed"] = min(max(int(self.settings["speed"]), 0), len(SPEEDS) - 1)
        self.values = self.complete(self.settings["values"] or self.presets().get(self.settings["preset"], {}))
        self.page, self.row, self.list, self.running = 0, 0, None, True
        self.note, self.notice, self.changed, self.shown, self.news = None, ("", 0), bool(self.settings["values"]), None, threading.Event()
        self.test_engine = engine
        self.mixer = Mixer(self.settings["headphones"])
        self.screen = sdl.Screen(NAME, os.path.join(HERE, "fonts"), windowed)
        self.input = sdl.Input(self.screen)
        self.start_engine()
        result = os.environ.pop("SYNTH_UPDATE", "")
        if result:
            self.say("Updated to version %s" % update.current() if result == "updated" else "The new version did not start. This is the old one again.", 8)
        if self.settings["updates"] and update.current() and abs(time.time() - self.settings["checked"]) > 20 * 3600:
            threading.Thread(target=self.look, daemon=True).start()

    # ------------------------------------------------------------ sound
    def start_engine(self):
        self.engine = Engine(SPEEDS[self.settings["speed"]][1], self.settings["network"], self.test_engine)
        self.engine.send("v %d" % self.settings["voices"])
        self.send_all()

    def restart_engine(self):
        self.engine.stop()
        self.start_engine()

    def send_all(self):
        for name, value in self.values.items():
            self.engine.send("p %s %.6g" % (name, value))

    def presets(self):
        out = dict(self.factory)
        out.update(self.mine)
        return out

    def complete(self, values):
        """A preset only says what differs from the default. Anything odd in a file is dropped."""
        out = {}
        for p in self.params:
            v = values.get(p["id"], p["default"])
            out[p["id"]] = min(max(float(v), p["min"]), p["max"]) if isinstance(v, (int, float)) and v == v else p["default"]
        return out

    def load(self, name):
        self.settings["preset"], self.changed = name, False
        self.values = self.complete(self.presets().get(name, {}))
        self.engine.send("panic")
        self.send_all()

    def set(self, p, value):
        value = min(max(value, p["min"]), p["max"])
        if p["kind"] not in "le":
            value = float(round(value))
        if value != self.values[p["id"]]:
            self.values[p["id"]], self.changed = value, True
            self.engine.send("p %s %.6g" % (p["id"], value))

    def step(self, p, direction, count):
        """One press. Held longer it goes faster; with R2 in small steps, with L2 in large ones."""
        v = self.values[p["id"]]
        if p["kind"] not in "le":
            if "|" in p["kind"]:
                if count % 4:
                    return
                n = int(p["max"]) + 1
                self.set(p, (v + direction) % n if count == 0 else v + direction)
            else:
                self.set(p, v + direction * (12 if "l2" in self.input.down and p["max"] >= 12 else 1))
            return
        size = 0.01 if count < 12 else 0.02 if count < 30 else 0.04
        size = 0.002 if "r2" in self.input.down else 0.1 if "l2" in self.input.down else size
        self.set(p, self.at(p, min(max(self.part(p) + direction * size, 0), 1)))

    def part(self, p):
        """Where a value is between its limits, 0 to 1."""
        v = self.values[p["id"]]
        if p["kind"] == "e":
            return math.log(v / p["min"]) / math.log(p["max"] / p["min"])
        return (v - p["min"]) / (p["max"] - p["min"])

    @staticmethod
    def at(p, x):
        return p["min"] * (p["max"] / p["min"]) ** x if p["kind"] == "e" else p["min"] + (p["max"] - p["min"]) * x

    def words(self, p):
        v = self.values[p["id"]]
        if "|" in p["kind"]:
            return p["kind"].split("|")[int(v)]
        if p["kind"] == "i":
            return "%+d" % v if p["min"] < 0 else "%d" % v
        if "Hz" in p["label"]:
            return "%.0f" % v if v >= 100 else "%.2f" % v
        if p["label"].endswith("(s)"):
            return "%.0f ms" % (v * 1000) if v < 1 else "%.2f s" % v
        if "cents" in p["label"] or "octaves" in p["label"]:
            return "%+.1f" % v
        return "%.0f%%" % (v * 100)

    # ------------------------------------------------------------ files
    def save(self, name, data):
        try:
            update._write(os.path.join(DATA, name), json.dumps(data, indent=1).encode("utf-8"))
            return True
        except OSError as exc:
            print("cannot save:", exc)
            self.say("Cannot write to the card.")
            return False

    def differing(self):
        return {p["id"]: self.values[p["id"]] for p in self.params if abs(self.values[p["id"]] - p["default"]) > 1e-9}

    def store(self, name):
        self.mine[name] = self.differing()
        if self.save("my-presets.json", self.mine):
            self.settings["preset"], self.changed = name, False
            self.say("Saved as %s" % name)

    # ------------------------------------------------------------ lists: presets, menu, questions
    def open(self, title, items, pick=0):
        """items: (text, text on the right, what to do)"""
        self.list = {"title": title, "items": items, "pick": min(max(pick, 0), len(items) - 1)}

    def choose_preset(self):
        names = list(self.presets())
        now = self.settings["preset"]
        self.open("Presets", [(n, "mine" if n in self.mine else "", lambda n=n: self.load(n)) for n in names],
                  names.index(now) if now in names else 0)

    def menu(self, pick=0):
        s = self.settings
        free = next(n for n in range(1, 10000) if "User %d" % n not in self.mine)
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
            self.mixer._run("sset", "Playback Path", "HP" if s["headphones"] else "SPK_HP")

        items = [("Save as new preset", "User %d" % free, lambda: self.store("User %d" % free))]
        if s["preset"] in self.mine:
            items += [("Save over this preset", s["preset"], lambda: self.store(s["preset"])),
                      ("Delete this preset", s["preset"], lambda: self.ask_delete(s["preset"]))]
        items += [("Stop all notes", "", lambda: self.engine.send("panic")),
                  ("Sound delay", SPEEDS[s["speed"]][0], again(speed)),
                  ("Most voices", str(s["voices"]), again(voices)),
                  ("Output", "Jack only" if s["headphones"] else "Jack and speaker", again(jack)),
                  ("MIDI over Wi-Fi", "On" if s["network"] else "Off", again(lambda: flip("network", True))),
                  ("Look for updates", "Newer: %s" % s["latest"] if update.newer(s["latest"]) else "Version %s" % (update.current() or "from source"), self.updates),
                  ("Look for updates daily", "On" if s["updates"] else "Off", again(lambda: flip("updates"))),
                  ("Quit", "", self.quit)]
        self.open("Menu", items, pick)

    def ask_delete(self, name):
        def delete():
            del self.mine[name]
            self.save("my-presets.json", self.mine)
            self.load("Init")
        self.open("Delete %s?" % name, [("No, keep it", "", lambda: None), ("Yes, delete it", "", delete)])

    def quit(self):
        self.running = False

    # ------------------------------------------------------------ updates
    def look(self):
        """Once a day, on a thread of its own, without a word if it does not work."""
        try:
            self.settings["latest"] = update.latest().version
            self.settings["checked"] = time.time()
            self.news.set()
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
        self.engine.send("panic")
        drawn = [0.0]

        def progress(done):
            if time.time() - drawn[0] > 0.2:
                drawn[0] = time.time()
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
        elif name == "a" and count is None:
            if self.note is not None:
                self.engine.send("n %d 0" % self.note)
                self.note = None
        elif count is None:
            return
        elif self.list:
            box, n = self.list, len(self.list["items"])
            if name in ("up", "down"):
                to = box["pick"] + (1 if name == "down" else -1)
                box["pick"] = to % n if count == 0 else min(max(to, 0), n - 1)
            elif name == "a":
                self.list, self.list_at = None, box["pick"]
                box["items"][box["pick"]][2]()
            elif name in ("b", "start", "y"):
                self.list = None
        elif name == "start":
            self.menu()
        elif name == "y":
            self.choose_preset()
        elif name in ("l1", "r1"):
            self.page, self.row = (self.page + (1 if name == "r1" else -1)) % len(self.pages), 0
        elif name in ("up", "down"):
            self.row = (self.row + (1 if name == "down" else -1)) % len(self.rows())
        elif name in ("left", "right"):
            self.step(self.rows()[self.row], 1 if name == "right" else -1, count)
        elif name == "x":
            self.set(self.rows()[self.row], self.rows()[self.row]["default"])
        elif name == "a":
            self.note = 60
            self.engine.send("n 60 100")

    def rows(self):
        return [p for p in self.params if p["page"] == self.pages[self.page]]

    # ------------------------------------------------------------ picture
    def say(self, text, seconds=3):
        self.notice = (text, time.time() + seconds)

    def busy(self, text):
        self.say(text, 60)
        self.draw()
        self.notice = ("", 0)

    def draw(self):
        s = self.screen
        s.clear(BG)
        load, _, voices, lost, devices, _, level = (self.engine.status + [0.0] * 7)[:7]
        s.fill(0, 0, sdl.W, 44, PANEL)
        s.text(14, 9, self.settings["preset"] + (" *" if self.changed else ""), 20, TEXT, True)
        s.text(626, 6, "%d voice%s   CPU %d%%" % (voices, "" if voices == 1 else "s", load * 100), 13, RED if load > 0.8 else DIM, right=True)
        right = "%d dropouts" % lost if lost else "USB MIDI" if devices else "MIDI over Wi-Fi" if self.settings["network"] else "no MIDI device"
        s.text(626, 23, right, 13, WARM if lost else DIM, right=True)
        s.fill(0, 42, int(sdl.W * min(level, 1)), 2, RED if level > 0.97 else ACCENT)
        if self.list:
            self.draw_list()
        else:
            self.draw_page()
        text = self.notice[0] if time.time() < self.notice[1] else self.engine.error
        if text:
            s.fill(0, 416, sdl.W, 32, RED if text == self.engine.error else WARM)
            s.text(14, 422, text, 15, BG, True)
        s.show()

    def draw_list(self):
        s, box = self.screen, self.list
        s.text(14, 54, box["title"], 17, ACCENT, True)
        first = min(max(box["pick"] - 5, 0), max(len(box["items"]) - 11, 0))
        for i, (text, right, _) in enumerate(box["items"][first:first + 11]):
            y, on = 84 + i * 32, first + i == box["pick"]
            if on:
                s.fill(8, y, sdl.W - 16, 30, LINE)
            s.text(18, y + 5, text, 16, TEXT if on else DIM, on)
            s.text(622, y + 6, right, 14, ACCENT if on else DIM, right=True)
        s.text(14, 455, "A  choose     B  back", 13, DIM)

    def draw_page(self):
        s, x = self.screen, 10
        for i, page in enumerate(self.pages):
            short = page.split()[0] + (" " + page.split()[1] if page[:3] in ("Osc", "Env") else "")
            w = s.measure(short, 13, True) + 16
            if i == self.page:
                s.fill(x, 52, w, 24, ACCENT)
            s.text(x + 8, 56, short, 13, BG if i == self.page else DIM, True)
            x += w + 6
        rows = self.rows()
        picture = self.pages[self.page][:3] in ("Osc", "Env")
        top, height = (176, 26) if picture else (88, 33)
        if picture:
            self.draw_picture(10, 86, 620, 82)
        first = min(max(self.row - ROWS + 1, 0), max(len(rows) - ROWS, 0))
        for i, p in enumerate(rows[first:first + ROWS]):
            y, on = top + i * height, first + i == self.row
            if on:
                s.fill(8, y - 1, sdl.W - 16, height - 2, PANEL)
            s.text(18, y + 2, p["label"], 15, TEXT if on else DIM, on)
            s.fill(260, y + height // 2 - 4, 250, 5, LINE)
            part = self.part(p)
            zero = -p["min"] / (p["max"] - p["min"]) if p["min"] < 0 < p["max"] else 0
            a, b = sorted((part, zero))
            s.fill(260 + 250 * a, y + height // 2 - 4, max(250 * (b - a), 2), 5, ACCENT if on else DIM)
            s.text(622, y + 2, self.words(p), 15, TEXT if on else DIM, on, right=True)
        s.text(14, 455, "L1/R1  page    A  play    X  reset    Y  presets    R2/L2  fine/coarse    Start  menu", 13, DIM)
        if update.newer(self.settings["latest"]):
            s.text(626, 455, "Update!", 13, WARM, True, right=True)

    def draw_picture(self, x, y, w, h):
        """The wave of an oscillator, or the shape of an envelope."""
        s, page = self.screen, self.pages[self.page]
        s.fill(x, y, w, h, PANEL)
        pre, mid = page[:3].lower() + page[4], y + h // 2
        if page.startswith("Osc"):
            table = self.waves[int(self.values[pre + "_wave"])]
            at = self.values[pre + "_pos"] * (len(table) - 1)
            a, b = table[int(at)], table[min(int(at) + 1, len(table) - 1)]
            wave = [p + (q - p) * (at - int(at)) for p, q in zip(a, b)]
            wave.append(wave[0])
            top = max(max(map(abs, wave)), 1)
            s.fill(x, mid, w, 1, LINE)
            s.lines([(x + w * i / 64.0, mid - v / top * (h / 2 - 6)) for i, v in enumerate(wave)], ACCENT)
            return
        times = [self.part(self.by_id[pre + k]) * w * 0.28 + 2 for k in ("_a", "_d", "_r")]
        full, low = h - 10, y + h - 5
        sus = low - full * self.values[pre + "_s"]
        points = [(x + 4, low), (x + 4 + times[0], low - full)]
        points += [(points[1][0] + times[1] * t / 8.0, sus + (low - full - sus) * (1 - t / 8.0) ** 3) for t in range(1, 9)]
        points.append((points[-1][0] + w * 0.1, sus))
        points += [(points[10][0] + times[2] * t / 8.0, low + (sus - low) * (1 - t / 8.0) ** 3) for t in range(1, 9)]
        s.lines(points, ACCENT)

    # ------------------------------------------------------------ running
    def look_of_it(self):
        """If this stays the same, so does the picture."""
        st = self.engine.status
        return (int(st[0] * 50), st[2:5], int(st[6] * 64) if len(st) > 6 else 0, self.engine.error, time.time() < self.notice[1],
                self.settings["latest"])

    def turn(self, wait=100):
        """Buttons, then a new picture if anything changed."""
        events = self.input.get(wait)
        for name, count in events:
            self.press(name, count)
        look = self.look_of_it()
        if events or look != self.shown:
            self.shown = look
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
        self.engine.stop()
        self.mixer.restore()
        self.settings["values"] = self.differing() if self.changed else None
        self.save("settings.json", self.settings)
        sdl.Quit()


if __name__ == "__main__":
    App(windowed="--window" in sys.argv).run()
