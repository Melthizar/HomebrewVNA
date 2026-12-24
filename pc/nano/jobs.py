"""The MEASURE menu's jobs: matching parts, a cable's length and loss, the places where an antenna is in tune, and four for what comes through the second plug.

Each takes the unit (its frequencies u.f, reflections u.s11, u.s21) and gives lines of words for the screen; a line may be a list of columns. Some set markers, as the real one does.

Code written by Anthropic's Claude Opus.
"""
import math

import numpy as np

from . import say, traces

LIGHT = 299792458.0                              # metres a second


def crossing(v, level, start, way):
    """From point `start` on, to the right (1) or left (-1): where the row crosses a level -> (point before it, part of a step), or None. Between points a parabola."""
    n, x = len(v), start
    over = v[x] > level
    while 0 <= x < n and (v[x] > level) == over:
        x += way
    if not 0 <= x < n:
        return None
    x -= way                                     # the last point on the old side
    y2, y3 = v[x], v[x + way]
    y1 = v[x - way] if 0 <= x - way < n else y2
    a, b, c = 0.5 * (y1 + y3) - y2, 0.5 * (y3 - y1), y2 - level
    straight = (level - y2) / (y3 - y2)
    if abs(a) > 1e-12 * max(abs(b), 1e-30):
        inside = b * b - 4 * a * c
        if inside >= 0:
            for root in ((-b + math.sqrt(inside)) / 2 / a, (-b - math.sqrt(inside)) / 2 / a):
                if 0 <= root <= 1:
                    return x, float(root) * way
    return x, float(straight) * way


def at(f, found):
    x, part = found
    other = min(max(x + (1 if part >= 0 else -1), 0), len(f) - 1)
    return float(f[x] + abs(part) * (f[other] - f[x]))


def between(f, s, hertz):
    """The reflection at a frequency between two points."""
    return complex(np.interp(hertz, f, s.real), np.interp(hertz, f, s.imag))


def one(kind, s, f):
    return float(traces.numbers(kind, np.array([s]), np.array([f]))[0])


# ---- L/C MATCH
def solutions(r, x, z0=traces.LINE):
    """Up to four ways to make r + jx into z0 with two parts: (across the source, in line, across the load), each a reactance, 0 for none."""
    if r <= 0.5:
        return None
    back = abs((complex(r, x) - z0) / (complex(r, x) + z0))
    if (1 + back) / (1 - back) <= 1.1 or x / r >= 100:
        return []
    if r * 1.1 > z0 and r < z0 * 1.1:            # the resistance fits already: one part takes the reactance away
        return [(0.0, -x, 0.0)]

    def roots(a, b, c):
        inside = b * b - 4 * a * c
        return () if inside < 0 or a == 0 else ((-b + math.sqrt(inside)) / 2 / a, (-b - math.sqrt(inside)) / 2 / a)
    out = []
    if r >= z0 or r * r + x * x > z0 * r:        # a part across the load first, then one in line
        for p in roots(z0 - r, 2 * x * z0, z0 * (x * x + r * r)):
            both = 1j * p * complex(r, x) / (1j * p + complex(r, x))
            out.append((0.0, -both.imag, p))
        if r >= z0:
            return out
    for q in roots(1.0, 2 * x, r * r + x * x - z0 * r):                                 # a part in line first, then one across the source
        g = 1 / complex(r, x + q)
        out.append((1 / g.imag if g.imag else 0.0, q, 0.0))
    return out


def part(x, f):
    """A reactance as the part to buy."""
    if not x or not math.isfinite(x):
        return ""
    return say.si(-1 / (2 * math.pi * f * x), 2) + "F" if x < 0 else say.si(x / (2 * math.pi * f), 2) + "H"


def lc_match(u):
    said = [f"L/C match for source Z0 = {traces.LINE:.1f}Ω"]
    m = u.active_marker()
    if m is None:
        return said
    i = min(m["at"], len(u.f) - 1)
    ways = solutions(one("r", u.s11[i], u.f[i]), one("x", u.s11[i], u.f[i]))
    if ways is None:
        return said + ["No LC match for this"]
    if not ways:
        return said + ["No need for LC match"]
    return said + [["Src shunt", "Series", "Load shunt"]] + [[part(x, u.f[i]) for x in way] for way in ways]


