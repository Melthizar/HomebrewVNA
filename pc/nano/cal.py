"""The unit's own calibration: OPEN, SHORT, LOAD, ISOLN and THRU read over the span on the screen, and what is worked out of them.

Three error terms for the first plug: what comes back by itself (ed), how the plug itself reflects (es), how much of the wave is read (er); two for the second:
what leaks over (ex) and one over how much comes through (et). Between the calibrated points they are joined by straight lines; outside, the last point holds.

`Factory` is the first place's calibration here: not read by the unit but taken from the bench's own table, for any frequency anew, so it is never coarser than that.

Code written by Anthropic's Claude Opus.
"""
import numpy as np

PARTS = ("load", "open", "short", "thru", "isoln")
LETTERS = (("O", "open"), ("S", "short"), ("D", "load"), ("R", "er"), ("S", "es"), ("T", "et"), ("t", "thru"), ("X", "isoln"))    # at the screen's left edge, in this order


def three(read_open, read_short, read_load):
    """ed, es, er out of what the three standards read."""
    with np.errstate(all="ignore"):
        o, s = read_open - read_load, read_short - read_load
        es = (o + s) / (o - s)
        return read_load, np.nan_to_num(es), np.nan_to_num(-(1 + es) * s, nan=1.0)


class Cal:
    kind = "own"

    def __init__(self, low=0, high=0, points=0, power="auto"):
        self.low, self.high, self.points, self.power = int(low), int(high), points, power
        self.read = {}                           # part -> its row, while it is being calibrated
        self.terms = {}                          # ed, es, er, et, ex: when it is done
        self.have = set()                        # what the letters at the left edge tell
        self.apply = False

    def fits(self, low, high, points):
        return (self.low, self.high, self.points) == (int(low), int(high), points)

    def took(self, part, row):
        """One standard was read: what was worked out with the old one goes."""
        self.read[part] = np.asarray(row, complex)
        self.have.add(part)
        self.have -= {"open": {"es", "er"}, "short": {"es", "er"}, "thru": {"et"}}.get(part, set())
        self.apply = False

    def done(self):
        """Works the terms out of what was read; what was not read counts as perfect."""
        n, r = self.points, self.read
        nothing, whole = np.zeros(n, complex), np.ones(n, complex)
        ed = r.get("load", self.terms.get("ed", nothing) if "load" in self.have else nothing)
        ex = r.get("isoln", self.terms.get("ex", nothing) if "isoln" in self.have else nothing)
        es, er = nothing, whole
        if "open" in self.have and "short" in self.have:
            _, es, er = three(r["open"], r["short"], ed)
            self.have -= {"open", "short"}
            self.have |= {"es", "er"}
        elif "open" in self.have:
            er = r["open"] - ed
            self.have = self.have - {"open"} | {"er"}
        elif "short" in self.have:
            er = -(r["short"] - ed)
            self.have = self.have - {"short"} | {"er"}
        elif "er" in self.have:
            es, er = self.terms["es"], self.terms["er"]
        et = whole
        if "thru" in self.have:
            with np.errstate(all="ignore"):
                et = np.nan_to_num(1 / (r["thru"] - ex), nan=1.0)
            self.have = self.have - {"thru"} | {"et"}
        elif "et" in self.have:
            et = self.terms["et"]
        self.terms = {"ed": ed, "es": es, "er": er, "et": et, "ex": ex}
        self.apply = True

    def at(self, f):
        """The five terms at every frequency of a row."""
        if self.high <= self.low:
            return {k: np.full(len(f), v[0]) for k, v in self.terms.items()}
        grid = np.linspace(self.low, self.high, self.points)
        return {k: np.interp(f, grid, v.real) + 1j * np.interp(f, grid, v.imag) for k, v in self.terms.items()}

    def correct(self, f, s11, s21, enhanced):
        if not self.apply or not self.terms:
            return s11, s21
        t = self.at(f)
        with np.errstate(all="ignore"):
            m = s11 - t["ed"]
            good = np.nan_to_num(m / (t["er"] + t["es"] * m), nan=1.0, posinf=1.0, neginf=-1.0)
            over = (s21 - t["ex"]) * t["et"]
            return good, over * (1 - t["es"] * good) if enhanced else over

    def kept(self):
        pairs = lambda v: [[round(float(c.real), 7), round(float(c.imag), 7)] for c in v]
        return {"kind": self.kind, "low": self.low, "high": self.high, "points": self.points, "power": self.power, "have": sorted(self.have), "apply": self.apply,
                "terms": {k: pairs(v) for k, v in self.terms.items()}, "read": {k: pairs(v) for k, v in self.read.items()}}


class Factory(Cal):
    """From the bench's own table. `raw(f, reflection)` tells what the unit would read, uncorrected, with that reflection on the plug."""
    kind = "bench"

    def __init__(self, raw, low, high, points):
        super().__init__(low, high, points)
        self.raw = raw
        self.have, self.apply = {"load", "er", "es"}, True
        self.terms = {"et": np.ones(1, complex), "ex": np.zeros(1, complex)}

    def took(self, part, row):
        raise RuntimeError("the first calibration is never written over")          # a new one is made instead (unit.collect)

    def at(self, f):
        ed, es, er = three(self.raw(f, 1.0), self.raw(f, -1.0), self.raw(f, 0.0))
        return {"ed": ed, "es": es, "er": er, "et": np.ones(len(f), complex), "ex": np.zeros(len(f), complex)}

    def kept(self):
        return {"kind": self.kind, "low": self.low, "high": self.high, "points": self.points, "apply": self.apply}


def back(kept, raw):
    """A calibration as it was kept; anything else raises ValueError."""
    try:
        if kept["kind"] == "bench":
            c = Factory(raw, kept["low"], kept["high"], int(kept["points"]))
            c.apply = bool(kept["apply"])
            return c
        c = Cal(kept["low"], kept["high"], int(kept["points"]), str(kept["power"]))
        row = lambda v: np.array([complex(*p) for p in v])
        c.terms, c.read = {k: row(v) for k, v in kept["terms"].items()}, {k: row(v) for k, v in kept["read"].items()}
        if any(len(v) != c.points for v in [*c.terms.values(), *c.read.values()]):
            raise ValueError("rows of another length")
        c.have, c.apply = set(kept["have"]), bool(kept["apply"])
        if c.apply and set(c.terms) != {"ed", "es", "er", "et", "ex"}:
            raise ValueError("terms are missing")
        return c
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("a calibration that makes no sense") from e
