# Development

```bash
make build      # the engine, for the console and for your PC. Needs only Python with pip, or uv
make test       # needs numpy, libsdl2-2.0-0 and libsdl2-ttf-2.0-0
make run        # the synth in a window, on your PC's speakers
make bench      # how much of the time each sound takes
make package    # the release zip, in dist/
```

Keys in the window: arrows, Enter (A), Esc (B), F1 (Start), F2 (Y), F3 (X), F4 (Select), Page Up/Down (L1/R1), - (L2), Tab (R2). W A S D and I J K L are the sticks, Q and E press them.

## How it fits together

| | |
| --- | --- |
| `engine/` | the sound, in C++: a process of its own, so that nothing on the screen can interrupt it |
| `engine/params.h` | every setting, with its limits, its MIDI controller and its place on the screen. Add one here and its page, presets and controllers have it |
| `engine/synth.cpp` | voices, and how they are shared out between threads |
| `app/synth.py` | what the buttons and sticks do, lists and menu |
| `app/stages.py` | the pictures. `PAGES` says what each stick does on each page |
| `app/patch.py` | a sound: values, connections, undo, chance |
| `app/sound.py` | starts the engine and talks to it in lines of text |
| `app/sdl.py` | SDL2, soft lines and shapes as triangles, and a kept picture for what does not move |
| `app/update.py` | updates. It runs first at every start, and a mistake in it can only be repaired from a computer |
| `tools/midi-bridge.py` | a MIDI port on the PC that sends notes over Wi-Fi |

## Speed

- Four samples at a time (`engine/simd.h`), for NEON and SSE from the same source.
- Waves are 16 bit and stored with fewer overtones for each higher octave, so that they stay in the cache and do not alias.
- Envelopes, LFOs and filter settings are worked out every 32 samples and smoothed between.
- The audio thread never locks, allocates or reads files. It runs in real time (`SCHED_FIFO`), with two helpers; the fourth core is left to the screen.
- The engine starts as root only to get real-time priority, and becomes the normal user right after that.

The screen draws 30 pictures a second while something moves and none while nothing does. How long they took is in `log.txt` after the synth was closed.

On the console, close the synth and run `/roms/ports/r36s-synth/engine-aarch64 --bench`.

## Releasing

Set the number in `VERSION`, describe the changes in `CHANGELOG.md` and push to `main`. Once all tests passed there, GitHub publishes the version, and consoles offer it as an update.
