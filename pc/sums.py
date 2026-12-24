#!/usr/bin/env python3
"""From the Pico's bare numbers to impedance, SWR and the Smith chart. (reader.py's number: how much of the tone is left across the balun, size and timing.)

    python pc/sums.py            tries the sums on a made-up balun and made-up antennas, whose true values are known

**Setting.** Between the Pico and the antenna's plug lie resistors, wires and the balun, none of them known exactly. Three things that ARE known are put on the
plug: nothing (open), a short, a resistor. For every tone that gives three equations for the three numbers that describe all that lies between; with them any
later reading is turned into what hangs on the plug itself. The known resistor need not be 50 ohm.

Code written by Anthropic's Claude Opus.
"""
import numpy as np

LINE = 50.0                                      # ohm: what an SWR is told against


def reflection(z):
    """What part of a wave comes back from an impedance on a 50 ohm line."""
    return (z - LINE) / (z + LINE)


def setting(m_open, m_short, m_known, known_ohm):
    """The three numbers of one tone, from what open, short and the known resistor read."""
    r = reflection(known_ohm)
    a = np.array([[1, 1, m_open], [1, -1, -m_short], [1, r, r * m_known]], dtype=complex)
    return np.linalg.solve(a, np.array([m_open, m_short, m_known], dtype=complex))


def setting_many(parts):
    """The same from more than three known parts: [(what it reflects, what it read)]. No three numbers fit them all; these miss least, every part's reflection counting alike.
    Measured with resistors of five sizes: five parts nearly halve the error three leave."""
    if len(parts) == 3:
        a = np.array([[1, g, g * m] for g, m in parts], dtype=complex)
        return np.linalg.solve(a, np.array([m for _, m in parts], dtype=complex))
    a, b = np.array([[1, g, g * m] for g, m in parts], dtype=complex), np.array([m for _, m in parts], dtype=complex)
    w = np.ones(len(parts))
    for _ in range(4):
        t = np.linalg.lstsq(a * w[:, None], b * w, rcond=None)[0]
        w = 1 / np.maximum(np.abs(t[1] + b * t[2]), 1e-9)                                # the miss counts as a miss of the reflection, not of the bare number
    return t


def corrected(m, three):
    """What the plug's load reflects, from a reading and the tone's three numbers."""
    return (m - three[0]) / (three[1] + m * three[2])


def swr(gamma):
    size = min(abs(gamma), 0.9999)
    return (1 + size) / (1 - size)


def impedance(gamma):
    return LINE * (1 + gamma) / (1 - gamma) if abs(1 - gamma) > 1e-9 else complex(1e9, 0)


def between(tones_set, table, f):
    """The three numbers for a tone that was not set by itself: from its two neighbours, straight between them. None outside the span."""
    i = int(np.searchsorted(tones_set, f))
    if i < len(tones_set) and tones_set[i] == f:
        return table[i]
    if i == 0 or i == len(tones_set):
        return None
    part = (f - tones_set[i - 1]) / (tones_set[i] - tones_set[i - 1])
    return table[i - 1] * (1 - part) + table[i] * part


def bare(g, three):
    """The other way round: what the Pico reads with a known reflection on the plug."""
    return (three[0] + g * three[1]) / (1 - g * three[2])


def without_wire(gamma, f, henry):
    """The reflection with a bit of wire (a coil of so many henries) in line taken away."""
    return reflection(impedance(gamma) - 2j * np.pi * f * henry) if henry else gamma


def wire_in(rows):
    """How much more wire than at the setting lies in line, in henries, from a reading of a plain resistor; None when that is no resistor. rows: (tone, reflection)."""
    z, w = np.array([impedance(g) for _, g in rows]), 2 * np.pi * np.array([f for f, _ in rows])
    if len(rows) < 10 or np.std(z.real) > 0.15 * np.median(z.real) or not 5 < np.median(z.real) < 500:
        return None
    return float((z.imag * w).sum() / (w * w).sum())                                    # the reactance of a coil grows straight with the tone: the slope through nothing


def swing(gamma, off):
    """The SWR when the reflection is off by so much, to each side: (lowest, highest)."""
    return swr(max(abs(gamma) - off, 0.0)), swr(min(abs(gamma) + off, 0.9999))


def noise(gamma, three, over):
    """How far off the reflection may be by the hiss alone: `over` is how far the tone stood over it, in dB."""
    m = bare(gamma, three)
    return abs((three[1] + three[0] * three[2]) / (three[1] + m * three[2]) ** 2) * np.sqrt(2 + abs(m) ** 2) * 10 ** (-over / 20)


NO_MATCH = 10.0                                  # an SWR no antenna can be called a match with


