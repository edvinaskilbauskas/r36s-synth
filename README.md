# R36S Synth

[![Build and test](https://github.com/edvinaskilbauskas/r36s-synth/actions/workflows/build.yml/badge.svg)](https://github.com/edvinaskilbauskas/r36s-synth/actions/workflows/build.yml)

A wavetable synthesizer for the R36S handheld. Send it notes from your DAW, and record the sound from the headphone jack.

![The oscillator page](docs/screen.png)

> **Early version.** It passes its tests on a PC and on ARM servers, but has not been measured on a real console yet.

- Two wavetable oscillators, each with up to 7 unison voices, a sub oscillator and noise
- Low, band and high pass filters with drive, two envelopes, two LFOs
- Up to 32 notes at once, calculated on three CPU cores
- Knobs in your DAW work: see [MIDI controllers](#midi-controllers)
- Updates itself: **Start > Look for updates**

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

## Buttons

| | |
| --- | --- |
| L1 / R1 | other page |
| Up / Down, Left / Right | choose a setting, change it |
| R2 / L2 held | change in small or large steps |
| A | play a note |
| X | reset the setting |
| Y | presets |
| Start | menu: save, sound delay, voices, output, updates |
| Start + Select | quit |

If you hear crackling, choose a longer **Sound delay** in the menu.

## MIDI controllers

Pitch bend, the sustain pedal and these work on any channel:

| Controller | Setting | Controller | Setting |
| --- | --- | --- | --- |
| 1 | osc 1 position | 24 | osc 2 position |
| 20, 21, 22, 23 | osc 1 level, pan, detune, width | 25, 26, 27, 28 | osc 2 level, pan, detune, width |
| 74, 71 | filter cutoff, resonance | 75, 31 | envelope 2 to filter, drive |
| 73, 80, 81, 72 | envelope 1 attack, decay, sustain, release | 82, 83, 84, 85 | envelope 2 attack, decay, sustain, release |
| 76, 77 | LFO 1 rate, amount | 78, 79 | LFO 2 rate, amount |
| 86, 87 | envelope 2 to osc 1, osc 2 position | 29, 30, 5, 7 | sub, noise, glide, master volume |

MIDI over Wi-Fi listens on UDP port 5777 while the synth is open, and anyone in your network can play it. Switch it off in the menu if you do not want that.

## Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). [MIT license](LICENSE).
