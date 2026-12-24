#!/usr/bin/env python3
"""What hangs on the plug, told from its curve in plain words: an open wire or a ring, how long, a cable on the way, a resistor, a coil, a capacitor, nothing.

    python pc/detective.py                 tries it on made-up things
    python pc/detective.py <kept run>.json  on a kept reading

The lengths are the builders' rules of thumb (468 / MHz feet for a dipole, 234 for a quarter wave, 1005 for a ring): right within some percent for bare wire in the free,
less near walls and for wire with a thick skin. Every line says how sure it is.

Code written by Anthropic's Claude Opus.
"""
import json
import pathlib
import sys

import numpy as np

import sums

SURE, LIKELY, GUESS = "sure", "likely", "a guess"
LETS_GO = 0.15                                   # so far off its neighbours, or off the same tone a moment later, is no hiss: a real capacitor with a wire not quite on jumped 0.17 to 0.5 at 7 of 81 tones


def ways(v, unit):
    """A coil's or a capacitor's size, as it is printed on parts."""
    for step, letter in ((1e-12, "p"), (1e-9, "n"), (1e-6, "\u00b5"), (1e-3, "m"), (1, "")):
        if v < 1000 * step:
            return f"{v / step:.{0 if v / step >= 100 else 1 if v / step >= 10 else 2}f} {letter}{unit}"
    return f"{v:.0f} {unit}"


def resonances(f, z):
    """Where the reactance is nothing: [(MHz, ohms, 'series' or 'parallel')]. Series: low ohms, a dipole in tune. Parallel: high ohms, the wire half a wave too long."""
    out = []
    with np.errstate(all="ignore"):
        b = (1 / z).imag                                                               # near a parallel one the reactance leaps from far up to far down; its other side goes smoothly through nothing
    for i in range(len(f) - 1):
        x0, x1 = z[i].imag, z[i + 1].imag
        if x0 < 0 <= x1 and abs(x1 - x0) < 4 * (abs(z[i]) + abs(z[i + 1])):
            part, how = -x0 / (x1 - x0), "series"
        elif x0 > 0 >= x1 and b[i] < 0 <= b[i + 1]:
            part, how = -b[i] / (b[i + 1] - b[i]), "parallel"
        else:
            continue
        if min(abs(sums.reflection(z[i])), abs(sums.reflection(z[i + 1]))) > 0.965:
            continue                             # all comes back there: which side of nothing it lies on is only noise
        ohm = z[i].real + part * (z[i + 1].real - z[i].real) if how == "series" else 1 / max(((1 / z[i]).real + part * ((1 / z[i + 1]).real - (1 / z[i]).real)), 1e-6)
        out.append((float(f[i] + part * (f[i + 1] - f[i])) / 1e6, float(ohm), how))
    return out


def smooth(s, n=5):
    """Every point the middle of its neighbours: a single wild one goes, an edge stays."""
    if len(s) < 3 * n:
        return s
    side = n // 2
    row = np.concatenate([s[:side][::-1], s, s[-side:][::-1]])
    return np.array([np.median(row[k:k + n].real) + 1j * np.median(row[k:k + n].imag) for k in range(len(s))])


def part(f, s):
    """Is it a single part? -> (kind, size, how much its size drifts over the span) or None. Its size is taken where it is worth trusting: not much more, not much less than 50 ohm."""
    z = np.array([sums.impedance(g) for g in s])
    w = 2 * np.pi * f
    x, r = z.imag, z.real
    if np.median(np.abs(s)) < 0.985 and np.median(np.abs(x) / np.abs(z)) < 0.25 and np.std(np.abs(s)) < 0.06:
        return "resistor", float(np.median(np.abs(z))), float(np.percentile(np.abs(np.abs(z) / np.median(np.abs(z)) - 1), 80))
    heard = (np.abs(x) > 3) & (np.abs(x) < 3000)
    if heard.sum() < 6 or np.median(np.abs(r[heard]) / np.abs(x[heard])) > 0.35:
        return None
    trust = 1 / (np.abs(x[heard]) / 50 + 50 / np.abs(x[heard])) ** 2
    for kind, size in (("coil", x / w), ("capacitor", -1 / (w * np.where(x == 0, 1e-9, x)))):
        v = size[heard]
        if (v > 0).mean() > 0.95:
            middle = float(np.sum(v * trust) / trust.sum())
            drift = float(np.sum(np.abs(v / middle - 1) * trust) / trust.sum())
            if drift < 0.35:
                return kind, middle, drift
    return None


