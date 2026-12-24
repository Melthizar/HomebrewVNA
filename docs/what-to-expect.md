# What to expect

## What it is good for

- Trimming a dipole, a vertical, a loop or a whip from 160 m up to 6 m, CB included.
- Finding where an antenna really works, and how wide.
- Seeing whether a balun or a tuner does its job.
- Learning what a Smith chart tells you, with your own antennas on it.

## How true it is

A 100 ohm resistor has to read 2.00. Right on the two twisted wires it read 1.98 to 2.07 from 1 to 54 MHz, and through the balun 1.96 to 2.08 from 1 to 57 MHz.

Earlier, with an older program and no balun, I tried five resistors from 2 to 30 MHz. These are the middle values:

| Resistor | should read | read |
|---|---|---|
| 50 ohm (two 100s) | 1.00 | 1.04 |
| 100 ohm | 2.00 | 2.02 |
| 10 ohm | 5.00 | 4.84 |
| 220 ohm | 4.40 | 4.39 |
| 1 k | 20 | 20.2 |

- **Close to a perfect match it is weakest**, like every analyzer: is it 1.05 or 1.10? It can not really say. It does not matter for an antenna either.
- **Between 15 and 23 MHz it used to be roughest.** A 10 ohm resistor read up to 6.2 there. The program does that stretch another way now, and 100 ohms reads right all through it. I have not tried the 10 ohm one again.
- **Very high SWR is only "very high".** Over 20 or so, do not read much into the number.

## What it can not do

- **Nothing over 54 MHz.** No 2 meters, no 70 cm. Above that it keeps still on purpose: that is television.
- **One plug only.** It sees what comes back from an antenna, not what goes through a filter. On the NANOVNA face the second plug is there, but nothing is connected to it.
- **Not every frequency.** The Pico can only make certain exact tones: 140 of them on 80 meters, 41 on 40 meters, 23 on 20 meters, 11 on CB, 33 on 10 meters, 21 on 6 meters. It takes the nearest one and tells you which, and between two of them it draws a straight line.
- **It does not say how well an antenna hears.** No SWR meter does. A 50 ohm resistor has a perfect SWR and hears nothing.
- **It is slow next to a real NanoVNA**: I measured 41 frequencies a second on the USB cable, and 26 in CAREFUL and while setting it, where every bare look goes to the PC.

## What I have not proved yet

I want to be straight about this. These work on made-up antennas and cables, with tests, but on the real thing I have had them little or not at all:

- **CABLE** on one real cable only: 3 feet 7 inches of TV coax on two 8 inch clip leads. At first it read 3 feet 11, because of the leads. Now the program takes such leads out and says 3.6 feet, but I worked that out on this very cable, so yours is the real test. On made-up cables the length was right within 0.2 %. The speed of your cable decides: a foam cable called RG-58 is not the RG-58 in the table.
- **CABLE OHMS** on a real cable.
- **FIX IT** with real coils and capacitors.
- **LISTEN**, and the warning about strong stations.
- **WHAT IS THIS** on more than one real antenna. That one was a loop of wire, and it said so. On parts it did well: a 22 pF capacitor read 24.4 pF, and 18 inches of wire in a loop read 481 nH, "like 18 inches of wire in a loop".
- **Hours on a battery.** My power bank switched itself off after half a minute, because the Pico takes so little. A charger works.

If you try one of these, tell me how it went.

## Things that fool every antenna analyzer

- **The cable can be part of the antenna.** If the reading changes when you move or hold the cable, it is. JOBS, HOLD THE CABLE tests just that. The cure is a choke right at the antenna.
- **A lossy cable makes any antenna look good.** With 3 dB lost one way, an open end reads an SWR of about 3.
- **A strong station close by** gets into the reading. Try again at another time of the day.
- **Your own hand, the desk, the PC.** Step back when it measures.

## The rules

With an antenna on the plug, this sends a weak tone, about half a milliwatt by my math. So:

- **It never puts a tone on the bands the FCC has closed to everybody** (47 CFR 15.205: distress, radio astronomy and so on), nor on the time signals of WWV, nor over 54 MHz. That is built in (`pc/tones.py`).
- **It stops by itself.** Measuring over and over ends after 3 minutes.
- **Measure only the span you need**, and do not leave it running.
- In the USA home-built devices for your own use, five or fewer and not from a kit, need no approval, but the builder is expected to meet the limits as well as practicable, must not cause interference, and has to stop if told to (47 CFR 15.23 and 15.5).
  With a good antenna on it this can go over the general limit for its field strength (47 CFR 15.209). Bought analyzers send as much or more, and I found nothing official that says outright what goes for an analyzer on an antenna. I am not a lawyer. Decide for yourself.
- **In another country other rules hold**, and the band plan in here is the American one.

## Do not break anything

- **Never this and a radio on one antenna at once.** No splitter, no switch that joins them for a moment.
- **Never on an antenna while somebody transmits into it or right next to it.** The Pico's pins stand 3.3 volts.
- **Take it off the antenna when there is thunder about.** There is nothing in it against static or lightning.
