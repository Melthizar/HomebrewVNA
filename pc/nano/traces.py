"""What a trace can show: 30 ways to look at a reflection, their names, their first scale, and how a marker reads them.

A reflection is one complex number for each point; here the whole row at once. An antenna with nothing coming back is 0, open is 1, short is -1.

Code written by Anthropic's Claude Opus.
"""
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import say

LINE = 50.0
ROWS = 8                                         # the plot's rows


def z(s):
    return LINE * (1 + s) / (1 - s)


def y(s):
    return (1 - s) / (1 + s) / LINE


def size(s):
    return np.abs(s)


def swr(s):
    a = np.abs(s)
    return np.where(a > 0.99, np.inf, (1 + a) / (1 - np.minimum(a, 0.99)))


def delay(s, f):
    """How long the wave is away: the turn from the point before to the point after, over the hertz between them."""
    n = len(s)
    if n < 2 or f[-1] <= f[0]:
        return np.zeros(n)
    before, after = np.maximum(np.arange(n) - 1, 0), np.minimum(np.arange(n) + 1, n - 1)
    return np.angle(s[before] * np.conj(s[after])) / (2 * np.pi * np.maximum(f[after] - f[before], 1e-9))


def w(f):
    return 2 * np.pi * f


def through(s):
    """A part in line between the two plugs, from what comes through."""
    return 2 * LINE * (1 - s) / s


def across(s):
    """A part from the line to ground between the two plugs."""
    return LINE / 2 * s / (1 - s)


@dataclass(frozen=True)
class Kind:
    name: str                                    # on the screen
    key: str                                     # in the menu
    reads: Callable                              # (reflection, hertz) -> numbers; none for the round charts
    unit: str = ""
    ref: float = 0                               # on which row, from the bottom, its reference line lies at first
    scale: float = 1.0                           # how much a row is at first
    places: tuple = ("F", 3)                     # how a marker writes it: F with a letter for the size, f plainly
    change: tuple = ("F", 3)                     # and how it writes the difference between two markers
    tail: str = ""                               # behind the number: j
    small: bool = False                          # farads, henries and seconds: the keypad has n and p


MID = ROWS / 2
OHM, SIEMENS = "Ω", "S"
KINDS = {
    "logmag": Kind("LOGMAG", "LOGMAG", lambda s, f: 20 * np.log10(np.maximum(size(s), 1e-12)), "dB", ROWS - 1, 10, ("f", 2), ("f", 3)),
    "phase": Kind("PHASE", "PHASE", lambda s, f: np.degrees(np.angle(s)), "°", MID, 90, ("f", 2), ("f", 2)),
    "delay": Kind("DELAY", "DELAY", delay, "s", MID, 1e-9, ("F", 4), ("F", 4), small=True),
    "smith": Kind("SMITH", "SMITH", None),
    "polar": Kind("POLAR", "POLAR", None),
    "linear": Kind("LINEAR", "LINEAR", lambda s, f: size(s), "", 0, 0.125, ("F", 4), ("F", 4)),
    "swr": Kind("SWR", "SWR", lambda s, f: swr(s), "", 0, 0.25, ("f", 3), ("f", 3)),
    "real": Kind("REAL", "REAL", lambda s, f: s.real, "", MID, 0.25, ("f", 6), ("f", 5)),
    "imag": Kind("IMAG", "IMAG", lambda s, f: s.imag, "", MID, 0.25, ("f", 6), ("f", 5), "j"),
    "r": Kind("R", "RESISTANCE", lambda s, f: np.abs(z(s).real), OHM, 0, 100),
    "x": Kind("X", "REACTANCE", lambda s, f: z(s).imag, OHM, MID, 100),
    "z": Kind("|Z|", "|Z|", lambda s, f: np.abs(z(s)), OHM, 0, 50),
    "zp": Kind("Z phase", "Z PHASE", lambda s, f: np.degrees(np.arctan2(2 * s.imag, 1 - size(s) ** 2)), "°", MID, 90, ("f", 1), ("f", 2)),
    "g": Kind("G", "CONDUCTANCE", lambda s, f: np.abs(y(s).real), SIEMENS, 0, 0.01),
    "b": Kind("B", "SUSCEPTANCE", lambda s, f: y(s).imag, SIEMENS, MID, 0.01),
    "y": Kind("|Y|", "|Y|", lambda s, f: np.abs(y(s)), SIEMENS, 0, 0.02),
    "rp": Kind("Rp", "PARALLEL R", lambda s, f: 1 / np.abs(y(s).real), OHM, 0, 100),
    "xp": Kind("Xp", "PARALLEL X", lambda s, f: -1 / y(s).imag, OHM, MID, 100),
    "cs": Kind("Cs", "SERIES C", lambda s, f: -1 / (w(f) * z(s).imag), "F", MID, 1e-8, ("F", 4), ("F", 4), small=True),
    "ls": Kind("Ls", "SERIES L", lambda s, f: z(s).imag / w(f), "H", MID, 1e-8, ("F", 4), ("F", 4), small=True),
    "cp": Kind("Cp", "PARALLEL C", lambda s, f: y(s).imag / w(f), "F", MID, 1e-8, ("F", 4), ("F", 4), small=True),
    "lp": Kind("Lp", "PARALLEL L", lambda s, f: -1 / y(s).imag / w(f), "H", MID, 1e-8, ("F", 4), ("F", 4), small=True),
    "q": Kind("Q", "Q FACTOR", lambda s, f: np.abs(2 * s.imag / (1 - size(s) ** 2)), "", 0, 10, ("f", 4), ("f", 3)),
    "rser": Kind("Rser", "SERIES R", lambda s, f: through(s).real, OHM, MID, 100),
    "xser": Kind("Xser", "SERIES X", lambda s, f: through(s).imag, OHM, MID, 100),
    "zser": Kind("|Zser|", "SERIES |Z|", lambda s, f: np.abs(through(s)), OHM, MID, 100),
    "rsh": Kind("Rsh", "SHUNT R", lambda s, f: across(s).real, OHM, MID, 100),
    "xsh": Kind("Xsh", "SHUNT X", lambda s, f: across(s).imag, OHM, MID, 100),
    "zsh": Kind("|Zsh|", "SHUNT |Z|", lambda s, f: np.abs(across(s)), OHM, MID, 100),
    "q21": Kind("Q", "Q FACTOR", lambda s, f: np.abs(s.imag / (s.real - size(s) ** 2)), "", 0, 10, ("f", 4), ("f", 3)),
}
ROUND = ("smith", "polar")
BOTH = ("logmag", "phase", "delay", "linear", "real", "imag", "polar", "smith")            # make sense for either plug

