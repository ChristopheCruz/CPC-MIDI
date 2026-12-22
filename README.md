<div align="center">

![CPC-MIDI: a sun shaped like a MIDI socket rises over a piano keyboard](docs/assets/img/cpc-midi.png)

```
Ready
RUN"MIDITEST
█
```

**Play your Amstrad CPC 6128 from a MIDI keyboard.**
A 6N138 MIDI module, an Arduino Pro Micro and a few wires on the printer port. The Pro Micro receives the notes, drops the clock and hands them to the CPC one at a time, as fast as it can play them. The MIDITEST program plays them on the AY-3-8912, with 8 chiptune sounds.

![Platform](https://img.shields.io/badge/Amstrad-CPC%206128-000080?style=flat-square&labelColor=FFFF00)
![MIDI](https://img.shields.io/badge/MIDI%20IN-31%2C250%20baud-000080?style=flat-square&labelColor=00FFFF)
![Firmware](https://img.shields.io/badge/firmware-Pro%20Micro%205%20V-000080?style=flat-square&labelColor=FF8000)
![Language](https://img.shields.io/badge/Z80-rasm%20assembly-000080?style=flat-square&labelColor=00FF00)
[![Release](https://img.shields.io/badge/release-v1.1-000080?style=flat-square&labelColor=FF00FF)](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest)

🇬🇧 English · [🇫🇷 Français](README.fr.md) · [🇪🇸 Español](README.es.md)

</div>

> **Tried on a real CPC 6128** on 22 December 2026: 7,294 messages received from the keyboard, none lost by the Pro Micro.

## 🔌 The wiring

![Wiring diagram: MIDI keyboard, 6N138 module, Pro Micro, CPC 6128 printer port (labels in French)](docs/assets/img/cablage.png)

| From | To | |
|---|---|---|
| Pro Micro **VCC** | module **VCC** | 5 V |
| Pro Micro **GND** | module **GND** | ground |
| module **RX** | Pro Micro **RXI** (pin 0) | incoming notes, not crossed |
| Pro Micro **GND** | CPC, any pin from **19 to 26** | ground, required |
| Pro Micro **TXO** (pin 1) | CPC **11** (BUSY), through 470 Ω | sorted notes |
| CPC **1** (STROBE), through 470 Ω | Pro Micro **2** | optional, for the synth to come |

- Use the **5 V / 16 MHz** Pro Micro: the other version cannot take the CPC's 5 V signals.
- Pin 11 must be driven by the Pro Micro only: remove any direct wire from the module.

## 💾 Getting started

1. **Firmware.** In the Arduino IDE, open `promicro/promicro.ino`, select the "Arduino Leonardo" board and upload. A ready-made `.hex` file is in the [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest).
2. **Wiring.** With everything switched off, follow the diagram above.
3. **Disk.** Put [`miditest.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest.dsk) on your Gotek or on a real disk.
4. **Without the keyboard.** Power the Pro Micro first, then run `RUN"MIDITEST` and choose test 4. You should hear **C, E, G** every 4 seconds.
5. **With the keyboard.** Plug it into the module: the test notes stop, and the CPC plays yours.

📖 **The full tutorial** (in French), with every step, check and fix, is [`docs/index.html`](docs/index.html): open it in a browser after downloading the repository, or get `cpc-midi-tutoriel.zip` from the release.

## 🎹 MIDITEST

The program's screens are in French.

![The JOUER test in MIDITEST, with its 8 sounds](docs/assets/img/jouer.png)

| Test | What it is for |
|---|---|
| **1 SONDE** (probe) | Is there a signal? Counts the edges on the cassette and BUSY inputs. |
| **2 CAPTURE** | Is it clean? Records 205 ms, decodes the bytes and gives a verdict. |
| **3 RECEPTION** | What does the keyboard say? Shows every MIDI message in plain text. |
| **4 JOUER** (play) | One voice, 8 sounds: square, octave, chorus, buzzer, triangle, sync, pluck, noise. Arrow keys, or programs 1 to 8. |

`SPACE` goes back to the menu, `RETURN` refreshes the screen at once. The **Sautes** (skipped) counter may go up: it counts the Pro Micro's wake-up bytes, not lost notes.

## 🧠 How it works

The CPC has no serial port: MIDITEST reads the signal bit by bit, one every 32 µs. While it plays a note it stops listening, and whatever arrives then is lost. The Pro Micro always listens. It stores the notes, gives the CPC 2 ms after each one, and wakes it with a harmless byte after a silence.

- **0 messages lost out of 5,912** in simulation, with very fast playing and while the screen is being drawn. Wired straight to the module, the CPC loses 5 to 15 %.
- **3 ms of delay** per note, 9 ms for the first one after a second of silence.
- **Known limit:** within 0.2 s of a program change, about one note in thirty may be missed.

## 🧪 The experiments

It took six attempts to get here. Each one has its tag, with the code and the disk of the time:

| | Attempt | On the real CPC |
|---|---|---|
| 1 | The module straight into the CPC, through the cassette port or BUSY | 🔴 often misses notes |
| 2 | Decode first, draw later | 🟠 nearly perfect |
| 3 | Eight chiptune sounds | 🔴 many errors |
| 4 | Reading bytes even while processing | 🔴 does not work |
| 5 | MIDITEST v1.1, back to what worked | 🟠 limited in fast playing (simulation) |
| 6 | A Pro Micro between the module and the CPC | 🟢 **it works** |

➡️ [The experiment log](docs/experiences.md) (in French)

## 🛠️ Building and testing

```bash
RASM=/path/to/rasm ./build.sh      # the disk (build.bat on Windows)
pip install z80
python tools/test_miditest.py      # MIDITEST on a simulated CPC (32 tests)
python tools/test_loader.py        # the loading screen (5 tests)
python tools/test_promicro.py      # the firmware and the whole chain (18 tests, needs g++)
```

## 📁 Layout

| Folder | Contents |
|---|---|
| `promicro/` | the Pro Micro firmware (Arduino) |
| `src/` | MIDITEST and its loader (Z80 assembly, rasm) |
| `build/` | the ready-to-use disk |
| `docs/` | the tutorial, the experiment log, the pictures |
| `tools/` | the simulated CPC, the tests, the loading screen, the screenshots |

## 🗺️ What's next

A **chiptune synth** for the CPC, played from the MIDI keyboard. With the STROBE wire, the CPC will fetch the notes when it is ready.

See also [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16), the chiptune sequencer, and [CPC DISK](https://github.com/ChristopheCruz/CPC-DISK), the disk editor.

## 📜 License

[MIT](LICENSE). The tutorial's fonts (Press Start 2P, VT323) are under the [OFL](docs/assets/fonts). Amstrad, Schneider, CPC and Arduino are trademarks of their respective owners.