def bare(f, s):
    """How far the reflection has turned on a plug on which nearly everything comes back, as seconds (divided by 50 ohm: farads; and the same for a short with the sign turned round, times
    50: henries). Noise in its size does not touch that. None when it is not like that."""
    size = np.abs(s)
    if np.percentile(size, 15) < 0.88:
        return None
    w = 2 * np.pi * f
    turned = -np.tan(np.clip(np.angle(s), -3.0, 3.0) / 2)
    much = float((w * turned).sum() / (w * w).sum())
    off = np.angle(s * np.exp(2j * np.arctan(w * much)))                            # what is left of the turn when that capacitor is taken away
    return max(much, 0.0) if -0.1e-9 < much and np.median(np.abs(off)) < 0.12 else None


def loop_inches(henry):
    """How long a wire is that lies in one round loop and is that big a coil. The loop's own sum (length L, wire 0.4 mm from middle to skin, metres: 2e-7 x L x (ln(8 L / (2 pi 0.0004)) - 2)),
    turned round by halving. Tried on one real wire: an 18 inch jumper with clips read 481 nH, which gives 17.9."""
    low, high = 0.005, 300.0
    for _ in range(50):
        c = (low + high) / 2
        low, high = (c, high) if 2e-7 * c * (np.log(8 * c / (2 * np.pi * 0.0004)) - 2) < henry else (low, c)
    return low / 0.0254


def long(inches):
    """A length as a person says it."""
    return f"{inches / 12:.1f} feet" if inches >= 36 else f"{inches:.0f} inches"


def of_wire(henry, top):
    """The coil as a plain wire in a loop: (words for the headline, a line, how sure, inches); None in its place where no plain wire can be that. top: the highest tone measured, hertz."""
    inches = loop_inches(henry)
    if inches / 12 > 0.6 * 467 / (top / 1e6):                                       # a plain loop that long comes near its own tuning (half a wave round) inside the span: it would not read as one coil
        return None, "Too much coil for one loop of plain wire that short of its own tuning: a wound coil.", LIKELY, None
    return f"like {long(inches)} of wire in a loop", f"If it is a plain wire in one round loop, it is about {long(inches)} long, clips and all. Squeezed flat or rolled up it reads wrong, and a wound coil has more wire in it.", LIKELY, inches


def ragged(rows):
    """Does the curve jump from tone to tone? Seen on real ones: the worst fifth 0.13 to 0.25 off its neighbours with a bad clip, 0.045 at the most with a sound one. A long cable's curve can
    look so too, which is why loose() wants a second reading."""
    s = np.array([r[1] for r in rows], complex)
    off = np.abs(s - smooth(s))
    return bool(len(s) >= 15 and (np.percentile(off, 80) > 0.09 or (off > LETS_GO).sum() >= 3))


