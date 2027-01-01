# R36S Synth

[![Build and test](https://github.com/edvinaskilbauskas/r36s-synth/actions/workflows/build.yml/badge.svg)](https://github.com/edvinaskilbauskas/r36s-synth/actions/workflows/build.yml)

A wavetable synthesizer for the R36S handheld. Send it notes from your DAW, and record the sound from the headphone jack.

![The first page: two pads, one for each stick, and the sound in the middle](docs/play.png)

> **Early version.** It runs on a real console, but delay and voice count have not been measured there yet.

- **Two thumbs, two pictures.** Cyan belongs to the left stick, orange to the right one. Push a stick and the picture follows
- **Two wavetable oscillators** with up to 7 unison voices each, a sub oscillator and noise
- **Connect anything**: any LFO, envelope, macro or velocity to any knob, each with a ring in its color
- Low, band and high pass filters with drive, two envelopes, two LFOs, four macros
- Up to 32 notes at once, calculated on three CPU cores
- Knobs in your DAW work: see [MIDI controllers](#midi-controllers)
- Updates itself: **Start > Look for updates**

| | |
| --- | --- |
| ![Moving through a wavetable](docs/osc.png) | ![The filter over the live spectrum](docs/filter.png) |
| ![An LFO and what it moves](docs/lfo.png) | ![Connecting a source to a knob](docs/connect.png) |

## Install

You need an R36S with dArkOS or ArkOS.

**Over Wi-Fi** (Linux, macOS), with the console on and *Options > Enable Remote Services* switched on. Use the address shown there:

```bash
curl -fsSL https://github.com/edvinaskilbauskas/r36s-synth/releases/latest/download/install.sh | bash -s -- --ssh ark@192.168.1.50
```

**With the memory card in your computer** (Linux, macOS):

```bash
curl -fsSL https://github.com/edvinaskilbauskas/r36s-synth/releases/latest/download/install.sh | bash
```

**Windows**, with the card in your computer: download [install.bat](https://github.com/edvinaskilbauskas/r36s-synth/releases/latest/download/install.bat) and double-click it.

Then open **Ports > R36S Synth**. If it is not in the list yet, restart the console once.
Each installer checks the download and asks before it changes anything. To remove the synth, add `--uninstall`.

## Play it from your DAW

Put a cable from the headphone jack into your audio interface, then:

**Over Wi-Fi** (Linux). Run this on the PC and leave it open:

```bash
curl -fsSLO https://github.com/edvinaskilbauskas/r36s-synth/releases/latest/download/midi-bridge.py
python3 midi-bridge.py
```

It finds the console by itself. Pick **R36S Synth** as the MIDI output in your DAW.

**With a USB MIDI keyboard** in the OTG port: plug it in, and it plays.

**As a USB MIDI device on your PC**, through a cable: planned. It needs a kernel module that has yet to be tested on the console.

## Controls

**SELECT shows this on the console**, for the page you are on.

| | |
| --- | --- |
| Left stick, right stick | grab the cyan and the orange picture. Press the stick to reset it |
| L1 / R1 | the part before or after, along the strip at the bottom |
| Left / Right, Up / Down | choose a knob, turn it |
| R2 | play. With R2 held: Up / Down for the octave, Left / Right for chords, A to keep it playing |
| L2 held | everything moves in fine steps |
| A | connect: what should move this knob? |
| B | undo, and with L2 held redo |
| X | reset the knob. On the first page: a surprise, a relative of this sound |
| Y | all sounds |
| Start | menu: save, sound delay, voices, output, updates |
| Start + Select | quit |

On the first page the sticks move four macros, and each sound decides what those do. Press a stick to choose if it stays where you put it or springs back.

If you hear crackling, choose a longer **Sound delay** in the menu.

## MIDI controllers

Pitch bend, the sustain pedal and these work on any channel:

| Controller | Setting | Controller | Setting |
| --- | --- | --- | --- |
| 1 (mod wheel), 16, 17, 18 | macro 1, 2, 3, 4 | 7, 5 | volume, glide |
| 19, 20, 21, 22, 23 | osc 1 position, level, pan, detune, width | 24, 25, 26, 27, 28 | osc 2 position, level, pan, detune, width |
| 29, 30 | sub, noise | 74, 71, 31 | filter cutoff, resonance, drive |
| 73, 80, 81, 72 | envelope 1 attack, decay, sustain, release | 82, 83, 84, 85 | envelope 2 attack, decay, sustain, release |
| 76 | LFO 1 rate | 78 | LFO 2 rate |

MIDI over Wi-Fi listens on UDP port 5777 while the synth is open, and anyone in your network can play it. Switch it off in the menu if you do not want that.

## Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). [MIT license](LICENSE).
