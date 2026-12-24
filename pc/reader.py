#!/usr/bin/env python3
"""Gets readings from a Pico that has bench.py on it, and turns the bare looks into one number for each tone.

    python pc/reader.py install       puts the measuring program on the Pico
    python pc/reader.py itself        the proof without any wire: GP26 and GP28 up while GP27 is down; the number must be 2.00, turned by 0

The number is (screw 1 - screw 2) / the copy: how much of the tone is left across the balun, in size and in timing. sums.py makes the SWR of it.

Code written by Anthropic's Claude Opus.
"""
import base64
import functools
import pathlib
import sys
import time

import numpy as np

import tones

HERE = pathlib.Path(__file__).resolve().parent


def number(looks, f, ticks):
    """The three pins' looks (taken in turns) -> (screw 1 - screw 2) / copy, and how far the copy stands over the hiss in dB."""
    x = (np.frombuffer(looks, dtype="<u2") & 0xFFF).astype(float).reshape(-1, 3)
    n = len(x)
    window = np.hanning(n)
    y = (x - x.mean(axis=0)) * window[:, None]
    at = (np.arange(n)[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER          # when each look was taken
    s = (y * np.exp(-2j * np.pi * f * at)).sum(axis=0)
    hiss = np.median(np.abs(np.fft.rfft(y[:, 2]))) + 1e-9
    return (s[0] - s[1]) / s[2], 20 * np.log10(abs(s[2]) / hiss), 2 * np.abs(s) / window.sum()


def wave(looks, f, ticks, bins=60):
    """One wave as the three pins had it, put together from looks at thousands of waves: for each pin `bins` heights, 0 to 1, two waves wide; the copy's rise
    comes first. What the converter smooths away is gone from it too."""
    x = (np.frombuffer(looks, dtype="<u2") & 0xFFF).astype(float).reshape(-1, 3)
    at = (np.arange(len(x))[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER
    turn = np.angle(np.sum((x[:, 2] - x[:, 2].mean()) * np.exp(-2j * np.pi * f * at[:, 2]))) / 2 / np.pi
    place = ((f * at + turn + 0.25) % 1 * bins).astype(int) % bins
    out = []
    for pin in range(3):
        many = np.bincount(place[:, pin], minlength=bins)
        total = np.bincount(place[:, pin], x[:, pin], minlength=bins)
        have = many > 0
        heights = np.interp(np.arange(bins), np.arange(bins)[have], total[have] / many[have], period=bins)
        out.append([round(float(h) / 4095, 3) for h in heights] * 2)
    return out


def ends(looks):
    """What part of the two wires' looks lies at the very top or bottom of the converter: there it can tell nothing any more."""
    x = (np.frombuffer(looks, dtype="<u2") & 0xFFF).reshape(-1, 3)[:, :2]
    return float(((x <= 1) | (x >= 4094)).mean())


def averaged(many, at_the_end=None):
    """(clock setting, steps, ticks, bare looks) as they come in, a tone several times -> (tone, number, dB over the hiss, the three sizes), one a tone. at_the_end: a dict
    that takes each tone's ends()."""
    got = {}
    for pll, steps, ticks, looks in many:
        f = tones.frequency(pll, steps)
        got.setdefault(f, []).append(number(looks, f, ticks))
        if at_the_end is not None:
            at_the_end[f] = max(at_the_end.get(f, 0.0), ends(looks))
    for f in sorted(got):
        said = got[f]
        yield f, np.mean([m[0] for m in said]), np.mean([m[1] for m in said]), np.mean([m[2] for m in said], axis=0)


def turn(f, ticks):
    """How far the folded tone turns from one round of the three pins to the next, as the Pico counts it: a whole turn is 2 ** 32, a number with a sign."""
    n = round((f * 3 * ticks / tones.CONVERTER) % 1 * 2 ** 32) % 2 ** 32
    return n - 2 ** 32 if n >= 2 ** 31 else n


@functools.cache
def quiet_places(f, ticks, count, many=4):
    """Places in the spectrum where neither the tone nor an overtone of it lies: what is found there is hiss."""
    rate = tones.CONVERTER / ticks / 3
    spots = tones.folded(np.arange(1, 64) * f, rate)
    places = np.arange(0.07, 0.43, 0.006) * rate
    away = np.abs(places[:, None] - spots) / (rate / count)                                 # in lines of the spectrum; the strong ones, the tone and its next nine, need the most room
    room = np.minimum(away.min(axis=1), away[:, :10].min(axis=1) / 4)
    best = places[np.argsort(-room, kind="stable")[:many]]
    return [round(float(p / rate) * 2 ** 32) for p in best]


HISS_EVERY = 4                                   # tones: from one to the next the hiss is much the same


def quick(ask, plan, count=1024, times=1, at_the_end=None):
    """The same as averaged(), out of sums the Pico made itself. ask(orders, count, times) -> its lines of numbers, in the order of the orders."""
    order = sorted(plan, key=lambda t: (t[1], t[2]))
    orders = [[*t[1:], turn(t[0], t[3])] + (quiet_places(t[0], t[3], count) if k % HISS_EVERY == 0 else []) for k, t in enumerate(order)]
    lines = [row for at in range(0, len(orders), 12) for row in ask(orders[at:at + 12], count, times)]
    if len(lines) != len(orders) * times or any(len(row) != (15 if len(o) > 4 else 7) for k, o in enumerate(orders) for row in lines[k * times:(k + 1) * times]):
        raise ValueError("the Pico's sums make no sense")
    out, hiss = [], 1.0
    for k, (f, _, _, ticks) in enumerate(order):
        numbers, loud, sizes = [], [], []
        for row in lines[k * times:(k + 1) * times]:
            s = (np.array(row[0:6:2]) - 1j * np.array(row[1:6:2])) * np.exp(-2j * np.pi * f * np.arange(3) * ticks / tones.CONVERTER)          # the pins are looked at one after another
            if len(row) > 7:                     # the middle one of them: one that lies on something else after all does no harm
                hiss = float(np.median(np.hypot(row[7::2], row[8::2]))) + 1.0
            if not s[2]:
                raise ValueError("no copy of the tone in the Pico's sums")
            numbers.append((s[0] - s[1]) / s[2])
            loud.append(20 * np.log10(abs(s[2]) / hiss))
            sizes.append(4 * np.abs(s) * 128 / 32767 / count)
            if at_the_end is not None:
                at_the_end[f] = max(at_the_end.get(f, 0.0), row[6] / 2 / count)
        out.append((f, complex(np.mean(numbers)), float(np.mean(loud)), np.mean(sizes, axis=0)))
    yield from sorted(out, key=lambda r: r[0])


class Quick:
    """Which way a Pico is read: by its own sums, when its program can make them and they were seen to be right, else by its bare looks. For the ways to a real Pico (bench_app.py):
    they have bare(plan, times), sums(orders, count, times) and at_the_end."""
    SUMS = 6                                     # the program that can
    program, fast, never = 0, None, False        # fast: None: not tried yet; never: the Pico stumbled over it, so it is not asked again, also after a new connection

    def rows(self, plan, times):
        """(tone, number, dB over the hiss) for every tone. Looked at several times it is meant to be as true as can be: then always by the bare looks."""
        if self.program < self.SUMS or times > 1 or self.fast is False or self.never:
            yield from self.bare(plan, times)
            return
        if self.fast is None:                    # the first ones both ways
            some, rest = plan[:12], plan[12:]
            slow = list(self.bare(some, 1))
            self.fast = self._right(some, slow)
            print("the Pico's own sums:", "right, used from here on" if self.fast else "not right on this one, its bare looks are used", flush=True)
            yield from slow
            if rest:
                yield from self.rows(rest, times)
            return
        yield from ((f, m, over) for f, m, over, _ in quick(self.sums, plan, at_the_end=self.at_the_end))

    def _right(self, plan, slow):
        try:
            fast = list(quick(self.sums, plan))
        except (ValueError, RuntimeError, KeyError, TypeError) as e:
            print("the Pico's own sums:", str(e).splitlines()[-1][:120] if str(e) else type(e).__name__, flush=True)
            self.never = True
            return False
        off = [abs(a[1] - b[1]) for a, b in zip(slow, fast)]
        return len(fast) == len(slow) and all(a[0] == b[0] for a, b in zip(slow, fast)) and float(np.median(off)) < 0.01 and abs(float(np.median([a[2] - b[2] for a, b in zip(slow, fast)]))) < 8


def over_usb(pico, plan, looks=1024, times=1, without_wires=False, at_the_end=None):
    """Sweeps over the USB cable: yields (tone, number, dB over the hiss, the three sizes) for every tone of the plan."""
    order = sorted(plan, key=lambda t: (t[1], t[2]))

    def many():
        for at in range(0, len(order), 12):
            part = [t[1:] for t in order[at:at + 12]]
            for line in pico.run(f"import bench\nbench.tell({part!r},{looks},{times},{without_wires})", 30).splitlines():
                pll, steps, ticks, data = line.split(" ", 3)
                yield int(pll), int(steps), int(ticks), base64.b64decode(data)
    yield from averaged(many(), at_the_end)


def main():
    from pico_link import Pico
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    with Pico() as pico:
        if what == "install":
            for name in ("adder.py", "bench.py"):
                data = (HERE.parent / "pico" / name).read_bytes()
                print(name, pico.put(name, data), "bytes on the Pico of", len(data))
        elif what == "itself":
            plan = tones.plan(np.concatenate([np.geomspace(0.3e6, 10e6, 10), np.arange(12e6, 58e6, 3e6)]))
            began = time.perf_counter()
            rows = list(over_usb(pico, plan, without_wires=True))
            print(f"{len(rows)} tones in {time.perf_counter() - began:.1f} s\n   MHz      number   turned    over hiss   the three pins")
            for f, m, over, sizes in rows:
                print(f"{f / 1e6:8.3f}   {abs(m):6.3f}  {np.degrees(np.angle(m)):6.1f} deg   {over:4.0f} dB   " + " ".join(f"{s:5.0f}" for s in sizes))
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
