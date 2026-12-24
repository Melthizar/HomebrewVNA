"""Numbers as the small unit writes them: 27.185 000 MHz, 1.24, 59.6pF, and back again from what was typed on its keypad.

Code written by Anthropic's Claude Opus.
"""
import math

BIG, LITTLE = " kMGTPEZY", "mµnpfazy"
STEPS = {"G": 1e9, "M": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "n": 1e-9, "p": 1e-12}


def plain(v, places, plus=False, point="."):
    """A number with so many places after the point."""
    if not math.isfinite(v):
        return ("-" if v < 0 else "+" if plus else "") + "∞ "
    return f"{v:{'+' if plus else ''}.{places}f}".replace(".", point)


def si(v, places=3, plus=False, point=".", j=False):
    """A number with a letter for its size: 0.0000000000596 -> 59.6p. `places` counts the figures after the first; noughts at the end are left off."""
    sign, a = "-" if v < 0 else "+" if plus else "", abs(v) * (1 + 1e-12)                  # 0.9999999999999 is 1
    sign += "j" if j else ""
    if not math.isfinite(a):
        return sign + "∞ "
    letter = ""
    if a >= 1000:
        n = 0
        while a >= 1000 and n < len(BIG) - 1:
            a, n = a / 1000, n + 1
        letter = BIG[n]
    elif a < 1:
        n = 0
        while a < 1 and n < len(LITTLE):
            a, n = a * 1000, n + 1
        letter = LITTLE[n - 1] if a > 1e-3 else ""
    places = max(0, places - bool(letter) - (2 if a >= 100 else 1 if a >= 10 else 0))
    t = f"{a:.{places}f}"
    if places:
        t = t.rstrip("0").rstrip(".")
    return sign + t.replace(".", point) + letter


def freq(f, places=None):
    """A frequency: 27185000 -> '27.185 000 M'; with places, cut off after so many: '27.185M'."""
    f = int(f)
    groups = f"{f:,}".split(",")
    letter = BIG[len(groups) - 1]
    if places is None:
        return groups[0] + ("." + " ".join(groups[1:]) + " " if len(groups) > 1 else "") + letter
    return groups[0] + ("." + "".join(groups[1:])[:places] if len(groups) > 1 else "") + letter


def value(typed):
    """What was typed, as a number: '-1.5n' -> -0.0000000015. Nonsense is 0, as on the unit."""
    t = typed.strip().replace(",", ".")
    times = 1.0
    if t and t[-1] in STEPS:
        times, t = STEPS[t[-1]], t[:-1]
    try:
        v = float(t) * times
        return v if math.isfinite(v) else 0.0
    except ValueError:
        return 0.0


def shifted(typed, letter):
    """7.1 and M -> 7100000, as a whole number of hertz."""
    return int(round(value(typed) * STEPS.get(letter, 1.0) + (1e-6 if letter else 0)))
