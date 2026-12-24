#!/usr/bin/env python3
"""Which tones a Pico W can make exactly, and how fast its converter must look so that a tone can be told from its own overtones.

A tone is the chip's clock / a whole number of steps, so it repeats without a wobble; an odd number is one step longer up than down. The clock is
crystal / ref * fb / a / b. The converter is far slower than the tone; what it sees is the
tone folded down (as a wagon wheel in a film turns slowly). The overtones fold too. A pace is good when the tone lands on a place of its own.

**One make for each stretch.** The same tone can be made by 3, 4, 5 or 7 steps of another clock, and reads differently each time, most round 20 MHz (as measured:
OPEN at 17.0 MHz 0.553 by 7 steps, at 16.7 by 3 steps 0.495; why is not known). At one and the same tone the table takes that out; between two of its tones only when all three are
of one make: from 14 to 27 MHz that is 0.015 off instead of 0.059. So every stretch has its own number of steps, always even (up as long as down).

Code written by Anthropic's Claude Opus.
"""
import functools

import numpy as np

CRYSTAL = 12_000_000
CONVERTER = 48_000_000                       # its own clock; one look takes 96 ticks at the least
TOP_CLOCK = 133_000_000                      # what the chip's maker allows
OVERTONES = np.arange(2, 64)                 # the even ones too: the converter's own faults make them
CLEAR = 10                                   # lines of the sum that must lie between the tone and any of them
PACES = np.arange(100, 400)                  # from 100: at 97 it hears 17 to 26 MHz badly and unsteadily, at 100 and up it does not (measured; why is a guess: no time to settle)


def packed(ref, fb, a, b):
    """The clock's four settings in one number, as pico/bench.py takes them."""
    return ref << 16 | fb << 6 | a << 3 | b


def clock(pll):
    """Hertz: crystal / ref * fb / a / b."""
    return CRYSTAL * (pll >> 6 & 1023) / (pll >> 16) / (pll >> 3 & 7) / (pll & 7)


def frequency(pll, steps):
    return clock(pll) / steps


# Where no tone of ours ever stands (MHz), for with an antenna on the plug a tone goes out into the air: the FCC's restricted bands from 1 MHz up, distress and
# radio astronomy among them (47 CFR 15.205, table 1; 15.209 keeps 54 to 72 for television), and the time signals of WWV.
KEPT_OUT = ((2.1735, 2.1905), (4.125, 4.128), (4.17725, 4.17775), (4.20725, 4.20775), (6.215, 6.218), (6.26775, 6.26825), (6.31175, 6.31225), (8.291, 8.294), (8.362, 8.366),
            (8.37625, 8.38675), (8.41425, 8.41475), (12.29, 12.293), (12.51975, 12.52025), (12.57675, 12.57725), (13.36, 13.41), (16.42, 16.423), (16.69475, 16.69525),
            (16.80425, 16.80475), (25.5, 25.67), (37.5, 38.25), (54, 72), (73, 74.6), (74.8, 75.2),
            (2.495, 2.505), (4.995, 5.005), (9.995, 10.005), (14.995, 15.005), (19.995, 20.005), (24.995, 25.005))
BESIDE = 0.001                               # and this much room at each side


def allowed(f):
    return not any((lo - BESIDE) * 1e6 <= f <= (hi + BESIDE) * 1e6 for lo, hi in KEPT_OUT)


