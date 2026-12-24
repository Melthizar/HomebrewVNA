#!/usr/bin/env python3
"""A cable from one sweep: how long, whether its far end is open or shorted, how many ohms it is, what it loses, and where something is wrong in it.

    python pc/cable.py            tries it on made-up cables, whole, cut, squashed and wet

A wave runs down the cable, comes back from its end and is late by twice the cable's length. Over a whole sweep that lateness turns the reflection round and round;
so all the readings together give the length far finer than one could see it. A made-up cable (ohms, lateness, loss, an open or a shorted end) is moved until it reads
like the real one; what is left over tells how much the cable is not like that.

To 54 MHz two places closer than about 6 feet run together, and a weak spot shows only when it sends back more than about a twentieth.

Code written by Anthropic's Claude Opus.
"""
import numpy as np

import sums

LIGHT = 299792458.0                              # metres a second
FOOT = 0.3048

# name: how fast the wave runs (part of light), loss in dB for 100 feet = first x root(MHz) + second x MHz, and where the numbers are from. From the makers' data sheets.
TYPES = {
    "RG-58": (0.66, 0.444, 0.0096, "Belden 8259"), "RG-8X": (0.82, 0.273, 0.0037, "Belden 9258"), "RG-174": (0.66, 1.04, 0.0, "Belden 8216"), "RG-213": (0.66, 0.161, 0.0093, "a table, not its maker's"),
    "LMR-100": (0.66, 0.709, 0.00174, "Times Microwave"), "LMR-195": (0.80, 0.357, 0.00047, "Times Microwave"), "LMR-240": (0.83, 0.242, 0.00033, "Times Microwave"), "LMR-400": (0.84, 0.122, 0.00026, "Times Microwave"),
    "RG-6, TV": (0.82, 0.20, 0.0, "Belden 1694A"), "not known": (0.66, 0.444, 0.0096, "taken as RG-58"),
}


def loss(kind, mhz, feet):
    """What that much new cable of a kind loses one way, in dB."""
    _, a, b, _ = TYPES[kind]
    return (a * np.sqrt(mhz) + b * mhz) * feet / 100


def reads(f, ohm, late, thin, end):
    """The reflection of a cable: its ohms, one way's lateness in s, its loss one way at 10 MHz in nepers, its end (1 open, -1 shorted)."""
    g = end * np.exp(-2 * thin * np.sqrt(f / 1e7) - 4j * np.pi * f * late)
    return sums.reflection(ohm * (1 + g) / (1 - g))


def echoes(f, s, most=None, beta=6.0, points=1200):
    """How much comes back from how far: (one way's lateness, share of the wave), by an inverse Fourier sum over the tones there are, evenly spaced or not."""
    f, s = np.asarray(f, float), np.asarray(s, complex)
    span = f[-1] - f[0]
    most = most or 0.45 / np.median(np.diff(f)) / 2
    late = np.linspace(0, most, points)
    place = (f - f[0]) / span * 2 - 1
    w = np.i0(beta * np.sqrt(np.clip(1 - place ** 2, 0, 1))) * np.gradient(f)            # thin places of the tones count as much as thick ones
    return late, np.abs(np.exp(4j * np.pi * late[:, None] * f) @ (s * w)) / w.sum()


