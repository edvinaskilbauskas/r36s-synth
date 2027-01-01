#!/usr/bin/env python3
"""Plays R36S Synth from a DAW over Wi-Fi. For Linux; needs nothing but Python.

    python3 midi-bridge.py                  finds the console by itself
    python3 midi-bridge.py 192.168.1.50     if it does not

Leave it running and pick "R36S Synth" as the MIDI output in your DAW.
"""

import ctypes as C
import os
import select
import socket
import struct
import sys
import time

NAME, PORT = "R36S Synth", 5777
KEEP = 16                       # messages sent again with the next ones, in case a packet is lost


class Parser:
    """Bytes to MIDI messages of a channel, always 3 bytes long."""

    def __init__(self):
        self.status, self.data = 0, []

    def feed(self, raw):
        out = []
        for byte in raw:
            if byte >= 0xF8:            # clock
                continue
            if byte & 0x80:
                self.status, self.data = byte if byte < 0xF0 else 0, []
                continue
            if not self.status:
                continue
            self.data.append(byte)
            if len(self.data) == (1 if self.status & 0xE0 == 0xC0 else 2):
                out.append(bytes([self.status] + self.data + [0])[:3])
                self.data = []
        return out


class Sender:
    """Numbers the messages and repeats the last few, so that the console can fill gaps."""

    def __init__(self):
        self.session, self.sent, self.recent, self.last = os.urandom(4), 0, [], 0.0

    def packet(self, messages=()):
        """32 messages at most."""
        if messages:                    # a console that was restarted must not play old ones
            self.recent = self.recent if time.monotonic() - self.last < 0.5 else []
            self.last = time.monotonic()
        self.recent = (self.recent + list(messages))[-max(KEEP, len(messages)):]
        self.sent += len(messages)
        first = (self.sent - len(self.recent)) & 0xFFFFFFFF
        return b"RSY1" + self.session + struct.pack(">IB", first, len(self.recent)) + b"".join(self.recent)


class Port:
    """A MIDI output that other programs see, through ALSA's sequencer."""

    def __init__(self):
        try:
            self.lib = C.CDLL("libasound.so.2")
        except OSError:
            raise SystemExit("libasound.so.2 is missing. This works on Linux only.")
        for name, result, args in (
                ("snd_seq_open", C.c_int, (C.c_void_p, C.c_char_p, C.c_int, C.c_int)),
                ("snd_seq_set_client_name", C.c_int, (C.c_void_p, C.c_char_p)),
                ("snd_seq_create_simple_port", C.c_int, (C.c_void_p, C.c_char_p, C.c_uint, C.c_uint)),
                ("snd_seq_poll_descriptors", C.c_int, (C.c_void_p, C.c_void_p, C.c_uint, C.c_short)),
                ("snd_seq_event_input", C.c_int, (C.c_void_p, C.c_void_p)),
                ("snd_midi_event_new", C.c_int, (C.c_size_t, C.c_void_p)),
                ("snd_midi_event_no_status", None, (C.c_void_p, C.c_int)),
                ("snd_midi_event_decode", C.c_long, (C.c_void_p, C.c_char_p, C.c_long, C.c_void_p))):
            call = getattr(self.lib, name)
            call.restype, call.argtypes = result, args
        self.seq, self.decoder = C.c_void_p(), C.c_void_p()
        if self.lib.snd_seq_open(C.byref(self.seq), b"default", 2, 1) < 0:         # for input, not waiting
            raise SystemExit("Cannot make a MIDI port. Try this first: sudo modprobe snd-seq")
        self.lib.snd_seq_set_client_name(self.seq, NAME.encode())
        # May be written to, also by subscription; a MIDI port of an application.
        if self.lib.snd_seq_create_simple_port(self.seq, NAME.encode(), 2 | 64, 2 | 1 << 20) < 0:
            raise SystemExit("Cannot make a MIDI port.")
        self.lib.snd_midi_event_new(256, C.byref(self.decoder))
        self.lib.snd_midi_event_no_status(self.decoder, 1)
        poll = (C.c_int * 2)()          # struct pollfd: an int and two shorts
        self.lib.snd_seq_poll_descriptors(self.seq, poll, 1, 1)
        self.fd = poll[0]

    def read(self):
        out, event, buf = b"", C.c_void_p(), C.create_string_buffer(256)
        while self.lib.snd_seq_event_input(self.seq, C.byref(event)) >= 0 and event.value:
            n = self.lib.snd_midi_event_decode(self.decoder, buf, 256, event)
            if n > 0:
                out += buf.raw[:n]
        return out


def main():
    fixed = sys.argv[1] if len(sys.argv) > 1 else None
    if fixed in ("-h", "--help"):
        print(__doc__)
        return
    if fixed:
        fixed = socket.gethostbyname(fixed)
    port, parser, sender = Port(), Parser(), Sender()
    net = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    net.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    net.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)          # ahead of other traffic, where Wi-Fi knows how
    net.setblocking(False)
    console = (fixed, PORT) if fixed else None
    heard, asked, again = 0.0, 0.0, None
    print("Pick \"%s\" as the MIDI output in your DAW. Looking for the console..." % NAME, flush=True)
    while True:
        now = time.monotonic()
        if now - asked > 2:
            asked = now
            if heard and now - heard > 7:
                print("The console is gone. Looking for it...", flush=True)
                console, heard = (fixed, PORT) if fixed else None, 0.0
            try:
                net.sendto(b"RSY?", console or ("255.255.255.255", PORT))
            except OSError as exc:
                print("network:", exc, flush=True)
        ready, _, _ = select.select([port.fd, net], [], [], 1.0 if again is None else max(0.0, again - now))
        if net in ready:
            try:
                data, who = net.recvfrom(64)
            except OSError:
                data, who = b"", None
            if data == b"RSY!" and (not console or who[0] == console[0]):
                if not heard:
                    print("Connected to the console at %s" % who[0], flush=True)
                console, heard = who, time.monotonic()
        messages = parser.feed(port.read()) if port.fd in ready else []
        if console and (messages or (again is not None and time.monotonic() >= again)):
            again = time.monotonic() + 0.01 if messages else None       # once more, as the last note has none after it
            for i in range(0, max(len(messages), 1), 32):
                try:
                    net.sendto(sender.packet(messages[i:i + 32]), console)
                except OSError:
                    pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