# ---- CABLE and RESONANCE
def cable(u):
    said, u.found = ["S11 CABLE"], {}
    first = crossing(u.s11.imag, 0.0, 0, 1)
    length = None
    if first:
        quarter = at(u.f, first)
        electric = LIGHT / 4 / quarter                                      # a quarter of a wave long, at full speed of light
        speed, length = u.p["vf"] / 100, u.cable_length or u.p["vf"] / 100 * electric
        half = quarter / 2                                                  # an eighth of a wave long there: its reactance is its ohms
        if u.f[0] < half < u.f[-1]:
            ohm = abs(one("x", between(u.f, u.s11, half), half))
            said.append(f"Z0 = {say.si(ohm)}Ω")
            u.found["ohm"] = ohm
        if u.cable_length:
            speed = u.cable_length / electric
            said.append(f"VF = {100 * speed:.2f}% (Length = {say.si(length)}m)")
        else:
            said.append(f"Length = {say.si(length)}m (VF={u.p['vf']}%)")
        u.found |= {"metres": length, "speed": speed}
    m = u.active_marker()
    if m is not None and len(u.f) > 3 and u.f[-1] > u.f[0]:
        root = np.sqrt(u.f * 1e-9)
        curve = np.polyfit(root, -0.5 * traces.numbers("logmag", u.s11, u.f), 2)                # there and back again: half of what is lost
        i = min(m["at"], len(u.f) - 1)
        loss = float(np.polyval(curve, root[i]))
        u.found["loss"] = loss
        said.append(f"Loss = {say.si(loss)}dB at {say.si(u.f[i], 4)}Hz")
        if length:
            said.append(f"Att = {say.si(loss * 100 / length)}dB/100m at {say.si(u.f[i], 4)}Hz")
    return said


def resonance(u):
    said, start, found = ["S11 RESONANCE"], 0, []
    while len(found) < 6 and start < len(u.f) - 1:
        c = crossing(u.s11.imag, 0.0, start, 1)
        if not c:
            break
        found.append(at(u.f, c))
        start = c[0] + 1
    if not found:
        near = np.abs(traces.numbers("x", u.s11, u.f))
        i = int(np.argmin(near))
        if 0 < i < len(near) - 1 and math.isfinite(near[i]):
            found = [float(u.f[i])]
    if not found:
        return said + ["Not found"]
    for f in found:
        s = between(u.f, u.s11, f)
        said.append(f"{say.freq(f)}Hz, {say.si(one('r', s, f))}{say.si(one('x', s, f), plus=True, j=True)}Ω")
    return said


# ---- what comes through the second plug
def hill(v, most=True):
    """The highest (or lowest) point and its height between the points."""
    i = int(np.argmax(v) if most else np.argmin(v))
    if not 0 < i < len(v) - 1 or v[i - 1] == v[i + 1]:
        return i, float(v[i])
    y1, y2, y3 = v[i - 1], v[i], v[i + 1]
    bend = 8 * (y1 - 2 * y2 + y3)
    return i, float(y2 - (y3 - y1) ** 2 / bend) if bend else float(y2)


def lc_shunt(u, name="LC-SHUNT"):
    rl, turn = u.c["measure_r"], u.s21.imag / u.s21.real
    i, low = hill(np.abs(u.s21) ** 2, False)
    share = math.sqrt(max(low, 0))
    r = rl * share / (2 * (1 - share)) if share < 1 else -1
    if r <= 0:
        return [name, "Not found"]
    u.put_marker(0, i)
    lean = rl / (rl + 4 * r)
    a, b = crossing(turn, -lean, i, -1), crossing(turn, lean, i, 1)
    if not a or not b or at(u.f, b) <= at(u.f, a):
        return [name, "Not found"]
    u.put_marker(1, a[0])
    u.put_marker(2, b[0])
    f1, f2 = at(u.f, a), at(u.f, b)
    width, middle = f2 - f1, math.sqrt(f1 * f2)
    return [name, *parts(middle, r / (2 * math.pi * width), width / (2 * math.pi * middle ** 2 * r), r, middle / width)]


def parts(f, coil, cap, r, q):
    return [f"Fs={say.freq(f)}Hz", f"Lm={say.si(coil)}H  Cm={say.si(cap)}F  Rm={say.si(r)}Ω", f"Q={q:.3f}"]