def fit(f, s):
    """The made-up cable that reads most like this one -> a dict; `off` is how far it stays from it, 0 the same."""
    f, s = np.asarray(f, float), np.asarray(s, complex)
    late, share = echoes(f, s, points=2400)
    peak = late[int(np.argmax(share * (late > 0)))]
    each = 1 / (4 * (f[-1] - f[0]))
    best = None
    for end in (1, -1):
        for start in {round(x, 13) for x in (peak + k * each for k in range(-3, 4)) if x > 0} | {1e-9, 3e-9, 6e-9, 1e-8, 1.6e-8}:
            for ohm in (50.0, 75.0):
                p = np.array([np.log(ohm), start * 1e9, np.log(0.02)])
                off = None
                for _ in range(25):              # nearer and nearer, as long as it helps
                    now = reads(f, np.exp(p[0]), p[1] * 1e-9, np.exp(p[2]), end)
                    miss = np.concatenate([(s - now).real, (s - now).imag])
                    if off is not None and abs(off - miss @ miss) < 1e-9 * off:
                        break
                    off = miss @ miss
                    slope = []
                    for k, h in enumerate((1e-4, 1e-4 * max(p[1], 1), 1e-3)):
                        q = p.copy()
                        q[k] += h
                        d = (reads(f, np.exp(q[0]), q[1] * 1e-9, np.exp(q[2]), end) - now) / h
                        slope.append(np.concatenate([d.real, d.imag]))
                    a = np.array(slope).T
                    step = np.linalg.lstsq(a.T @ a + 1e-6 * np.diag((a * a).sum(axis=0) + 1e-12), a.T @ miss, rcond=None)[0]
                    p = p + np.clip(step, (-0.4, -max(3, p[1] * 0.1), -1.0), (0.4, max(3, p[1] * 0.1), 1.0))
                    p[0], p[1], p[2] = np.clip(p[0], np.log(15), np.log(700)), np.clip(p[1], 0.05, 1e5), np.clip(p[2], np.log(1e-5), np.log(5))
                off = float(np.sqrt(np.mean(np.abs(s - reads(f, np.exp(p[0]), p[1] * 1e-9, np.exp(p[2]), end)) ** 2)))
                if best is None or off < best["off"]:
                    best = {"ohm": float(np.exp(p[0])), "late": float(p[1] * 1e-9), "thin": float(np.exp(p[2])), "end": end, "off": off}
        if best["off"] < 0.01:
            break
    return best


LEAD = 350.0                                     # two clip leads side by side are a thin cable of their own, of some 350 ohms (276 x log10(2 x apart / thick): 330 to 470 for wires half an inch to an inch apart)


def behind(z, f, henry):
    """What stands at the near end of two leads with that much coil in them when z hangs at the far one: beside the coil there is their capacitance, coil / LEAD squared. Without it a real
    3 feet 7 inches of TV cable on two 8 inch leads read as 3 feet 11."""
    w = 2j * np.pi * f
    return 1 / (1 / z + w * henry / LEAD ** 2) + w * henry


def with_leads(f, s, ohm):
    """The same with clip leads or other plain wire before the cable: the leads, then a cable of known ohms -> a dict like fit()'s with `henry`. With the ohms free as well, a longer
    cable and less lead would read much the same."""
    f, s = np.asarray(f, float), np.asarray(s, complex)
    w = 2j * np.pi * f

    def read(p, end):
        g = end * np.exp(-2 * np.exp(p[2]) * np.sqrt(f / 1e7) - 2 * w * np.exp(p[0]) * 1e-9)
        return sums.reflection(behind(ohm * (1 + g) / (1 - g), f, np.exp(p[1]) * 1e-9))
    low, high = np.log([0.3, 20, 1e-4]), np.log([600, 4000, 2])                          # ns one way, nH, nepers: 3 inches to 480 feet, an inch or two to 10 feet of wire

    def nearer(p, end, count):
        """Nearer and nearer to the reading; a step that makes it worse is not taken, and the next one is shorter. count: how much each tone counts."""
        now, hold = read(p, end), 1e-3
        off = float(np.sum(count * np.abs(s - now) ** 2))
        root = np.sqrt(np.concatenate([count, count]))
        for _ in range(30):
            slope = np.array([(read(p + 1e-4 * np.eye(3)[k], end) - now) / 1e-4 for k in range(3)])
            a, miss = np.concatenate([slope.real, slope.imag], axis=1).T * root[:, None], np.concatenate([(s - now).real, (s - now).imag]) * root
            q = np.clip(p + np.clip(np.linalg.solve(a.T @ a + hold * np.diag((a * a).sum(axis=0) + 1e-9), a.T @ miss), -0.5, 0.5), low, high)
            then = read(q, end)
            new = float(np.sum(count * np.abs(s - then) ** 2))
            if new < off:
                done = off - new < 1e-7 * off
                p, now, off, hold = q, then, new, hold / 3
                if done:
                    break
            else:
                hold *= 8
                if hold > 1e6:
                    break
        return off, p
    all_ = np.ones(len(f))
    off, p, end = min(((*nearer(np.log([start, lead, 0.02]), end, all_), end) for end in (1, -1) for start in (1.5, 3, 5, 8, 13, 20, 32, 50, 80, 130, 200) for lead in (100, 300, 800, 1800)), key=lambda x: x[0])
    # Then once more, with every tone counting the less the further it stays off: on a real cable the braid's outside is an antenna too, and round one tone more came back than went out
    # (a real one: 1.12 at 19 MHz). `off` is told of the better four fifths of the tones.
    for _ in range(12):
        p = nearer(p, end, 1 / (1 + (np.abs(s - read(p, end)) / 0.03) ** 2))[1]
    left = np.sort(np.abs(s - read(p, end)))[:int(0.8 * len(f))]
    # What the braid's outside does begins near the first tone it is all in tune at. Below that the reading is clean, and both lengths come out nearer the truth: two real 8 inch leads as 28
    # inches by all tones, 23 by the low ones (clips and all). A long cable has too few tones there, and keeps the first answer.
    x = np.array([sums.impedance(g).imag for g in read(p, end)])
    turns = np.flatnonzero(np.sign(x[1:]) != np.sign(x[:-1]))
    if len(turns) and (low_ones := f < 0.75 * f[turns[0]]).sum() >= 15:
        q = nearer(p, end, low_ones.astype(float))[1]
        if np.sqrt(np.mean(np.abs(s - read(q, end))[low_ones] ** 2)) < 0.02:
            p = q
    return {"ohm": float(ohm), "late": float(np.exp(p[0]) * 1e-9), "thin": float(np.exp(p[2])), "end": end, "off": float(np.sqrt(np.mean(left ** 2))), "henry": float(np.exp(p[1]) * 1e-9)}