@functools.cache
def every_tone(simple=False):
    """All (tone, clock setting, steps), lowest first; of tones that are the same the slowest clock. simple: only what MicroPython's own freq() and even steps
    make, for a Pico 2."""
    hertz, plls = clocks(simple)
    steps = np.array([*range(2, 130, 2), *range(132, 2048, 4), *(() if simple else range(3, 64, 2))])
    f, first = np.unique(np.round(hertz[:, None] / steps, 3).ravel(), return_index=True)      # the first of the same: the slowest clock
    return f, [(plls[k // len(steps)], int(steps[k % len(steps)])) for k in first]


def old_make(f):
    """How many steps a tone of a table from before the makes were kept apart had: the slowest clock's."""
    f_all, how = every_tone()
    k = int(np.abs(f_all - f).argmin())
    return how[k][1] if abs(f_all[k] - f) < 0.01 else make(f)


STRETCHES = ((25e6, 2), (12.5e6, 4), (6.25e6, 8), (3.125e6, 16), (1.5625e6, 32), (0, 64))            # from this tone up: so many steps; the clock is 50 to 100 MHz in all of them


def make(f):
    """How many steps a tone of ours has there."""
    return next(steps for low, steps in STRETCHES if f >= low)


@functools.cache
def clocks(simple=False):
    """All clocks the chip can have, lowest first: (hertz, their settings). Of the ways to one clock the fastest inner one; halving the crystal only where nothing else makes it."""
    plls = {}
    for ref in (1,) if simple else (1, 2):
        for fb in range(-(-750_000_000 * ref // CRYSTAL), 1_600_000_000 * ref // CRYSTAL + 1):
            for a in range(1, 8):
                for b in range(1, a + 1):
                    hertz, vco = CRYSTAL * fb / ref / a / b, CRYSTAL * fb / ref
                    same = round(hertz * 1000)               # two settings may differ in a float's last bit only: one clock
                    if 48e6 <= hertz <= TOP_CLOCK and not (simple and CRYSTAL * fb % (a * b)) and (same not in plls or (ref, -vco) < plls[same][0]):
                        plls[same] = (ref, -vco), packed(ref, fb, a, b), hertz
    lowest_first = [plls[k] for k in sorted(plls)]
    return np.array([c[2] for c in lowest_first]), [c[1] for c in lowest_first]


def folded(f, rate):
    """Where a tone shows up when it is looked at `rate` times a second."""
    return np.abs((f + rate / 2) % rate - rate / 2)


@functools.cache
def pace_for(f, looks, pins):
    """Ticks from one look to the next so that the tone stands alone; None when there is no such pace. `pins`: how many pins take turns.

    A round tone (20.500 MHz) has none: at any pace the looks fall on the same few places of the wave, 32 of them, again and again; what the converter does
    wrong there never averages out, and shows as an overtone right on the tone's place (measured: single looks scattered 10 to 50 times as much)."""
    rate = CONVERTER / PACES / pins
    spot = folded(f, rate)
    away = np.abs(folded(OVERTONES[:, None] * f, rate) - spot).min(axis=0) / (rate / looks)
    good = (spot > rate * 0.06) & (spot < rate * 0.44) & (away >= CLEAR)
    return int(PACES[good.argmax()]) if good.any() else None


@functools.cache
def nearest(wish, steps, looks, pins, simple):
    """The clean, allowed tone of so many steps nearest to a wish: (tone, clock setting, steps, ticks), or None."""
    hertz, plls = clocks(simple)
    at = int(np.searchsorted(hertz, wish * steps))
    near = np.arange(max(0, at - 200), min(len(hertz), at + 200))
    for i in near[np.argsort(np.abs(hertz[near] - wish * steps), kind="stable")]:             # of two as near the lower one, always
        f = frequency(plls[i], steps)
        ticks = pace_for(f, looks, pins) if allowed(f) else None
        if ticks:
            return f, plls[i], steps, ticks
    return None


def plan(wishes, looks=1024, pins=3, simple=False, table=None):
    """For each wished tone the nearest that is allowed, can be made and told apart: a list of (tone, clock setting, steps, ticks), no tone twice, lowest first.

    table: the tones a table was made with, {tone: its steps}, lowest first. Then its own tones are taken wherever one is as near as the wishes lie apart, for there it is true to the full;
    between them a tone of the make whose table tones lie closest round it."""
    wishes = [float(w) for w in wishes]
    got = {}
    if table:
        have, steps_of = np.array(list(table)), np.array(list(table.values()))
        apart = np.median(np.diff(np.unique(wishes))) / 2 if len(set(wishes)) > 1 else 0.5
    for wish in wishes:
        best = None
        if table:
            k = int(np.abs(have - wish).argmin())
            if abs(have[k] - wish) <= apart:
                best = nearest(float(have[k]), int(steps_of[k]), looks, pins, simple)
            else:
                span = None
                for steps in sorted(set(steps_of[np.abs(have - wish) < 3e6].tolist())):
                    own = have[steps_of == steps]
                    i = int(np.searchsorted(own, wish))
                    if 0 < i < len(own) and (span is None or own[i] - own[i - 1] < span) and (one := nearest(wish, steps, looks, pins, simple)):
                        best, span = one, own[i] - own[i - 1]
        best = best or nearest(wish, make(wish), looks, pins, simple) or nearest(wish, 2 * make(wish), looks, pins, simple)
        if best:
            got[best[0]] = best[1:]
    return [(f, *got[f]) for f in sorted(got)]


def table_plan(low, high, spacing, looks=1024, pins=3, simple=False):
    """The tones to make a table with: spacing(tone) apart, and at both ends of every stretch two more of its make, so that between any two tones lie neighbours of one make."""
    got = {}
    for (begin, steps), end in zip(STRETCHES, [np.inf] + [s[0] for s in STRETCHES]):
        a, b = max(begin, low), min(end, high)
        if a >= b:
            continue
        each = spacing(a)
        wishes = np.arange(np.ceil(a / each) * each - (2 * each if a > low else 0), b + (2 * each if b < high else 0) + 1, each)
        for wish in wishes:
            one = nearest(float(wish), steps, looks, pins, simple)
            if one:
                got[one[0]] = one[1:]
    return [(f, *got[f]) for f in sorted(got)]


if __name__ == "__main__":
    import time
    began = time.perf_counter()
    for lo, hi in ((0.5, 2), (2, 30), (26.9, 27.5), (30, 66)):
        wishes = np.linspace(lo * 1e6, hi * 1e6, 101)
        p = plan(wishes)
        off = [abs(min((t[0] for t in p), key=lambda f, w=w: abs(f - w)) - w) for w in wishes]
        print(f"{lo} to {hi} MHz, 101 wished: {len(p)} tones, furthest from a wish {max(off) / 1e3:.1f} kHz")
    print(f"{time.perf_counter() - began:.1f} s")
