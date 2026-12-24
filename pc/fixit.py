#!/usr/bin/env python3
"""The fix-it helper: an antenna that does not fit at a wished frequency, and what to do about it with the parts at hand.

    python pc/fixit.py            tries it on made-up antennas

At hand: wire (every coil is wound), 22 pF capacitors, a 9:1 balun. First cutting or lengthening, when its own best spot is near; then up to two parts between antenna and
cable. Every way is worked out with real parts (22 pF in rows and side by side, coils of whole turns, their losses), and told with the SWR it should give: a sum, to be
proved by measuring again. For listening and for a few watts: small clay capacitors do not stand a transmitter.

Code written by Anthropic's Claude Opus.
"""
import numpy as np

import sums

PIECE = 22e-12                                   # one capacitor
ROWS = {f"{n} of the 22 pF side by side" if n > 1 else "one 22 pF": n * PIECE for n in range(1, 6)} | {"two of the 22 pF one after the other": PIECE / 2, "three of the 22 pF one after the other": PIECE / 3}
FORMS = (("a pencil", 0.28), ("an AA battery", 0.57), ("a C battery", 1.03), ("a pill bottle, 1.6 inches thick", 1.6))
THICK = 0.055                                    # inches: a turn of common hook-up wire with its skin
COIL_Q = 120.0                                   # how good a hand-wound coil is, about


def turns(henry):
    """-> (form, whole turns, inches long, the coil it really makes). Wheeler's rule: r x r x n x n / (9 r + 10 l), inches and microhenries, within a few percent when not very short."""
    best = None
    for name, d in FORMS:
        r = d / 2 + THICK / 2
        for n in range(2, 41):
            long = n * THICK
            made = r * r * n * n / (9 * r + 10 * long) * 1e-6
            off = abs(made / henry - 1) + (0.03 if n < 4 else 0) + (0.05 if long < 0.4 * d else 0) + 0.002 * n
            if best is None or off < best[0]:
                best = (off, name, n, long, made)
    return best[1:]


def real(x, w):
    """A wished reactance as a part one can have: (its impedance, words) or None."""
    if x > 0:
        henry = x / w
        if not 0.04e-6 < henry < 30e-6:
            return None
        form, n, long, made = turns(henry)
        if abs(made / henry - 1) > 0.25:
            return None
        return w * made * (1 / COIL_Q + 1j), f"a coil of {made * 1e6:.2f} \u00b5H: {n} turns side by side round {form}, {long:.1f} inch long"
    farad = -1 / (w * x)
    words, have = min(ROWS.items(), key=lambda p: abs(np.log(p[1] / farad)))
    if abs(np.log(have / farad)) > 0.45:
        return None
    return 1 / (1j * w * have), words


def listed(names):
    """a, b and c, beginning with a capital."""
    words = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return words[0].upper() + words[1:]


def ways(r, x, z0=50.0):
    """Reactances that make r + jx into z0: [(across at the antenna, in line, across at the cable)], 0 for none."""
    def roots(a, b, c):
        inside = b * b - 4 * a * c
        return () if inside < 0 or abs(a) < 1e-9 else ((-b + np.sqrt(inside)) / 2 / a, (-b - np.sqrt(inside)) / 2 / a)
    out = [(0.0, -x, 0.0)]                       # one part in line: takes the reactance away and leaves the ohms as they are
    z = complex(r, x)
    b = (1 / z).imag
    if b:
        out.append((1 / b, 0.0, 0.0))            # one part across
    for p in roots(z0 - r, 2 * x * z0, z0 * abs(z) ** 2):
        both = 1j * p * z / (1j * p + z)
        out.append((p, -both.imag, 0.0))
    for q in roots(1.0, 2 * x, r * r + x * x - z0 * r):
        g = 1 / complex(r, x + q)
        if g.imag:
            out.append((0.0, q, 1 / g.imag))
    return out


def through(z, f, near, line, far, nine):
    """The antenna's impedance after the parts, at a frequency; parts are functions of it."""
    w = 2 * np.pi * f
    if nine:
        z = z / 9
    if near:
        z = 1 / (1 / z + 1 / near(w))
    if line:
        z = z + line(w)
    if far:
        z = 1 / (1 / z + 1 / far(w))
    return z


def as_function(x, w0, have):
    """A real part at any frequency."""
    if have is None:
        return None
    z = have[0]
    if z.imag > 0:
        henry = z.imag / w0
        return lambda w: w * henry * (1 / COIL_Q + 1j)
    farad = -1 / (w0 * z.imag)
    return lambda w: 1 / (1j * w * farad)


