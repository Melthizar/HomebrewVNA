#!/usr/bin/env python3
"""The radio ear: what comes in on the antenna while the Pico's own tone is off.

    python pc/ear.py            tries it on made-up stations

The converter looks some 160,000 times a second at each wire, far too slowly for shortwave: a station on 9.58 MHz shows up folded down, on a place where many others
would show up too. At another pace each lands somewhere else. So it listens at several paces, and a station is only where it fits all of them; the two wires are looked at one after
the other, and that small lateness must fit as well.

Only strong ones: a step of the converter is 0.8 thousandths of a volt, and a station must reach about a tenth of that. It is a warning ear for measuring, and shows what is loud at this
place; it is no receiver.

Code written by Anthropic's Claude Opus.
"""
import numpy as np

import tones

PACES = (100, 107, 113, 127, 131, 149)           # ticks from look to look: no two share a factor, so what falls together at one pace falls apart at the others
VOLTS = 3.3 / 4096                               # one step
LOW, HIGH = 0.3e6, 57e6
NAMES = ((0.53, 1.71, "AM broadcast"), (1.8, 2.0, "160 m hams"), (2.3, 2.5, "shortwave broadcast"), (3.2, 3.4, "shortwave broadcast"), (3.5, 4.0, "80 m hams"), (4.75, 5.1, "shortwave broadcast"),
         (5.8, 6.3, "49 m shortwave broadcast"), (7.0, 7.2, "40 m hams"), (7.2, 7.6, "41 m shortwave broadcast"), (9.2, 10.0, "31 m shortwave broadcast"), (11.5, 12.2, "25 m shortwave broadcast"),
         (13.5, 13.9, "22 m shortwave broadcast"), (14.0, 14.35, "20 m hams"), (15.0, 15.85, "19 m shortwave broadcast"), (17.4, 17.95, "16 m shortwave broadcast"), (21.0, 21.45, "15 m hams"),
         (21.45, 21.85, "13 m shortwave broadcast"), (26.9, 27.45, "CB"), (28.0, 29.7, "10 m hams"), (50, 54, "6 m hams"))


def name(mhz):
    return next((n for lo, hi, n in NAMES if lo <= mhz <= hi), "")


def split(looks):
    """The bare looks -> a row for each of the three pins, in converter steps."""
    return (np.frombuffer(looks, dtype="<u2") & 0xFFF).astype(float).reshape(-1, 3)


def folded(looks, ticks, size=4096):
    """-> (the two wires' spectra, looks a second for one wire, seconds from one wire's look to the other's)."""
    x = split(looks)
    w = np.hanning(len(x))
    y = np.fft.fft((x - x.mean(axis=0)) * w[:, None], size, axis=0) * 2 / w.sum()
    return y[:, 0], y[:, 1], tones.CONVERTER / ticks / 3, ticks / tones.CONVERTER


def strength(heard, f):
    """For each frequency of a row how much is there, at the pace where the least of it is: (steps of the converter across the two wires)."""
    least = None
    for looks, ticks in heard:
        a, b, rate, late = folded(looks, ticks)
        at = f % rate / rate * len(a)
        k = np.floor(at).astype(int) % len(a)
        turn = np.exp(-2j * np.pi * f * late)
        here = np.maximum(np.abs(a[k] - b[k] * turn), np.abs(a[(k + 1) % len(a)] - b[(k + 1) % len(a)] * turn))
        least = here if least is None else np.minimum(least, here)
    return least


def places(hz):
    """Where a station may really be: every pace is a whole number of ticks of one 48 MHz clock, so f, 48 - f and 48 + f look the same at all of them. The likeliest first: one in a
    band where stations are."""
    both = [f for f in (hz, tones.CONVERTER - hz, tones.CONVERTER + hz) if LOW <= f <= HIGH]
    return sorted(both, key=lambda f: (not name(f / 1e6), f))