def loose(rows, again):
    """Two readings of the same thing, one after the other: what a loose connection is told as (like told()), or None when they agree. A cable or an antenna reads the same twice, a bad contact does not."""
    second = {r[0]: r[1] for r in again}
    off = np.array([abs(g - second[f]) for f, g in rows if f in second])
    always, at_times = len(off) >= 12 and np.percentile(off, 80) >= 0.09, int((off > LETS_GO).sum())
    if len(off) < 12 or not always and at_times < 3:
        return None
    lines = [("It reads differently from one look to the next, with nothing changed. A clip that hardly touches, a bad crimp between wire and clip, dirt, or somebody moving it." if always else
              f"It lets go for a moment now and then: {at_times} of {len(off)} tones read quite differently the second time. A wire that hardly touches, or somebody moving it; a strong station coming in could do it too.", SURE if always else LIKELY),
             ("Press every clip onto bare metal, let go, and measure again. Still so: try another wire.", SURE)]
    both = [*rows, *again]                                                           # a bad contact adds ohms, it does not touch the coil behind it
    f, x = np.array([r[0] for r in both], float), np.array([sums.impedance(r[1]).imag for r in both])
    coil = x / (2 * np.pi * f)
    a, middle, b = np.percentile(coil, (25, 50, 75))
    facts = {"loose": True}
    if (coil > 0).mean() > 0.9 and b - a < 0.3 * middle:
        wire = of_wire(middle, f.max())
        lines.append((f"Behind it there is a coil of some {ways(middle, 'H')}" + (f", {wire[0]}." if wire[0] else "."), GUESS))
        facts["henry"] = float(middle)
    return {"what": "a loose connection", "lines": lines, "facts": facts}


