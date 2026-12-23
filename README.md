<div align="center">

![CPC-MIDI: a sun shaped like a MIDI socket rises over a piano keyboard](docs/assets/img/cpc-midi.png)

```
Ready
RUN"MIDITEST
█
```

**Play your Amstrad CPC 6128 from a MIDI keyboard.**
A 6N138 MIDI module, an Arduino Pro Micro and a few wires on the printer port. The Pro Micro receives the notes, drops the clock and hands them to the CPC one at a time, as fast as it can play them. The MIDITEST program plays them on the AY-3-8912, with 24 chiptune sounds and pitch bend.

![Platform](https://img.shields.io/badge/Amstrad-CPC%206128-000080?style=flat-square&labelColor=FFFF00)
![MIDI](https://img.shields.io/badge/MIDI%20IN-31%2C250%20baud-000080?style=flat-square&labelColor=00FFFF)
![Firmware](https://img.shields.io/badge/firmware-Pro%20Micro%205%20V-000080?style=flat-square&labelColor=FF8000)
![Language](https://img.shields.io/badge/Z80-rasm%20assembly-000080?style=flat-square&labelColor=00FF00)
[![Release](https://img.shields.io/badge/release-v1.2-000080?style=flat-square&labelColor=FF00FF)](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest)

🇬🇧 English · [🇫🇷 Français](README.fr.md) · [🇪🇸 Español](README.es.md)

🌐 **[The website](https://cpc-midi.slr-ai.com/)** · 🎧 [Hear the 24 sounds](https://cpc-midi.slr-ai.com/#sounds) · 📖 [The tutorial](https://cpc-midi.slr-ai.com/tutorial.html)

</div>

> **Tried on a real CPC 6128** on 22 December 2026, with MIDITEST v1.1: 7,294 messages received from the keyboard, none lost by the Pro Micro.

## 🔌 The wiring

![Wiring diagram: MIDI keyboard, 6N138 module, Pro Micro, CPC 6128 printer port](docs/assets/img/cablage-en.png)

| From | To | |
|---|---|---|
| Pro Micro **VCC** | module **VCC** | 5 V |
| Pro Micro **GND** | module **GND** | ground |
| module **RX** | Pro Micro **RXI** (pin 0) | incoming notes, not crossed |
| Pro Micro **GND** | CPC, any pin from **19 to 26** | ground, required |
| Pro Micro **TXO** (pin 1) | CPC **11** (BUSY), through 470 Ω | clean notes |
| CPC **1** (STROBE), through 470 Ω | Pro Micro **2** | optional, for the synth to come |

- Use the **5 V / 16 MHz** Pro Micro: the other version cannot take the CPC's 5 V signals.
- Pin 11 must be driven by the Pro Micro only: remove any direct wire from the module.
- There is another wiring, through the cassette socket, but [it does not work](#cassette).

## 💾 Getting started

1. **Firmware.** In the Arduino IDE, open `promicro/promicro.ino`, select the "Arduino Leonardo" board and upload. A ready-made `.hex` file is in the [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest).
2. **Wiring.** With everything switched off, follow the diagram above.
3. **Disk.** Put [`miditest-en.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-en.dsk) on your Gotek or on a real disk. It also comes in [French](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-fr.dsk) and [Spanish](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-es.dsk).
4. **Without the keyboard.** Power the Pro Micro first, then run `RUN"MIDITEST` and choose test 4. You should hear **C, E, G** every 4 seconds.
5. **With the keyboard.** Plug it into the module: the test notes stop, and the CPC plays yours.

📖 **[The full tutorial](https://cpc-midi.slr-ai.com/tutorial.html)** details every step, with the checks and the fixes. Offline, open `docs/tutorial.html` after downloading the repository.

## 🎹 MIDITEST

| ![The MIDITEST v1.2 menu: the project's picture above the four tests](docs/assets/img/en/menu.png) | ![The PLAY test: 24 sounds, the last note, the pitch wheel and a piano keyboard](docs/assets/img/en/jouer.png) |
|---|---|
| **The menu.** `1` to `4` start a test, `E` changes the input: BUSY or cassette. | **4 PLAY.** One note at a time, 24 sounds. Arrow keys, or programs 1 to 24. The pitch wheel bends the note by ±2 semitones. |
| ![The PROBE test: 84 edges on BUSY, none on the cassette input](docs/assets/img/en/sonde.png) | ![The CAPTURE test: 12 bytes decoded on BUSY, verdict OK](docs/assets/img/en/capture.png) |
| **1 PROBE.** Is there a signal? Counts the edges on the cassette and BUSY inputs. | **2 CAPTURE.** Is it clean? Records 205 ms, decodes the bytes and gives a verdict. |
| ![The signal drawn: an eight-note chord on the BUSY line](docs/assets/img/en/trace.png) | ![The RECEIVE test: notes, modulation, pitch wheel and program in plain text](docs/assets/img/en/reception.png) |
| **2 CAPTURE, `T` key.** The signal, drawn bit by bit: here an eight-note chord. | **3 RECEIVE.** What does the keyboard say? Shows every MIDI message in plain text. |

**The 24 sounds:** 1 square · 2 octave · 3 chorus · 4 buzzer · 5 triangle · 6 sync · 7 pluck · 8 noise · 9 vibrato · 10 echo · 11 bass · 12 organ · 13 strings · 14 bell · 15 fifth · 16 major chord · 17 minor chord · 18 major arpeggio · 19 minor arpeggio · 20 octave arpeggio · 21 laser · 22 coin · 23 siren · 24 drum kit (one drum per key)

`SPACE` goes back to the menu. `RETURN` shows the counters at once, but wait until you stop playing: a note could be missed. The **Skips** counter may go up: it counts the Pro Micro's wake-up bytes, not lost notes.

## 🧠 How it works

The CPC has no serial port: MIDITEST reads the signal bit by bit, one every 32 µs. While it plays a note it stops listening, and whatever arrives then is lost. The Pro Micro always listens. It stores the notes, gives the CPC 2 ms after each one, and wakes it with a harmless byte after a silence.

- **0 messages lost out of 36,472** in simulation: very fast playing, pitch wheel, sound changes, notes while the screen is being drawn. Wired straight to the module, the CPC loses 5 to 17%.
- **3 ms of delay** per note, 9 ms for the first one after a second of silence.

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

<a id="cassette"></a>

### 📼 The cassette socket wiring

> 🔴 **This wiring does not work.** It is kept among the tests: do not build it to play.

![Cassette wiring diagram, marked "does not work": MIDI keyboard, 6N138 module powered by a USB charger, CPC 6128 TAPE socket](docs/assets/img/cassette-en.png)

| From | To | |
|---|---|---|
| USB charger **5 V** | module **VCC** | 5 V |
| USB charger **0 V** | module **GND** | ground |
| module **GND** | CPC, TAPE socket pin **2** | ground |
| module **RX** | CPC, TAPE socket pin **4** (DATA IN), through 4.7 kΩ | notes do not get through properly |

The TAPE socket was made for the sound of a tape recorder. The same signal gets through BUSY, on the printer port. MIDITEST can still listen to the cassette input: `E` in the menu selects it, and PROBE and CAPTURE always show both side by side.

## 🛠️ Building and testing

```bash
RASM=/path/to/rasm ./build.sh      # the three disks (build.bat on Windows)
pip install z80
python tools/test_miditest.py      # MIDITEST on a simulated CPC (51 tests)
python tools/test_loader.py        # the loading screen (6 tests)
python tools/test_promicro.py      # the firmware and the whole chain (20 tests, needs g++)
python tools/test_lang.py          # every screen, in the three languages (12 tests)
python tools/test_site.py          # the website and the READMEs (17 tests)
python tools/gen_site.py           # rebuilds the website's pages
```

## 📁 Layout

| Folder | Contents |
|---|---|
| `promicro/` | the Pro Micro firmware (Arduino) |
| `src/` | MIDITEST and its loader (Z80 assembly, rasm) |
| `build/` | the ready-to-use disks, one per language |
| `docs/` | the website in three languages, the experiment log, the pictures |
| `tools/` | the simulated CPC, the tests, the program's translations (`lang.py`), and what builds the website: pages, sounds, video, screenshots |

## 🗺️ What's next

A **chiptune synth** for the CPC, played from the MIDI keyboard. With the STROBE wire, the CPC will fetch the notes when it is ready.

See also [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16), the chiptune sequencer, and [CPC DISK](https://github.com/ChristopheCruz/CPC-DISK), the disk editor.

## 📜 License

[MIT](LICENSE). The website's fonts (Press Start 2P, VT323) are under the [OFL](docs/assets/fonts), and so is MIDITEST's, derived from Press Start 2P. Amstrad, Schneider, CPC and Arduino are trademarks of their respective owners.