def recipes(rows, mhz, most=4):
    """-> (how it stands, [recipes, the best first]). rows: (tone, reflection); mhz: where it should fit."""
    f0 = mhz * 1e6
    g = sums.at(rows, f0)
    if g is None:
        return None, []
    z0, w0 = sums.impedance(g), 2 * np.pi * f0
    now = sums.swr(g)
    stand = {"mhz": mhz, "swr": now, "r": z0.real, "x": z0.imag, "lost_db": float(-10 * np.log10(max(1 - min(abs(g), 0.9999) ** 2, 1e-6)))}
    out = []
    if now < 1.5:
        return stand, out
    b = sums.best(rows)
    inside = rows[0][0] < b["mhz"] * 1e6 < rows[-1][0]
    if inside and b["swr"] < min(2.5, 0.8 * now) and 0.77 < b["mhz"] / mhz < 1.3:
        off = b["mhz"] / mhz - 1
        way = "Shorten" if off < 0 else "Lengthen"
        out.append({"kind": "cut", "swr": b["swr"], "parts": 0, "title": f"{way} it by {abs(100 * off):.1f} %", "how": [f"Its own best spot is {b['mhz']:.2f} MHz, SWR {b['swr']:.2f}. {way} every arm alike, half of that first, then measure again.",
                                                                                                                           f"That is {abs(12 * off * 468 / mhz):.1f} inches in all for a dipole, {abs(12 * off * 234 / mhz):.1f} for a single wire."]})
    many = np.linspace(f0 * 0.9, f0 * 1.1, 81)
    known = [(f, sums.at(rows, f)) for f in many]
    for nine in (False, True):
        z = z0 / 9 if nine else z0
        if z.real < 0.5:
            continue
        for k, xs in enumerate([(0.0, 0.0, 0.0)] + ways(z.real, z.imag) if nine else ways(z.real, z.imag)):
            have = [real(x, w0) if x else None for x in xs]
            if any(x and h is None for x, h in zip(xs, have)):
                continue
            near, line, far = (as_function(x, w0, h) for x, h in zip(xs, have))
            v = lambda f, gg: sums.swr(sums.reflection(through(sums.impedance(gg), f, near, line, far, nine)))
            then = v(f0, g)
            if then > 0.7 * now or then > 4:
                continue
            good = [f for f, gg in known if gg is not None and v(f, gg) < 2]
            how = []
            if nine:
                how.append("The 9:1 balun at the antenna: the antenna on its wire side, the cable on its plug.")
            where = ("across the antenna's two ends, right at the antenna", "in line with the middle wire", "from the middle wire to the outside, on the cable's side")
            how += [f"{h[1][0].upper()}{h[1][1:]}, {place}." for h, place in zip(have, where) if h]
            many_parts = sum(1 for h in have if h) + nine
            out.append({"kind": "parts", "swr": then, "parts": many_parts, "title": listed((["the 9:1 balun"] if nine else []) + ["a coil" if h[0].imag > 0 else "22 pF capacitors" if "of the" in h[1] else "one 22 pF capacitor" for h in have if h]), "how": how,
                        "wide": [min(good) / 1e6, max(good) / 1e6] if good else None})
    out.sort(key=lambda r: (r["swr"] + 0.25 * r["parts"]))
    seen, short = set(), []
    for r in out:
        if (r["title"], round(r["swr"], 1)) not in seen:
            seen.add((r["title"], round(r["swr"], 1)))
            short.append(r)
    return stand, short[:most]


def try_out():
    f = np.linspace(1e6, 54e6, 401)

    def rows(z):
        return [(a, sums.reflection(b)) for a, b in zip(f, np.broadcast_to(np.asarray(z, complex), f.shape))]
    long = 60 + 1j * 300 * (f / 7.0e6 - 7.0e6 / f)
    stand, ways_ = recipes(rows(long), 7.4)
    assert ways_[0]["kind"] == "cut" and "Shorten" in ways_[0]["title"] and stand["swr"] > 1.5, ways_
    stand, ways_ = recipes(rows(450 + 0j), 14.2)
    assert any("9:1" in r["title"] and r["swr"] < 1.1 for r in ways_), ways_
    rng = np.random.default_rng(3)
    helped = 0
    for _ in range(200):                          # whatever it promises comes out when the parts are really put on
        z, mhz = complex(rng.uniform(5, 800), rng.uniform(-600, 600)), float(rng.choice([1.9, 3.75, 7.15, 14.2, 21.2, 27.2, 28.4, 51]))
        stand, ways_ = recipes(rows(z), mhz)
        helped += bool(ways_)
        for r in ways_:
            assert 1 <= r["swr"] <= max(4, stand["swr"]) and r["how"] and all("nan" not in h for h in r["how"]), r
    assert helped > 120, helped
    for want in (0.1e-6, 0.5e-6, 1e-6, 3e-6, 10e-6, 25e-6):
        form, n, inch, made = turns(want)
        assert abs(made / want - 1) < 0.12, (want, form, n, made)
    # Wheeler's rule against a sum by rings, each on each (Maxwell's, by the elliptic integrals), for one coil
    form, n, inch, made = turns(1e-6)
    r = (dict(FORMS)[form] / 2 + THICK / 2) * 0.0254
    total = 0.0
    for i in range(n):
        for j in range(n):
            d = abs(i - j) * THICK * 0.0254 or 0.3 * THICK * 0.0254
            a = np.linspace(0, np.pi, 2001)
            total += 4e-7 * np.pi * r * r * np.trapezoid(np.cos(a) / np.sqrt(2 * r * r * (1 - np.cos(a)) + d * d), a)
    assert abs(total / made - 1) < 0.12, (total, made)
    assert recipes(rows(52 + 1j), 14)[1] == [] and recipes(rows(50), 60)[0] is None
    print(f"all right: for {helped} of 200 made-up antennas a way was found; a coil by the rule and by the rings {100 * abs(total / made - 1):.0f} % apart")


if __name__ == "__main__":
    try_out()