def told(rows, wanted=None):
    """-> {"what": one line, "lines": [(words, how sure)], "facts": {...}}. rows: (tone, reflection), lowest first; wanted: MHz."""
    f, s = np.array([r[0] for r in rows], float), smooth(np.array([r[1] for r in rows], complex))
    if len(f) < 12 or f[-1] < 2 * f[0]:
        return {"what": "too little to go by", "lines": [("Measure from 1 to 54 MHz: the whole curve tells what it is, a small piece does not.", SURE)], "facts": {}}
    z = np.array([sums.impedance(g) for g in s])
    size, lines, facts = np.abs(s), [], {}
    say = lambda words, sure: lines.append((words, sure))
    if size.max() < 0.12:
        say("Everything that goes in stays in, at every frequency. An antenna never does that: it is a 50 ohm resistor, or a very long cable that swallows it all.", SURE)
        return {"what": "a 50 ohm load", "lines": lines, "facts": {"ohm": float(np.median(z.real))}}
    single = part(f, s)
    if single and single[0] == "resistor":
        say(f"It reads {single[1]:.0f} ohm from end to end of the span: a resistor.", SURE if single[2] < 0.1 else LIKELY)
        return {"what": f"a resistor of about {single[1]:.0f} ohm", "lines": lines, "facts": {"ohm": single[1]}}
    joined = bare(f, -s)
    if joined is not None and joined * 50 < 0.25e-6:
        inches = loop_inches(joined * 50) if joined * 50 > 8e-9 else 0.0             # less than that is no wire worth telling
        say("The plug is shorted" + (f": only {ways(joined * 50, 'H')} of wire lies in the way, about {long(inches)}." if inches else ", right at the plug."), SURE)
        return {"what": f"a short, through about {long(inches)} of wire" if inches >= 3 else "a short", "lines": lines, "facts": {"henry": joined * 50, "inches": inches}}
    little = bare(f, s)
    little = little / 50 if little is not None and little / 50 < 25e-12 else None
    if little is not None:
        if little < 0.7e-12:
            say("Everything comes back at every frequency, and nothing turns it: there is nothing on the plug.", SURE)
            return {"what": "nothing on the plug", "lines": lines, "facts": {"farad": little}}
        part_like = little >= 3e-12                                                  # bare wires moved a little are under that; a real 22 pF capacitor read 24.3
        say(f"Nearly everything comes back, as from a capacitor of {ways(little, 'F')}. " + ("A capacitor that size, or a wire that ends in the air and is far too short for all of 1 to 54 MHz: from here the two look the same." if part_like else
                                                                                               "Nothing is on the plug, or a wire far too short for all of 1 to 54 MHz."), SURE)
        say(("If it is a wire: a whip" if part_like else "A whip") + " like that hears well enough; for sending it needs a coil and something under it (ground, a car, wires).", LIKELY)
        out = np.abs(np.abs(np.array([r[1] for r in rows])) - 1) > 0.15
        if out.sum() > 1:
            say(f"But {out.sum()} places between {f[out].min() / 1e6:.1f} and {f[out].max() / 1e6:.1f} MHz stand out for no reason a short wire can have: noise or a station came in there. Listen with the tone off, or measure again.", LIKELY)
        return {"what": f"a capacitor of {ways(little, 'F')}, or a short wire" if part_like else "nothing, or a very short wire", "lines": lines, "facts": {"farad": little}}
    all_back = np.percentile(size, 10) > 0.93
    tuned = resonances(f, z)
    dips = [t for t in tuned if t[2] == "series" and t[1] < 400]
    peaks = [t for t in tuned if t[2] == "parallel"]
    if single and (all_back or not dips and not peaks):
        kind, much, drift = single
        unit = "H" if kind == "coil" else "F"
        say(f"It behaves like one {kind} of {ways(much, unit)}" + ("" if drift < 0.05 else f", drifting {100 * drift:.0f} % over the span: a real one, with something of the other kind in it") + ".", SURE if drift < 0.1 else LIKELY)
        facts, what = {"henry" if kind == "coil" else "farad": much}, f"a {kind} of {ways(much, unit)}"
        if kind == "coil":
            like, line, sure, inches = of_wire(much, f[-1])
            say(line, sure)
            if like:
                what, facts["inches"] = f"{what}, {like}", inches
        return {"what": what, "lines": lines, "facts": facts}
    # an antenna of some kind, perhaps with a cable before it
    low = np.median(z[:5].imag)
    ring = low > 0
    alike = [b[0] - a[0] for a, b in zip(tuned, tuned[1:])]
    regular = len(tuned) >= 6 and np.std(alike) < 0.35 * np.mean(alike) and (not 0.8 < tuned[0][0] / np.mean(alike) < 1.25 or bool(dips) and dips[0][1] < 12)         # a plain wire is evenly in tune too, but from its first one on
    if regular:
        feet = 0.66 * 299.792 / (4 * np.mean(alike)) / 0.3048
        facts["cable_feet"] = float(feet)
        say(f"It comes into tune again and again, every {np.mean(alike):.1f} MHz. That is not the antenna: it is some {feet:.0f} feet of cable before it. What the antenna itself does can only be seen at its own end of the cable.", LIKELY)
        what = f"some {feet:.0f} feet of cable with something on it that does not fit"
    elif ring:
        facts["ring"] = True
        say("At the low end it is a plain path from the middle to the outside: the wire comes back to where it began. A ring (or a balun or a coil across it).", LIKELY)
        what = "a ring of wire"
        round_ = []
        if peaks:
            round_.append(("half a wave round", peaks[0][0], 0.95 * 492 / peaks[0][0]))
        full = [d for d in dips if not peaks or d[0] > 1.4 * peaks[0][0]]
        if full:
            round_.append(("one whole wave round", full[0][0], 1005 / full[0][0]))
        for how, at, feet in round_:
            say(f"At {at:.1f} MHz it is in tune with {how}: about {feet:.0f} feet of wire.", LIKELY if len(round_) == 2 and abs(round_[0][2] / round_[-1][2] - 1) < 0.25 else GUESS)
        if round_:
            facts["feet"] = float(np.mean([r[2] for r in round_]))
            what = f"a ring of about {facts['feet']:.0f} feet of wire, with its leads"
            if len(round_) == 2 and abs(round_[0][2] / round_[1][2] - 1) < 0.25:
                say("Both ways of reckoning agree, so that length is worth believing within a foot or two.", LIKELY)
    elif dips or peaks:
        say("At the low end nothing gets through from the middle to the outside: the wire ends in the air. A whip, a dipole or a long wire.", LIKELY)
        what = "an open wire"
        if dips:
            at, ohm, _ = dips[0]
            facts |= {"mhz": at, "ohm": ohm, "feet": 468 / at}
            say(f"First in tune at {at:.2f} MHz, with {ohm:.0f} ohm. That is a dipole {468 / at:.1f} feet from tip to tip, or a single wire of {234 / at:.1f} feet against ground.", LIKELY if 15 < ohm < 110 else GUESS)
            what = f"an antenna in tune at {at:.2f} MHz"
            if ohm < 12 and len(peaks) and abs(peaks[0][0] / at - 2) < 0.3:
                say(f"So few ohms, and again and again: this may be no antenna but a cable with an open end, some {0.66 * 299.792 / 4 / at / 0.3048:.0f} feet of the common kind. The CABLE job tells.", GUESS)
            elif ohm < 25:
                say("So few ohms: a wire close to ground, bent back on itself, or shortened with a coil.", GUESS)
            elif 25 <= ohm < 45:
                say("Ohms like that belong to a quarter wave over good ground.", GUESS)
            elif 45 <= ohm < 100:
                say("Ohms like that belong to a dipole, or to a quarter wave over poor ground.", GUESS)
            again = [d for d in dips[1:] if abs(d[0] / at - 3) < 0.45]
            if again:
                say(f"And again at {again[0][0]:.1f}, three times that, as a plain wire must: nothing is hidden in it.", LIKELY)
            elif len(dips) > 1:
                say(f"Also in tune at {', '.join(f'{d[0]:.1f}' for d in dips[1:4])} MHz, not at three times the first: more than one wire, traps, or a cable before it.", GUESS)
        else:
            at = peaks[0][0]
            facts |= {"feet": 468 / at}
            say(f"It never comes to few ohms, only to very many, at {at:.1f} MHz ({peaks[0][1]:.0f} ohm). A wire fed at its end, half a wave ({468 / at:.0f} feet) long there; it wants a 49:1 or 9:1 transformer.", GUESS)
            what = f"a wire fed at its end, some {468 / at:.0f} feet"
    else:
        say("It takes some of the signal nearly everywhere and is in tune nowhere.", LIKELY)
        what = "something that swallows, but fits nowhere"
    # what gets lost on the way
    most = float(np.percentile(size, 92))
    if most < 0.9 and not single:
        db = -10 * np.log10(most)
        facts["loss_db"] = db
        say(f"Even where it fits worst only {100 * most ** 2:.0f} % of the power comes back. Some {db:.1f} dB is lost each way: a long or old cable, a poor contact, water, or a resistor in the antenna. It also makes every SWR look better than it is.", LIKELY)
    if (np.array([r[1] for r in rows]).size and np.median(np.abs(np.array([r[1] for r in rows]) - s)) > 0.03):
        say("The curve is ragged: a station coming in, a loose contact, or somebody moving near it. Measure it again and compare.", LIKELY)
    if wanted:
        g = sums.at(rows, wanted * 1e6)
        if g is not None:
            v, zz = sums.swr(g), sums.impedance(g)
            lost = -10 * np.log10(max(1 - min(abs(g), 0.9999) ** 2, 1e-6))
            say(f"At {wanted:g} MHz: SWR {'over 99' if v > 99 else f'{v:.1f}'}, {min(zz.real, 99999):.0f} ohm and {'a coil' if zz.imag > 0 else 'a capacitor'} of {min(abs(zz.imag), 99999):.0f} beside it. The misfit alone costs {lost:.1f} dB.", SURE)
    return {"what": what, "lines": lines, "facts": facts}