def series(u):
    """-> (frequency, coil, capacitor, ohms, Q) of a part in line, or None."""
    rl, turn = u.c["measure_r"], u.s21.imag / u.s21.real
    i, high = hill(np.abs(u.s21) ** 2)
    if i == 0 or high <= 0:
        return None
    r = 2 * rl * (1 / math.sqrt(high) - 1)
    if r <= 0:
        return None
    u.put_marker(0, i)
    a, b = crossing(turn, 1.0, i, -1), crossing(turn, -1.0, i, 1)
    if not a or not b or at(u.f, b) <= at(u.f, a):
        return None
    u.put_marker(1, a[0])
    u.put_marker(2, b[0])
    f1, f2 = at(u.f, a), at(u.f, b)
    width, middle, all_r = f2 - f1, math.sqrt(f1 * f2), 2 * rl + r
    coil = all_r / (2 * math.pi * width)
    return middle, coil, width / (2 * math.pi * middle ** 2 * all_r), r, 2 * math.pi * middle * coil / r


def lc_series(u):
    got = series(u)
    return ["LC-SERIES"] + (parts(*got) if got else ["Not found"])


def crystal(u):
    got = series(u)
    if not got:
        return ["XTAL-SERIES", "Not found"]
    said = ["XTAL-SERIES", *parts(*got)]
    i, _ = hill(np.abs(u.s21) ** 2, False)
    if i and u.f[i] > got[0]:
        u.put_marker(3, i)
        apart = float(u.f[i] - got[0])
        said += [f"Fp={say.freq(u.f[i])}Hz  ΔF={apart:.0f}", f"Cp={say.si(got[2] * got[0] / 2 / apart)}F"]
    return said


def through_filter(u):
    db = traces.numbers("logmag", u.s21, u.f)
    i, top = hill(db)
    if top < -50:
        return ["S21 FILTER"]
    u.put_marker(0, i)
    sides = {}
    for side, way, mark in (("low", -1, 1), ("high", 1, 2)):
        found = [crossing(db, top - down, i, way) for down in (3, 6, 10, 20)]
        f = [at(u.f, c) if c else 0.0 for c in found]
        if found[0]:
            u.put_marker(mark, found[0][0])
        steep = 10 / abs(math.log10(f[3] / f[2])) if f[2] and f[3] and f[2] != f[3] else 0.0
        sides[side] = (f, steep)
    low, high = sides["low"], sides["high"]
    band = bool(low[0][0] and high[0][0])
    said = ["S21 FILTER"]
    if band:
        middle, wide = math.sqrt(low[0][0] * high[0][0]), high[0][0] - low[0][0]
        said += [f"f: {say.si(middle, 6)}Hz ({say.si(top)}dB)", f"Bw (-3dB): {say.si(wide, 6)}Hz", f"Bw (-6dB): {say.si(max(high[0][1] - low[0][1], 0), 6)}Hz", f"Q: {say.si(middle / wide)}"]
    else:
        said.append(f"f: {say.si(float(u.f[i]), 6)}Hz ({say.si(top)}dB)")
    shown = [(n, s) for n, s in (("Low-side" if band else "High-pass", low), ("High-side" if band else "Low-pass", high)) if s[0][0]]
    if shown:
        cell = lambda v, unit, places=6: say.si(v, places) + unit if v else ""
        said += [["", *(n for n, _ in shown)], ["f(-3):", *(cell(s[0][0], "Hz") for _, s in shown)], ["f(-6):", *(cell(s[0][1], "Hz") for _, s in shown)],
                 ["Roll:", *(cell(s[1], "dB/dec", 3) for _, s in shown)], ["", *(cell(s[1] * math.log10(2), "dB/oct", 3) for _, s in shown)]]
    return said


JOBS = {"lc": lc_match, "cable": cable, "resonance": resonance, "shunt": lc_shunt, "series": lc_series, "xtal": crystal, "filter": through_filter}


def lines(u):
    """What the job that is on has to say now; nothing in the time view."""
    if u.p["measure"] == "none" or u.p["time"] or not len(u.s11):
        return []
    with np.errstate(all="ignore"):
        try:
            return JOBS[u.p["measure"]](u)
        except (ZeroDivisionError, ValueError, IndexError, FloatingPointError):         # readings no sum can be made of
            return [u.p["measure"].upper(), "Not found"]