def look(rows, speed, real_feet=None, ohm=50.0):
    """Everything a sweep tells of a cable. rows: (tone, reflection). speed: how fast the wave runs in it, part of light. real_feet: how long it is, when somebody knows. ohm: what its kind has,
    needed only to tell clip leads before it from the cable itself."""
    f = np.array([r[0] for r in rows])
    s = np.array([r[1] for r in rows])
    if len(f) < 20 or f[-1] < 4 * f[0]:
        return {"kind": "short sweep"}
    feet = lambda late: late * speed * LIGHT / FOOT
    if np.abs(s).max() < 0.12:
        return {"kind": "ended", "most": float(np.abs(s).max())}                         # next to nothing comes back: a 50 ohm part, or a very long cable
    m, leads = fit(f, s), None
    if m["off"] > 0.03:                                                                # not a cable alone: is it one with plain wire before it?
        w = with_leads(f, s, ohm)
        if w["off"] < 0.1 and w["off"] < 0.5 * m["off"] and w["henry"] > 60e-9:          # a real TV cable on two 8 inch clip leads: 0.28 as a cable alone, 0.04 with leads
            m, leads = w, w["henry"]
            s = np.array([sums.without_wire(g, a, leads) for a, g in zip(f, s)])            # from here on as if it had none
    late, share = echoes(f, s, most=max(3 * m["late"], 60e-9))
    out = {"kind": "cable", "off": m["off"], "ohm": m["ohm"], "end": "open" if m["end"] > 0 else "shorted", "feet": feet(m["late"]), "late_ns": m["late"] * 1e9, "loss_10": 8.686 * m["thin"],
           "echo": [[round(float(feet(a)), 2), round(float(b), 4)] for a, b in zip(late[::4], share[::4])]}
    top = share.max()
    inner = (share[1:-1] >= share[:-2]) & (share[1:-1] > share[2:])
    apart = 2.0 / (2 * (f[-1] - f[0]))                                                  # closer than this two places run together
    spots = []
    for k in sorted(np.flatnonzero(inner) + 1, key=lambda k: -share[k]):
        if share[k] < max(0.05, 0.06 * top):
            break
        if late[k] > 0.3 * apart and all(abs(late[k] - late[q]) > apart for q in spots):
            spots.append(int(k))
    out["spots"] = sorted([round(float(feet(late[k])), 1), round(float(share[k]), 3)] for k in spots)
    if leads:
        return out | {"leads": leads} | ({"speed": real_feet * FOOT / LIGHT / m["late"]} if real_feet else {})
    if not 22 < m["ohm"] < 360 or m["thin"] / max(m["late"], 1e-9) > 4e6:             # no cable is made with such ohms or such loss: an antenna, or parts
        return out | {"kind": "odd"}
    if m["off"] > 0.16:                                                                # not one cable with an open or a shorted end
        strongest = max(out["spots"], key=lambda x: x[1], default=None)
        out |= {"kind": "mixed", "feet": strongest[0] if strongest else None}
        return out
    if m["off"] > 0.03:                                                                # mostly: what is left over may be a weak spot on the way
        left_late, left = echoes(f, s - reads(f, m["ohm"], m["late"], m["thin"], m["end"]), most=m["late"] * 0.97)
        k = int(np.argmax(left))
        if left[k] > 0.04 and left_late[k] > 0.3 * apart:
            out["weak"] = [round(float(feet(left_late[k])), 1), round(float(left[k]), 3)]
    if real_feet:
        out["speed"] = real_feet * FOOT / LIGHT / m["late"]
    return out