def no_match(rows):
    """Nothing here fits anywhere: the lowest SWR is high, single wild tones not counted. rows: (tone, reflection, ...)"""
    s = np.array([swr(r[1]) for r in rows])
    if len(s) >= 5:
        s = np.median(np.stack([np.r_[s[1], s[:-1]], s, np.r_[s[1:], s[-2]]]), axis=0)     # each the middle of itself and its neighbours
    return bool(len(s) == 0 or s.min() > NO_MATCH)


def proof_words(v):
    """What the proof read, in words."""
    return "nothing on it" if v > 99 else f"{v:.2f}"


def best(rows):
    """The tone with the lowest SWR, and the span round it where the SWR stays under 2. rows: (tone, reflection), lowest tone first."""
    if not rows:
        return None
    s = [swr(g) for _, g in rows]
    i = int(np.argmin(s))
    low = high = i
    if s[i] < 2:
        while low > 0 and s[low - 1] < 2:
            low -= 1
        while high < len(s) - 1 and s[high + 1] < 2:
            high += 1
    return {"mhz": rows[i][0] / 1e6, "swr": s[i], "from": rows[low][0] / 1e6, "to": rows[high][0] / 1e6, "under2": bool(s[i] < 2), "none": no_match(rows)}


def size_by_legs(o, s, k):
    """Roughly how many ohm the known resistor is, told by the two 1K alone (they and the pins make 2070); nine times that with the balun on. For low tones."""
    y = [(2 / m - 1) / 2070 for m in (o, s, k)]                                  # what lies across the wires; the open one (coil, capacitance) is taken off
    return 1 / (y[2] - y[0]) - 1 / (y[1] - y[0])


RATINGS = ((1.2, 5, "EXCELLENT"), (1.5, 4, "GOOD"), (2.0, 3, "OK"), (3.0, 2, "FAIR"), (5.0, 1, "POOR"))


def rating(s):
    """An SWR as squares of five and a word."""
    return next(((n, word) for top, n, word in RATINGS if s <= top), (0, "NO MATCH"))


def at(rows, f):
    """What comes back at a frequency between two measured tones; just past the last one (1 %) what that one read, for not every tone can be made; None further out."""
    fs = np.array([r[0] for r in rows])
    f = min(max(f, fs[0]), fs[-1]) if len(rows) > 1 and 0.99 * fs[0] <= f <= 1.01 * fs[-1] else f
    found = between(fs, np.array([r[1] for r in rows]), f) if len(rows) > 1 else None
    return None if found is None else complex(found)


def judged(rows, target, edges=None):
    """The answer as an antenna builder wants it: the SWR where one wants to be, the best spot, and which way to cut. rows: (tone, reflection). target in Hz."""
    g = at(rows, target)
    if g is None:
        return None
    s, z, b = swr(g), impedance(g), best(rows)
    squares, word = rating(s)
    said = {"mhz": target / 1e6, "swr": round(s, 3), "squares": squares, "word": word, "r": round(min(z.real, 99999), 1), "x": round(float(np.clip(z.imag, -99999, 99999)), 1),
            "loss_db": round(float(-20 * np.log10(max(abs(g), 1e-4))), 1), "edges": None, "hint": None}
    if edges:
        both = [at(rows, e) for e in edges]
        said["edges"] = [None if e is None else round(swr(e), 2) for e in both]
    dip = b["mhz"] * 1e6
    inside = rows[0][0] < dip < rows[-1][0]                                      # a dip at the very edge is not a dip: it goes on outside
    ends = min(swr(rows[0][1]), swr(rows[-1][1]))                                # a resistor has no dip: the ends must stand well above it
    said["wider"] = not (inside and ends > 1.2 * b["swr"])                         # no dip to be seen in this span
    if b["swr"] < 3 and not b["none"] and not said["wider"] and abs(dip - target) > 0.004 * target:
        said["hint"] = {"do": "SHORTEN" if dip < target else "LENGTHEN", "percent": round(100 * abs(dip / target - 1), 1), "khz": round(abs(dip - target) / 1e3), "side": "below" if dip < target else "above"}
    return said


def touchstone(rows, note):
    """The file every antenna program reads (.s1p)."""
    lines = ["! " + note.replace("\n", " "), "# HZ S RI R 50"]
    return "\n".join(lines + [f"{f:.0f} {g.real:.6f} {g.imag:.6f}" for f, g in rows]) + "\n"


