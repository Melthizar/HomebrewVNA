# Examples

Three real readings from my own build, all through the 9:1 balun.

| File | What it is | What to see |
|---|---|---|
| `100-ohm-through-the-balun` | one 100 ohm resistor on the plug | it has to read an SWR of 2.00 everywhere. It reads 1.96 to 2.08 |
| `loop-of-wire` | a plain loop of wire, about 21 feet | in tune at 24 and 45 MHz, and a bad match everywhere: a loop like that is not 50 ohms |
| `short-whip` | a whip far too short for these frequencies, next to a PC | nearly everything comes back |

The spikes between 17 and 20 MHz in the loop come from the program I had that day, as far as I can tell. With the newer one a resistor reads smooth there. I have not measured the loop again yet.

**The `.s1p` files** open in most antenna and VNA programs.

**The `.json` files** are for the page here. Copy them into `data/pretend-8862/runs/` (or `data/bench/runs/` if you have a Pico), start the program again, and press SHOW next to one under KEPT.
The folder is made the first time you start the program.