def ohms(open_rows, short_rows):
    """A cable's ohms with its far end open and then shorted: the root of both readings multiplied, no length needed. -> (ohms, how much it wanders)"""
    fs = np.array([r[0] for r in open_rows])
    a, b = np.array([sums.impedance(r[1]) for r in open_rows]), np.array([sums.impedance(g) if (g := sums.at(short_rows, r[0])) is not None else np.nan for r in open_rows])
    with np.errstate(all="ignore"):
        z = np.sqrt(a * b)
        alike = np.abs(np.log(np.abs(a) / np.abs(b)))                                  # best where both are of a size: an eighth of a wave long
    good = np.isfinite(z) & (alike < 2.0) & (np.abs(z) > 5) & (np.abs(z) < 1000)
    if good.sum() < 3:
        return None
    v = np.abs(z[good])
    return float(np.median(v)), float(np.percentile(np.abs(v / np.median(v) - 1), 75)), int(good.sum()), float(fs[good].min()), float(fs[good].max())


def nearest_type(speed, ohm):
    """Which kinds run that fast: a hint, no proof."""
    near = [k for k, v in TYPES.items() if k != "not known" and abs(v[0] - speed) < 0.025 and (ohm is None or (ohm > 65) == (k == "RG-6, TV"))]
    return near


# ---- made-up cables, to try all that
def made_up(f, pieces, load=np.inf):
    """The reflection of cables one after another: [(ohms, feet, speed, loss factor)], seen from the first; then a load in ohms."""
    z = np.full(len(f), 1e9 if np.isinf(load) else complex(load), complex)
    for ohm, feet, speed, worse in reversed(pieces):
        if ohm == "across":                       # a part from the middle to the braid at that place: water, a squashed spot
            z = 1 / (1 / z + 1 / feet)
            continue
        g = (z - ohm) / (z + ohm)
        way = 0.444 * worse * np.sqrt(f / 1e6) * feet / 100 / 8.686
        g = g * np.exp(-2 * way - 4j * np.pi * f * feet * FOOT / (speed * LIGHT))
        z = ohm * (1 + g) / (1 - g)
    return sums.reflection(z)