# how a marker reads on a round chart: name in the menu, first number, second number, its unit
MARKS = {
    "lin": ("LIN", "linear", "phase"), "log": ("LOG", "logmag", "phase"), "ri": ("Re + Im", "real", "imag"),
    "rx": ("R + jX", "r", "x"), "rlc": ("R + L/C", "r", "x"), "gb": ("G + jB", "g", "b"), "glc": ("G + L/C", "g", "xp"),
    "rpxp": ("Rp + jXp", "rp", "xp"), "rplc": ("Rp + L/C", "rp", "xp"),
    "rxsh": ("R+jX SHUNT", "rsh", "xsh"), "rlcsh": ("R+L/C SH..", "rsh", "xsh"), "rxser": ("R+jX SERIES", "rser", "xser"), "rlcser": ("R+L/C SER..", "rser", "xser"),
}
MARKS_S11 = ("lin", "log", "ri", "rx", "rlc", "gb", "glc", "rpxp", "rplc")
MARKS_S21 = ("lin", "log", "ri", "rxsh", "rlcsh", "rxser", "rlcser")
ADMITTANCE = ("gb", "glc", "rpxp", "rplc")       # these turn the Smith chart round
COILS = ("rlc", "glc", "rplc", "rlcsh", "rlcser")


def numbers(kind, s, f):
    """A whole trace's numbers; what has none (a division by nothing) is endless."""
    with np.errstate(all="ignore"):
        v = np.asarray(KINDS[kind].reads(np.asarray(s, complex), np.asarray(f, float)), float)
    return np.where(np.isnan(v), np.inf, v)


def written(kind, v, change=False, point="."):
    k = KINDS[kind]
    how, places = k.change if change else k.places
    front = "Δ" if change and kind != "delay" else ""
    return front + (say.plain(v, places, point=point) if how == "f" else say.si(v, places, point=point)) + k.tail + k.unit


def round_mark(how, s, f, i, point="."):
    """A marker's words on a round chart."""
    _, first, second = MARKS[how]
    a, b = float(numbers(first, s, f)[i]), float(numbers(second, s, f)[i])
    unit = KINDS[first].unit
    if how == "lin":
        return f"{say.plain(a, 2, point=point)} {say.plain(b, 1, True, point)}°"
    if how == "log":
        return f"{say.plain(a, 1, point=point)}dB {say.plain(b, 1, True, point)}°"
    if how in COILS:                             # a reactance as the part it would be: below nothing a capacitor, else a coil
        turn = w(f[i])
        part, letter = (-1 / (turn * b) if b else np.inf, "F") if b < 0 else (b / turn if turn else np.inf, "H")
        return f"{say.si(a, point=point)}{unit} {say.si(part, point=point)}{letter}"
    return say.si(a, point=point) + say.si(b, plus=True, point=point, j=True) + unit