def stations(heard, most=12):
    """What is loud: ([{"mhz", "or", "steps", "volts", "name", "sure"}], the hiss in steps), the strongest first. heard: [(bare looks, ticks)], the same air at several paces.
    or: the other places it could be."""
    step = tones.CONVERTER / max(PACES) / 3 / 1024 / 2
    f = np.arange(LOW, tones.CONVERTER / 2, step)
    s = strength(heard, f)
    hiss = float(np.median(s))
    found, left = [], s.copy()
    while len(found) < most:
        k = int(np.argmax(left))
        if left[k] < max(5 * hiss, 0.08):
            break
        fine = np.linspace(f[k] - 2 * step, f[k] + 2 * step, 41)
        v = strength(heard, fine)
        hz, size = float(fine[int(np.argmax(v))]), float(v.max())
        found.append((hz, size))
        left[np.abs(f - hz) < 25 * step] = 0                                               # itself and its voice
        for far in (16e6, 32e6, 48e6):                                                     # its shadows a third of the clock to each side, half as strong
            for at in (abs(hz - far), hz + far, tones.CONVERTER - (hz + far)):
                near = np.abs(f - at) < 25 * step
                left[near & (left < 0.7 * size)] = 0
    out = []
    for hz, steps in found:
        first, *others = places(hz)
        shadow = any(big > 6 * steps and sum(min(abs(hz - other) % r, r - abs(hz - other) % r, (hz + other) % r, r - (hz + other) % r) < 500 for r in (tones.CONVERTER / t / 3 for t in PACES)) >= len(PACES) - 2
                     for other, big in found if other != hz)                              # a weak find that falls together with a strong one at nearly every pace
        out.append({"mhz": round(first / 1e6, 4), "or": [round(o / 1e6, 4) for o in others], "steps": round(steps, 2), "volts": round(steps * VOLTS, 5), "name": name(first / 1e6),
                    "sure": not shadow and steps > 8 * hiss and bool(name(first / 1e6))})
    return out, hiss


def disturbance(looks, f, ticks, copy):
    """How much of what is read at one of our tones is not ours: the same sum as reader.number(), made with the tone off, as a share of the copy's size (steps) with the tone on."""
    x = split(looks)
    n = len(x)
    w = np.hanning(n)
    at = (np.arange(n)[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER
    s = 2 * ((x - x.mean(axis=0)) * w[:, None] * np.exp(-2j * np.pi * f * at)).sum(axis=0) / w.sum()
    return float(abs(s[0] - s[1]) / max(copy, 1e-9))


def made_up(sky, ticks, count=1024, rng=None, hiss=0.7):
    """What the three pins would show with stations on the antenna: sky = [(MHz, volts peak across the wires)], half on each wire, one up while the other is down."""
    rng = rng or np.random.default_rng()
    at = (np.arange(count)[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER
    x = np.full((count, 3), 2060.0) + hiss * rng.standard_normal((count, 3))
    for mhz, volts in sky:
        turn = rng.uniform(0, 2 * np.pi)
        talk = 1 + 0.4 * np.sin(2 * np.pi * rng.uniform(200, 900) * at + rng.uniform(0, 6))                # a voice on it
        wave = volts / VOLTS / 2 * talk * np.cos(2 * np.pi * mhz * 1e6 * at + turn)
        x[:, 0] += wave[:, 0]
        x[:, 1] -= wave[:, 1]
    return np.clip(np.round(x), 0, 4095).astype("<u2").tobytes()


def try_out():
    rng = np.random.default_rng(6)
    sky = [(0.89, 0.050), (9.58, 0.012), (27.185, 0.005), (15.77, 0.002)]
    got, hiss = stations([(made_up(sky, t, rng=rng), t) for t in PACES])
    for mhz, volts in sky:
        hit = [s for s in got if abs(s["mhz"] - mhz) < 0.0006]
        assert hit and hit[0]["sure"] and abs(hit[0]["volts"] / volts - 1) < 0.35, (mhz, got)
    wrong = [s for s in got if s["sure"] and all(abs(s["mhz"] - m) > 0.002 for m, _ in sky)]
    assert not wrong, wrong
    assert got[0]["name"] == "AM broadcast"
    quiet, _ = stations([(made_up([], t, rng=rng), t) for t in PACES])
    assert not [s for s in quiet if s["sure"]], quiet
    # what sits right on one of our tones is seen, what sits elsewhere is not
    f, pll, steps, ticks = tones.plan([7.15e6])[0]
    on, off = disturbance(made_up([(f / 1e6, 0.05)], ticks, rng=rng), f, ticks, 1900), disturbance(made_up([(f / 1e6 + 0.02, 0.05)], ticks, rng=rng), f, ticks, 1900)
    assert on > 0.02 and off < 0.003, (on, off)
    print(f"all right: {len(sky)} made-up stations found and named, none made up, silence is silence; a station on our own tone is seen ({100 * on:.0f} % of it)")


if __name__ == "__main__":
    try_out()