def try_out():
    import tones
    rng = np.random.default_rng(5)
    f = np.array([t[0] for t in tones.plan(np.linspace(1e6, 54e6, 161))])
    noisy = lambda s: list(zip(f, s + 0.004 * (rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f)))))
    said = []
    for ohm, feet, speed, load, end in ((50, 25, 0.66, np.inf, "open"), (50, 50, 0.66, 0.001, "shorted"), (75, 12, 0.82, np.inf, "open"), (50, 3, 0.66, np.inf, "open"), (50, 100, 0.84, 0.001, "shorted"), (50, 200, 0.66, np.inf, "open"),
                                        (93, 33, 0.8, 0.001, "shorted"), (50, 6, 0.66, 0.001, "shorted"), (300, 20, 0.9, np.inf, "open"), (50, 1.5, 0.66, np.inf, "open")):
        got = look(noisy(made_up(f, [(ohm, feet, speed, 1)], load)), speed)
        assert got["kind"] == "cable" and got["end"] == end and abs(got["feet"] / feet - 1) < 0.015 + 0.05 / feet and abs(got["ohm"] / ohm - 1) < 0.05, (ohm, feet, end, got | {"echo": 0})
        want = 0.444 * np.sqrt(10) * feet / 100
        assert abs(got["loss_10"] - want) < 0.05 + 0.15 * want, (feet, got["loss_10"], want)
        said.append(abs(got["feet"] / feet - 1))
    # cut at 14 of 50 feet: open there
    got = look(noisy(made_up(f, [(50, 14, 0.66, 1)])), 0.66)
    assert got["end"] == "open" and abs(got["feet"] - 14) < 0.3
    # squashed at 14 of 50 feet: a short there, whatever comes behind
    got = look(noisy(made_up(f, [(50, 14, 0.66, 1), ("across", 0.5, 0, 0), (50, 36, 0.66, 1)])), 0.66)
    assert got["end"] == "shorted" and abs(got["feet"] - 14) < 0.5, got | {"echo": 0}
    # a weak spot at 20 of 50 feet: the end is found, and the spot
    got = look(noisy(made_up(f, [(50, 20, 0.66, 1), ("across", 120, 0, 0), (50, 30, 0.66, 1)])), 0.66)
    assert got["kind"] in ("cable", "mixed") and any(abs(x[0] - 20) < 3 for x in got["spots"] + [got.get("weak", [0, 0])]), got | {"echo": 0}
    # an antenna or a 50 ohm part at the end is not called a cable's open end
    assert look(noisy(made_up(f, [(50, 30, 0.66, 1)], 50)), 0.66)["kind"] == "ended"
    got = look(noisy(made_up(f, [(50, 30, 0.66, 1)], 150)), 0.66)
    assert got["kind"] == "mixed" or got["loss_10"] > 1.5, got | {"echo": 0}
    # its ohms from open and shorted, its speed from its real length
    a, b = noisy(made_up(f, [(75, 40, 0.82, 1)])), noisy(made_up(f, [(75, 40, 0.82, 1)], 0.001))
    ohm, wander, many, low, high = ohms(a, b)
    assert abs(ohm - 75) < 1.5 and many > 20, (ohm, wander, many)
    assert abs(look(a, 0.66, 40)["speed"] - 0.82) < 0.01 and nearest_type(0.82, 75) == ["RG-6, TV"]
    assert look(noisy(np.zeros(len(f)))[:5], 0.66)["kind"] == "short sweep"
    import detective
    for tuned in (7.1e6, 14e6, 27e6):             # a dipole is not a cable
        got = look(noisy(np.array([sums.reflection(z) for z in detective.wire(f, tuned)])), 0.66)
        assert got["kind"] in ("odd", "mixed"), (tuned, got | {"echo": 0})
        assert "leads" not in got, (tuned, got | {"echo": 0})
    # clip leads before it: told, and not counted
    before = lambda s, henry: np.array([sums.reflection(behind(sums.impedance(g), a, henry)) for a, g in zip(f, s)])
    led = []
    for ohm, feet, speed, load, end, henry in ((75, 3.5, 0.82, np.inf, "open", 800e-9), (50, 25, 0.66, np.inf, "open", 480e-9), (50, 6, 0.66, 0.001, "shorted", 300e-9), (75, 50, 0.82, np.inf, "open", 900e-9), (50, 12, 0.66, 0.001, "shorted", 150e-9),
                                               (50, 100, 0.66, np.inf, "open", 480e-9)):
        got = look(noisy(before(made_up(f, [(ohm, feet, speed, 1)], load), henry)), speed, ohm=ohm)
        assert got["kind"] == "cable" and got["end"] == end and abs(got["leads"] / henry - 1) < 0.1, (ohm, feet, end, got | {"echo": 0})
        led.append(abs(got["feet"] / feet - 1))
    assert max(led) < 0.04, led
    for pieces, load in (([(50, 20, 0.66, 1), ("across", 120, 0, 0), (50, 30, 0.66, 1)], np.inf), ([(50, 30, 0.66, 1)], 150), ([(50, 30, 0.66, 1)], 20), ([(50, 14, 0.66, 1), (75, 20, 0.82, 1)], np.inf), ([(50, 8, 0.66, 1)], 300)):
        got = look(noisy(made_up(f, pieces, load)), 0.66)
        assert "leads" not in got, (pieces, load, got | {"echo": 0})                       # a weak spot, a part at the end, two kinds joined: none of these is a clip lead
    print(f"all right: ten cables of 1.5 to 200 feet, their length at most {100 * max(said):.1f} % off, six behind clip leads at most {100 * max(led):.1f} %; cut, squashed and weak ones told apart")


if __name__ == "__main__":
    try_out()