def try_out():
    rng = np.random.default_rng(3)

    def number(f, z):
        """A made-up set-up: 1K in each leg, unequal; the balun with its leak and its coil; pins with 8 pF."""
        w = 2j * np.pi * f
        y = 1 / (w * 290e-6) + w * 30e-12 + (0 if z is None else 1 / (9 * z + w * 0.6e-6 + 13))
        legs = np.array([[1 / 1040 + w * 8e-12 + y, -y], [-y, 1 / 1030 + w * 8e-12 + y]])
        a, b = np.linalg.solve(legs, np.array([1 / 1040, -1 / 1030]))
        return (a - b) * (1 + 40 * w * 8e-12)
    for f in np.array([0.3, 1, 3.6, 7.1, 14.2, 27.2, 50]) * 1e6:
        three = setting(number(f, None), number(f, 1e-9), number(f, 125.0), 125.0)
        for _ in range(50):
            z = complex(rng.uniform(5, 500), rng.uniform(-300, 300))
            back = impedance(corrected(number(f, z), three))
            assert abs(back - z) < 1e-3 * abs(z), (f, z, back)
        assert abs(swr(corrected(number(f, 250.0), three)) - 5.0) < 1e-3
    grid = np.linspace(2e6, 30e6, 141)
    table = np.array([setting(number(f, None), number(f, 1e-9), number(f, 125.0), 125.0) for f in grid])
    worst = max(abs(swr(corrected(number(f, 100.0), between(grid, table, f))) - 2.0) for f in np.linspace(2.05e6, 29.9e6, 77))
    assert worst < 0.01, worst
    assert between(grid, table, 1e6) is None and between(grid, table, 31e6) is None
    # more than three known parts: exact when all are true, and nearer the truth than three when each is a little off
    rng = np.random.default_rng(8)
    known = {None: 1.0, 1e-9: -1.0} | {r: reflection(r) for r in (10.0, 50.0, 100.0, 220.0, 330.0)}
    three_off, more_off = [], []
    for f in np.linspace(3e6, 30e6, 40):
        true = {r: number(f, r) for r in known}
        t = setting_many([(known[r], true[r]) for r in known])
        assert abs(corrected(true[100.0], t) - known[100.0]) < 1e-6 and abs(bare(corrected(true[50.0], t), t) - true[50.0]) < 1e-9
        shaky = {r: m + 0.003 * complex(*rng.standard_normal(2)) for r, m in true.items()}
        for off, some in ((three_off, (None, 1e-9, 330.0)), (more_off, (None, 1e-9, 330.0, 10.0, 220.0, 50.0))):
            off.append(abs(corrected(true[100.0], setting_many([(known[r], shaky[r]) for r in some])) - known[100.0]))
    assert np.median(more_off) < 0.8 * np.median(three_off), (np.median(more_off), np.median(three_off))
    # wire in line: found from a resistor, and taken out of an antenna
    fs = np.linspace(2e6, 50e6, 80)
    longer = [(f, reflection(51 + 2j * np.pi * f * 62e-9)) for f in fs]
    much = wire_in(longer)
    assert abs(much - 62e-9) < 1e-9 and abs(swr(without_wire(longer[-1][1], fs[-1], much)) - 1.02) < 0.01 and wire_in([(f, reflection(20 + 1j * f / 1e5)) for f in fs][:5]) is None
    assert no_match([(f, 0.99 * np.exp(1j * f)) for f in fs]) and no_match([(f, 0.99 if k != 30 else 0.2) for k, f in enumerate(fs)]) and proof_words(19999) == "nothing on it"
    low, high = swing(1 / 3, 0.02)
    assert low < 2 < high and high - low < 0.25 and noise(0.3, three, 40) > 5 * noise(0.3, three, 60) > 0
    ring = [(f, reflection(50 + 1j * 2 * np.pi * 4e-6 * (f - 7.1e6 ** 2 / f))) for f in grid]
    b = best(ring)
    assert abs(b["mhz"] - 7.1) < 0.2 and b["under2"] and b["from"] < b["mhz"] < b["to"]
    j = judged(ring, 7.4e6, (7.0e6, 7.3e6))                                       # the made-up antenna is in tune at 7.1: too long for 7.4
    assert j["hint"]["do"] == "SHORTEN" and abs(j["hint"]["percent"] - 4) < 1.5 and j["hint"]["side"] == "below" and j["edges"][0] < 3
    assert judged(ring, 6.8e6)["hint"]["do"] == "LENGTHEN" and judged(ring, 7.1e6)["squares"] >= 4 and judged(ring, 50e6) is None
    flat = [(f, (100 - 50) / (100 + 50) + 0j) for f in np.linspace(5e6, 9e6, 30)]
    assert judged(flat, 7.1e6)["hint"] is None and judged(flat, 7.1e6)["wider"] and not judged(ring, 7.4e6)["wider"]
    assert rating(1.34) == (4, "GOOD") and rating(9) == (0, "NO MATCH") and judged([(1e6, 0j), (2e6, 0j)], 1.5e6)["loss_db"] == 80
    assert touchstone(ring, "try").splitlines()[1] == "# HZ S RI R 50" and len(touchstone(ring, "try").splitlines()) == 143
    print(f"all right: 350 made-up antennas came back within a thousandth; between two set tones at most {worst:.4f} off at an SWR of 2")


if __name__ == "__main__":
    try_out()
