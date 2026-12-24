# Setting it

Between the Pico and your antenna sit two resistors, two wires and a balun, and none of them is perfect. You do not have to know what they do. You show it three things you
**do** know, and it works out everything in between by itself. After that it reads what is on the plug, and only that.

You do this once, and again whenever you change the wires. It takes about five minutes.

## The three steps

Do them on the SMA socket of the balun, where the antenna will go. (Without a balun: on the bare ends of the two wires, and then it holds for what you clip on there.) On the page: **BENCH**, the box **SET IT**. Or **JOBS**, **SET IT UP**, which leads you through it one step at a time.

| | Put on the plug | Press |
|---|---|---|
| 1 | **Nothing at all.** Do not touch it. | OPEN |
| 2 | **A short bare wire** from the middle to the outside, touching well on both. | SHORT |
| 3 | **Two 100 ohm resistors side by side**: that is 50 ohms. The box next to the key must say 50. | RESISTOR |

Each one takes under a minute. Any size from about 10 to 330 ohms works for step 3, if you type the right number in the box. It does not have to be 50.

## The proof

Now take the two resistors off and put **one 100 ohm** on. Press **PROOF**. It has never seen this one, and it must read **2.00**.

| It reads | |
|---|---|
| 1.95 to 2.05 | right |
| 1.90 to 2.10 | good enough to build antennas |
| anything else | something moved or did not touch. Do the three steps again |

The proof is kept. From then on every reading says how far off it may be, going by what the proof was off near that frequency.

## Do it well

- **Short legs, always in the same place.** Every inch of wire counts: an inch makes about 20 nanohenries. I once had a clip lead with 18 inches of wire in the way, and my 50 ohms was not 50 any more.
- **If you use a clip**, let its teeth press the resistor's leg right onto the socket's threads.
- **Same way each time.** If you used an adapter for the short, use it for the open and the resistor too.
- **Do not move the wires between the Pico and the balun afterwards.** If you did, set it again.
- **With and without the balun are two different things.** Put it on or take it off, and you have to set it again.

## Truer still: ONE MORE

If you have other resistors (10, 220, 330 ohms), put one on, type its size in the box next to **ONE MORE**, and press it. You can add three. With more known parts than it needs, it takes the best fit through all of them.
In my measurements a 50 ohm resistor was off by 0.023 (of the reflection) with three parts and by 0.014 with five.

## The proof I got

One 100 ohm on my own build, after the three steps with 50 ohms:

| MHz | lowest | highest |
|---|---|---|
| 1 to 2 | 1.98 | 1.98 |
| 2 to 30 | 1.96 | 2.07 |
| 30 to 40 | 2.00 | 2.03 |
| 40 to 50 | 2.01 | 2.06 |
| 50 to 57 | 2.03 | 2.08 |

## What about WIRE

If your antenna sits on longer wires than the resistors did, the reading has those inches in it. Put a 50 or 100 ohm resistor at the end of the longer wires, measure it once, and press **WIRE**: it works out how many inches there are too many
and takes them out. Or type them in.

## Where it is kept

The table is kept on the PC (`data/bench/settings/`) and on the Pico itself. Plug the Pico into another PC and it brings its table with it. The one before is never thrown away: it goes to `settings/old/`.
