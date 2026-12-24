# Build guide

It takes about an hour, most of it reading. If your Pico has its pins soldered on, you can do all of it without soldering by wrapping the leads round
the pins, but solder holds better, and a loose joint is the one thing that ruins every reading.

## 1. The parts

- **A Raspberry Pi Pico W.** The WH is the same with pins on. A plain Pico works on USB only. A Pico 2 or 2 W works in my first tests, with fewer frequencies to pick from; I have not used one through the balun.
- **Two 1 k resistors**, 1 %, the ordinary small kind (1/4 watt).
- **A 9:1 balun** with two screws on one side and an SMA socket on the other, for antennas. Mine is a Nooelec Balun One Nine v2. Without it you can measure parts and short cables right on the two wires.
- **Three 100 ohm resistors**, 1 %, for setting it. More sizes (10, 220, 330) make it truer later on.
- Some thin hook-up wire, and a USB cable that carries data (some only charge).
- A small piece that turns the SMA socket into something you can touch a wire to, like a male-to-male SMA adapter.

## 2. The wiring

![Wiring picture](wiring.svg)

| From | Through | To |
|---|---|---|
| GP14 (pin 19) | 1 k resistor | GP26 (pin 31) |
| GP15 (pin 20) | 1 k resistor | GP27 (pin 32) |
| GP13 (pin 17) | a wire | GP28 (pin 34) |
| GP26 (pin 31) | a wire, 2 to 4 inches | one screw of the balun |
| GP27 (pin 32) | a wire, 2 to 4 inches | the other screw |

And this is mine, seen from the back, without the balun. The white wire is GP13 to GP28. One resistor lies bare, the other is inside the yellow tube:

![A finished one](pictures/pico-wired.jpg)

The numbers in brackets count round the board, seen from the front with the USB plug up: pin 1 is next to the USB plug on the left, pin 40 next to it on the right.

Things that matter:

- **The two resistors lie right across the Pico**, from one side to the other. They cross in the middle. Keep them apart, and put a bit of sleeve on the legs: a bare one runs close over other pins.
- **The resistors belong at the Pico's end**, not at the balun's end. Behind them the wires carry much less tone, so they matter less.
- **Twist the two wires to the balun together.** I tried it: with a 50 ohm resistor on, twisted wires read 1.04, wires a little apart 1.14, and wires spread wide 1.22. If you can, put shrink tube over them.
- **Nothing goes to a ground pin.** The Pico only needs its USB cable.
- **Fasten everything to one board** before you set it. How long the wires are hardly matters. That they do not move afterwards matters a lot.

**About the balun:** some baluns have one screw joined to the outside of the SMA socket, inside the box. Then the USB cable becomes part of what you measure. To check: with nothing connected, measure with an ohm meter
from each screw to the threads of the SMA socket. No connection on both is what you want. If one is joined, use the Pico on a charger and Wi-Fi, or cut the joint if your balun has a jumper for it.

## 3. The program onto the Pico

**The easy way, for a Pico or a Pico W:** hold the BOOTSEL button, plug it into the PC, let go, and drag the right file from [firmware/](../firmware/README.md) onto the small drive that comes up. It holds MicroPython and the measuring program, and wipes whatever was on that Pico before. Then go on with [step 4](#4-the-program-on-the-pc).

**By hand, or for a Pico 2:** put MicroPython on it, and let the page do the rest.

1. Get the newest one for your board from [micropython.org/download](https://micropython.org/download/): pick **Pico W**, and take the newest `.uf2` file that is a release. I use 1.29.0.
2. Hold the BOOTSEL button on the Pico, plug it into the PC, let go. A small drive comes up, called RPI-RP2.
3. Copy the `.uf2` file onto that drive. The drive goes away by itself: the Pico has started again.

Take care to pick the right board. A Pico and a Pico W make the very same little drive, and the wrong file goes on without a word.

## 4. The program on the PC

**With the Windows program:** unpack the zip and double-click `Homebrew VNA.exe`.

**With the source:** you need Python 3.10 or newer on the PC. Then, in this folder:

```
python -m pip install -r requirements.txt
python pc/bench_app.py --open
```

A page opens, and it finds the Pico. If it says that there is no measuring program on it yet, press **NEW PROGRAM**, and it goes on by itself. If there was a program of yours on that Pico, a copy of it goes into `data/bench/pico-saved/` first. (On Linux your user has to be in the group `dialout` to use the USB port.)

## 5. Check the joints

Close the program from step 4 first (close its window): only one at a time can use the cable. Then double-click `Check the wiring.bat`, or with the source:

```
python pc/joints.py
```

This looks at your wiring with the Pico's own weak pulls first, so a wrong wire can not hurt anything. It tells you in words if a resistor is missing, if a wire went to the wrong pin, and if a joint is bad.
Do it once without the balun and once with it.

## 6. Start it

Double-click `Homebrew VNA.exe`, or with the source `start.bat`. Or:

```
python pc/bench_app.py
```

and open http://127.0.0.1:8861/. The top line should say Pico W, and the tiles show its state.

Now [set it](calibrating.md). Until you have done that, it can not say anything.

## If it does not work

| It says | Do this |
|---|---|
| no Pico with MicroPython on the USB | another USB cable (many only charge); step 3 again |
| no measuring program yet | press NEW PROGRAM on the page |
| the port cannot be opened | another program has the Pico: only one at a time can, so close it |
| OPEN and SHORT read the same | a wire is loose, or the short does not touch. `python pc/joints.py` |
| the numbers jump | a loose joint. JOBS, TRIM shows it live: wiggle one after the other |