# ---- made-up things to try it on
def wire(f, tuned, r=60.0, ring=False):
    """A wire as a lossy line: open at its end (whip, dipole) or closed (ring)."""
    turn = np.pi / 2 * f / tuned
    a = 0.15 * np.sqrt(f / tuned) * r / 60
    way = a + 1j * turn
    return 420 * np.tanh(way) if ring else 420 / np.tanh(way)


def try_out():
    f = np.linspace(1e6, 54e6, 161)
    rng = np.random.default_rng(4)

    def rows(z):
        z = np.broadcast_to(np.asarray(z, complex), f.shape)
        return list(zip(f, (z - 50) / (z + 50) + 0.003 * (rng.standard_normal(161) + 1j * rng.standard_normal(161))))
    w = 2 * np.pi * f
    for z, want in ((50.0, "50 ohm load"), (100.0, "resistor of about 100"), (330.0, "resistor of about 33"), (10.0, "resistor of about 10"), (1 / (1j * w * 1.4e-12), "very short wire"), (1e7, "nothing on the plug"), (1j * w * 80e-9, "short"), (1e-6, "short"), (0.5 + 1j * w * 2.2e-6, "coil of 2.2"),
                    (0.3 + 1 / (1j * w * 24.4e-12), "capacitor of 24"), (1 / (1j * w * 5.4e-12), "capacitor of 5."), (0.3 + 1 / (1j * w * 60e-12), "capacitor of 6"), (0.3 + 1 / (1j * w * 220e-12), "capacitor of 22"), (wire(f, 7.1e6), "in tune at 7.1"), (wire(f, 27.2e6), "in tune at 27."), (wire(f, 22e6, ring=True), "ring of about 2")):
        got = told(rows(z), 7.1)
        assert want in got["what"], (want, got)
        assert all(isinstance(t, str) and "nan" not in t for t, _ in got["lines"])
    # 60 feet of cable with a dipole for 14 MHz at its end: the cable is seen
    import cable
    end = sums.reflection(wire(f, 14.1e6))
    turn = np.exp(-2 * 0.02 * np.sqrt(f / 1e7) - 4j * np.pi * f * 60 * cable.FOOT / (0.66 * cable.LIGHT))
    got = told(list(zip(f, end * turn)))
    assert "cable" in got["what"] and abs(got["facts"]["cable_feet"] - 60) < 20, got
    assert told(rows(50.0)[:5])["what"] == "too little to go by"
    for s in (np.ones(161), -np.ones(161), np.zeros(161), rng.uniform(-1, 1, 161) + 1j * rng.uniform(-1, 1, 161)):
        told(list(zip(f, s.astype(complex))), 30)
    # a jumper wire: its length; a wound coil has none; a bad clip on it: ohms that jump, another lot at every look
    got = told(rows(0.2 + 1j * w * 481e-9))
    assert "18 inches" in got["what"] and abs(got["facts"]["inches"] - 18) < 1, got
    assert "inches" not in told(rows(0.5 + 1j * w * 4.7e-6))["facts"] and "inches" in told(rows(1j * w * 150e-9))["what"]
    bad = [rows(np.exp(rng.uniform(np.log(25), np.log(400), 161)) + 1j * w * 481e-9) for _ in range(2)]
    got = loose(*bad)
    assert ragged(bad[0]) and got["what"] == "a loose connection" and "inches" in got["lines"][-1][0], got
    lets_go = [[(a, (1 - 2j * np.pi * a * 50 * 2e-12) / (1 + 2j * np.pi * a * 50 * 2e-12) if n in at else g) for n, (a, g) in enumerate(rows(1 / (1j * w * 24.4e-12)))] for at in ((90, 97, 101, 120, 139), (88, 110, 131, 150))]      # a capacitor, and at some tones nothing
    assert ragged(lets_go[0]) and "lets go" in loose(*lets_go)["lines"][0][0]
    for z in (0.2 + 1j * w * 481e-9, 50.0, wire(f, 7.1e6), wire(f, 22e6, ring=True), 1e7, 1 / (1j * w * 24.4e-12)):
        assert not ragged(rows(z)) and loose(rows(z), rows(z)) is None
    far = np.exp(-2 * 0.05 * np.sqrt(f / 1e7) - 4j * np.pi * f * 200 * cable.FOOT / (0.66 * cable.LIGHT))         # 200 feet of cable: it leaps from tone to tone, but the same way twice
    assert ragged(list(zip(f, far))) and loose(list(zip(f, far)), list(zip(f, far))) is None
    print("all right: resistors, coils, capacitors, a whip, dipoles, a ring, a cable, a jumper's length and a loose clip told apart")


if __name__ == "__main__":
    for stream in (sys.stdout,):
        stream.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        run = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
        got = told([(r[0], complex(r[1], r[2])) for r in run["rows"]])
        print(run["name"], "->", got["what"])
        for words, how in got["lines"]:
            print("  -", words, f"[{how}]")
    else:
        try_out()
