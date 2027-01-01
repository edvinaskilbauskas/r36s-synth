"""The sound process, engine-ARCH, and the console's mixer."""

import os
import platform
import shutil
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
ENGINE = os.path.join(HERE, "engine-" + {"arm64": "aarch64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine()))


class Engine:
    """Starts the sound process and keeps what it says."""

    def __init__(self, period, network, turned):
        """turned: called with the name and value of a setting that MIDI changed, on another thread."""
        self.ready, self.error, self.status, self.proc, self.turned = None, "", [0.0] * 7, None, turned
        self.live, self.wave, self.bars, self.lost = "", "", "", 0
        try:
            self.proc = subprocess.Popen(self.command(period, network), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        except OSError as exc:
            self.error = "The sound engine does not start: %s" % exc
            return
        threading.Thread(target=self._read, daemon=True).start()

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
            kind, rest = line[:1], line[2:]
            if line[1:2] == " " and kind in "lwfsp":
                if kind == "l":         # the pictures take these apart when they need them
                    self.live = rest
                elif kind == "w":
                    self.wave = rest
                elif kind == "f":
                    self.bars = rest
                elif kind == "s":
                    self.status = [float(w) for w in rest.split()]
                    if self.status[3] > self.lost:
                        self.lost = self.status[3]
                        print("engine: %d dropouts, %.0f%% load at worst" % (self.lost, self.status[1] * 100))
                else:
                    name, value = rest.split()
                    self.turned(name, float(value))
                continue
            print("engine:", line.strip())
            kind, _, rest = line.strip().partition(" ")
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
        self.again = None
        self.choose(headphones)

    def choose(self, headphones):
        if self.before:
            self.want = "HP" if headphones else "SPK_HP"
            self._run("sset", "Playback Path", self.want)
            self.again = time.time() + 2

    def look(self):
        """The system may put it back when sound starts: insist once."""
        if self.again and time.time() > self.again:
            self.again = None
            now = self._run("sget", "Playback Path")
            print("mixer: %s, wanted %s" % (now, self.want))
            if now != self.want:
                self._run("sset", "Playback Path", self.want)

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
