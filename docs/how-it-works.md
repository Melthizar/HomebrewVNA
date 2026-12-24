# How it works

## The idea

An antenna on a cable is a load, like a resistor, only that it changes with frequency and pushes the timing around. If you send a tone into it through a resistor you know, the voltage left on the load, its size and its timing, tells you what the load is.

That is the whole circuit:

![Schematic](schematic.svg)

1. **The Pico makes a tone on two pins**, GP14 and GP15, one up while the other is down. It comes from the PIO, a tiny processor in the chip that does nothing else, so it is steady to the tick.
2. **Each goes through 1 k** to one side of the balun. The balun shows the Pico nine times what is on the plug: 50 ohms look like 450, which is a good fit for the 1 k resistors.
3. **The Pico's converter looks at both sides** of the balun with GP26 and GP27.
4. **GP13 makes a copy of the tone** that goes nowhere but into GP28. It is the ruler: the other two are measured against it, so it does not matter that the converter fades at high frequencies.

What comes out for each frequency is one number with a size and an angle: (one side - other side) / copy.

## Hearing 50 MHz with a slow converter

The converter looks some 480,000 times a second at best, far too slow to follow a 50 MHz tone. It does not have to. When you film a wagon wheel, it seems to turn slowly, because each picture catches it a bit further round.
The same happens here: the fast tone shows up as a slow one. The program knows exactly how fast both go, so it knows where the slow one must be, and works out its size and timing there.

The tone is a square wave, so it has overtones, and they fold down as well. For every frequency the program picks a pace for the converter at which the tone lands on a spot of its own. If there is no such pace, it does not use that frequency.

By this the converter in a Pico hears up to about 57 MHz with the plain tone.

## Two ways to read

The looks of one frequency are 6 KB, and sending them takes longer than taking them. So the Pico can also do the one big sum itself and send only the result. The PC does not take that on faith: for the first frequencies it asks for both, compares, and only goes on with the fast way if they agree. For the table, the proof and CAREFUL it always takes the bare looks.

## The table

Resistors, pins, wires and the balun all bend the number. But whatever sits between the Pico and the plug, for one frequency three numbers describe all of it. So measure three things you know (nothing, a short, a resistor), solve for the three numbers, and from then on you can turn any
reading into what is really on the plug. That is [setting it](calibrating.md). With more than three known parts it takes the best fit (least squares).

It does this at about 250 frequencies, and draws a straight line for the ones between.

## One frequency, two ways to make it

There is one odd thing in it. A tone is the chip's clock divided by a whole number of steps. The same 20 MHz can be made with 3 steps, or 4, or 5, from different clocks. You would think it does not matter. It does: they read a little differently, most of all around 20 MHz, and I do not know why.

For the table's own frequencies that falls out. Between them it does not, and my readings had bumps there that no antenna made. The cure: every stretch of the band has one number of steps and sticks to it, in the table and in every reading. From 14 to 27 MHz that made
the frequencies in between about four times truer.

## Who does what

| | |
|---|---|
| `pico/bench.py` | makes a tone, looks at three pins, hands the bare looks over |
| `pico/adder.py` | adds one tone's looks up on the Pico itself, so ten numbers go to the PC and not 6 KB |
| `pico/main.py` | the same over Wi-Fi |
| `pc/tones.py` | which frequencies can be made, and which must never be sent |
| `pc/reader.py` | from bare looks to one number for each frequency |
| `pc/sums.py` | the table, SWR, impedance. `python pc/sums.py` tries it on 350 made-up antennas |
| `pc/bench_app.py` | runs it all and serves the page |
| `pc/jobs.py`, `cable.py`, `detective.py`, `fixit.py`, `ear.py` | the jobs |
| `pc/nano/` | the NANOVNA face |
| `pc/web/` | the page. It only draws and sends what you press; every number comes from the program |

## The tests

None of them needs a Pico:

```
python tests/test_bench.py
python tests/test_jobs.py
python tests/test_nano.py
python tests/test_pico.py
python tests/test_door.py
```

They run a made-up Pico with a made-up balun and antennas whose true values are known, and check that the same values come back. `test_nano.py` also opens the pictures it saves if Pillow is there (`pip install pillow`), and leaves that out if not.
