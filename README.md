# Homebrew VNA

**An antenna analyzer you build yourself out of a Raspberry Pi Pico W, two resistors and a piece of wire.**
It measures SWR and impedance from 1 to 54 MHz and shows it on a page on your PC or your phone. Add a small 9:1 balun and it takes antennas on a coax cable.

![The whole thing: a Pico W, two resistors, one white wire and two twisted wires in yellow tube](docs/pictures/pico-wired.jpg)

That is all of it. The second resistor is inside the yellow tube. There is no bridge, no mixer and no signal generator chip: the Pico makes the tone, the Pico listens to it, and the PC does the math.

I wanted my own SWR meter, and I had a Pico W, some resistors and a balun lying around. It turned out that is all it takes.

![A loop of wire measured through the balun: SWR chart, Smith chart, impedance](docs/pictures/real-loop.png)

*A real reading: a plain loop of wire, through the balun. It was never made for 50 ohms, and it shows.*

**Jump to:** [Get it](#get-it) · [What it does](#what-it-does) · [How good is it](#how-good-is-it) · [What you need](#what-you-need) · [Schematic](#schematic) · [Try it without hardware](#try-it-now-without-any-hardware) · [Build it](#build-it) · [Warnings](#two-warnings) · [Help me make it better](#help-me-make-it-better)

## Get it

| | What you do |
|---|---|
| **For the Pico** | Drag one file onto it: [homebrew-vna-pico-w.uf2](firmware/homebrew-vna-pico-w.uf2) for a Pico W, [homebrew-vna-pico.uf2](firmware/homebrew-vna-pico.uf2) for a plain Pico. MicroPython is in it already. [How](firmware/README.md) |
| **For a Windows PC** | Get `homebrew-vna-windows.zip` from the [Releases](https://github.com/Melthizar/HomebrewVNA/releases/latest), unpack it, double-click `Homebrew VNA.exe`. You do not need Python. Windows 10 or 11, 64 bit |
| **For Mac and Linux, or from the source** | Get Python 3.10 or newer and this folder, then `sh start.sh` (on Windows `start.bat`). It fetches the two things it needs by itself |

The Windows program is not signed, so Windows may say it does not know it: More info, Run anyway. If you do not like that, use the source; it is the same program, and `tools/windows_program.py` makes the exe out of it.

I have only tried all this on Windows. The Mac and Linux way should work, but nobody has done it yet as far as I know.

## What it does

- **SWR in big numbers**, with an SWR chart, a Smith chart, impedance, and the width under 2:1.
- **Tells you which way to cut.** Type in the frequency you want, and it says SHORTER or LONGER and by how many percent.
- **USB or Wi-Fi.** With Wi-Fi the Pico can sit out at the antenna on a charger while you look at the page inside.
- **Your phone too**, if you let it in with a six-figure number.
- **Three ways to use it**, with keys on top of the page:

| BENCH | NANOVNA | JOBS |
|---|---|---|
| ![BENCH](docs/pictures/bench.png) | ![NANOVNA](docs/pictures/nanovna.png) | ![JOBS](docs/pictures/jobs.png) |
| Every chart at once. Keep readings, lay them over each other, save them as `.s1p` files. | A screen that works like a NanoVNA-H or H4: menus, markers, taps and lever. Handy if you know that one, or want to learn it. | Pick one job, get one big answer. |

The jobs: check an antenna on one band, try all bands, trim it live (it can talk or give a climbing tone while you cut), tell what is hanging on the plug, find how long a cable is and where it is broken,
and say which coil or capacitor would fix a bad match.

![WHAT IS THIS, asked about the loop](docs/pictures/real-what-is-this.png)

*WHAT IS THIS, on the same loop. Nobody told it what was on the plug.*

## How good is it

All of this is measured on my own build, on real parts:

| On the plug | should read | read |
|---|---|---|
| 100 ohm resistor, right on the two wires, 1 to 54 MHz | SWR 2.00 | 1.98 to 2.07 |
| 100 ohm resistor, through the balun, 1 to 57 MHz | SWR 2.00 | 1.96 to 2.08 |
| 22 pF capacitor | 22 pF | 24.4 pF, legs and all |
| TV coax, 3 feet 7 inches, on two clip leads | 3.6 feet | 3.6 feet, after I taught it about clip leads on this very cable |

It measures about 40 frequencies a second.

That is good enough to build and trim antennas with. It is not a lab instrument, and a real NanoVNA is faster and goes far higher in frequency.
[What to expect](docs/what-to-expect.md) says what it can not do and what I have not proved yet. Please read that one before you trust it.

## What you need

| Part | Price I saw | |
|---|---|---|
| Raspberry Pi Pico W (or WH, with the pins already soldered) | about $6 to $8 | a plain Pico works too, on USB only |
| 2 resistors, 1 k, 1 % | cents | the only parts of the circuit |
| resistors to set it with: three 100 ohm, 1 % | cents | two side by side make 50, one alone is the proof |
| a few inches of wire, a USB cable | | |
| for antennas: a 9:1 balun with an SMA socket | about $15 to $40 | I used a Nooelec Balun One Nine v2 |

The prices are from store pages in December 2026, so look before you buy. For resistors, coils, capacitors and short cables you do not need the balun.

## Schematic

![The schematic, drawn in KiCad](hardware/homebrew-vna-schematic.png)

The balun (T1) and its SMA socket (J2) are crossed out because mine are off right now. For antennas they go on A and B; for parts and short cables you do not need them.

- The **KiCad project**, a PDF and a parts list: [hardware/](hardware/README.md)
- Which wire goes where, as a picture: [build guide](docs/build-guide.md)
- Everything on one page, to pass around: [one-page.png](docs/pictures/one-page.png)

## Try it now, without any hardware

With the Windows program: double-click `Try it without a Pico.bat`.

With the source and [Python](https://www.python.org/downloads/) 3.10 or newer: double-click `start-pretend.bat`, or do it by hand, on any system:

```
python -m pip install -r requirements.txt
python pc/bench_app.py --pretend
```

Then open http://127.0.0.1:8862/ in your browser. The strip on top is the made-up plug: it hangs things on it.

The first time you have to set it, just like a real one. It takes a minute and is good practice:

1. On the strip press **OPEN**, then the **OPEN** key in the box SET IT. Wait until it says done.
2. **SHORT** on the strip, then the **SHORT** key.
3. **50 OHM** on the strip, then the **RESISTOR** key.
4. Now hang the antenna on it: **DIPOLE 7.1**, and press **START**.

Want to look at real readings? There are three in [examples/](examples/README.md).

## Build it

1. [Build guide](docs/build-guide.md): the wiring, step by step, and the program onto the Pico.
2. [Setting it](docs/calibrating.md): open, short, one resistor, and the proof that it is right.
3. [Using it](docs/using-it.md): the three faces, Wi-Fi, the phone.
4. [What to expect](docs/what-to-expect.md): how true it is, what it can not do, the rules about sending a tone.
5. [How it works](docs/how-it-works.md): for the curious.

## Two warnings

- **Never have this and a radio on the same antenna at the same time.** Its tone is weak, about half a milliwatt by my math, but that is a lot for the input of a receiver.
- **With an antenna on it, it sends.** Weakly, but it does. Measure the band you need, not everything all day. More in [What to expect](docs/what-to-expect.md#the-rules).

## Help me make it better

I am not an engineer, so I would like to hear what you think:

1. Is 1 k the best size for the two resistors?
2. Both test wires carry the tone, and neither is ground. Is there a simple way to feed coax without a balun?
3. What would protect GP26 and GP27 from static on an outdoor antenna?
4. Where would you put an SMA socket?
5. Is there a cheap way past 54 MHz?

If you build one, tell me what your 100 ohm resistor reads.

## What is in here

| | |
|---|---|
| `firmware/` | the ready-made files to drag onto a Pico |
| `pico/` | the source code of what runs on the Pico (MicroPython) |
| `pc/` | the source code of what runs on the PC (Python), and of the page it shows |
| `tools/` | what makes the ready-made files out of the source |
| `hardware/` | the schematic as a KiCad project, PDF and picture, and the parts list |
| `examples/` | three real readings to look at |
| `docs/` | the guides, drawings and pictures |
| `tests/` | tests that need no hardware: `python tests/test_bench.py` and the others |

The code was written for this project by Claude, Anthropic's AI, while I built it, measured with it and said what was wrong. The NANOVNA screen works like a NanoVNA; it is not one and holds none of its code.

## Licence

[MIT](LICENSE), all of the source code. MicroPython and what is in it have [their own terms](firmware/LICENSES.txt). Do what you like with it. It comes with no warranty: you build it, you hook it up, you are responsible for what it sends.

<sub>Raspberry Pi is a trademark of Raspberry Pi Ltd. This is my own project and has nothing to do with them, nor with the makers of the NanoVNA.</sub>
