"""The look-alike of a NanoVNA: its whole state, what a tap or the lever does, its places to save in, its sums. It draws nothing (plot.py) and talks to no Pico (run.py).

Two rows of readings come in after every sweep, uncorrected: took(). Everything the screen shows is worked out of them here.


Code written by Anthropic's Claude Opus.
"""
import copy
import json
import threading
import time

import numpy as np

from . import cal, card, menus, plot, say, traces
from .screen import LOOKS

LOWEST, HIGHEST = 600, 2_700_000_000             # hertz: what can be typed in
MOVES = ("marker", "f0", "f1", "edelay")         # what the lever moves
BOX = 2.0                                        # seconds a message stands


def new_props(look, antenna=False):
    """How a unit stands: out of the box, or (antenna) as somebody who measures antennas would have saved it."""
    t = lambda on, kind, ch, mark, scale=None, ref=None: {"on": on, "kind": kind, "ch": ch, "mark": mark, "scale": scale or traces.KINDS[kind].scale, "ref": traces.KINDS[kind].ref if ref is None else ref}
    rows = [t(True, "logmag", 0, "rx"), t(True, "logmag", 1, "ri"), t(True, "smith", 0, "rx"), t(True, "phase", 1, "ri")]
    if antenna:
        rows = [t(True, "logmag", 0, "rx"), t(True, "swr", 0, "rx", 1.0), t(True, "smith", 0, "rx"), t(False, "phase", 1, "ri")]
    return {"f0": 50_000, "f1": 900_000_000, "var": 0, "middle": False, "points": look.most, "traces": rows,
            "markers": [{"on": n == 0, "at": (n + 1) * 10 * look.most // 100 - 1, "f": 0} for n in range(8)], "trace": 0, "marker": 0, "before": None, "power": "auto", "measure": "none", "vf": 70,
            "edelay": [0.0, 0.0], "var_delay": 0.0, "s21off": 0.0, "time": False, "func": "bandpass", "window": "NORMAL", "track": False, "delta": False, "enhanced": False}


def new_config():
    return {"auto_name": False, "arith": False, "serial": False, "search_min": False, "show_grid": False, "dot_grid": False, "remember": False, "flip": False, "comma": False, "tiff": False, "uid": False,
            "bw": 1000, "bright": 70, "threshold": 300_000_100, "tcxo": 26_000_000, "vbat": 420, "if_off": 12000, "measure_r": 50.0, "gen": 0, "speed": 115200, "smooth": 0, "rtc_out": False, "rtc_cal": 0.0,
            "clock": 0.0}


class Unit:
    def __init__(self, model, home, bench, told=lambda: None):
        """bench: raw(hertz, reflection) -> what is read, uncorrected, with that on the plug; ready(): has it a table; about(): words on the Pico and its volts."""
        self.look, self.home, self.bench, self.told = LOOKS[model], home, bench, told
        (home / "sd").mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.power, self.shown = True, None
        self.on()

    # ---- power, places, settings
    def on(self):
        """The switch pushed to ON: the kept settings, and place 0."""
        self.c = new_config() | self._read("config", {"auto_name": True, "search_min": True})
        self.p, self.cal, self.place = new_props(self.look), cal.Cal(), None
        self.f = np.zeros(0)
        self.s11 = self.s21 = np.zeros(0, complex)
        self.r11 = self.r21 = None               # the last sweep, uncorrected
        self.loaded = False                      # what is shown came from a file
        self.stored = None                       # the stored trace, as drawn
        self.sweeping, self.done = True, 0.0     # done: how much of the running sweep is through
        self.wanted = 0                          # goes up when a running sweep has become useless
        self.collecting = None                   # the standard that is being read
        self.mode, self.stack, self.chosen, self.lever = "plot", ["top"], -1, "marker"
        self.asking, self.typed = None, ""       # the keypad's
        self.files = card.Browser()
        self.box, self.held, self.drawing = None, None, []
        self.cable_length, self.found = 0.0, {}
        self._load(self.kept_place(0), 0)
        if self.c["remember"]:
            was = self._read("state", {})
            if was:
                self.p.update({k: was[k] for k in ("f0", "f1", "points", "var", "middle") if k in was})
                self.lever = was.get("lever", "marker") if was.get("lever") in MOVES else "marker"
                self.span_changed()

    def switch_power(self):
        with self.lock:
            self.power = not self.power
            self.wanted += 1
            if self.power:
                self.on()
            self.changed()

    def _path(self, name):
        return self.home / f"{name}.json"

    def _read(self, name, otherwise):
        try:
            got = json.loads(self._path(name).read_text(encoding="utf-8"))
            return got if isinstance(got, dict) else otherwise
        except (OSError, ValueError):
            return otherwise

    def _write(self, name, thing):
        fresh = self._path(name).with_suffix(".new")
        fresh.write_text(json.dumps(thing), encoding="utf-8")
        fresh.replace(self._path(name))

    def kept_place(self, n):
        """What lies in a place; in the first one, when nobody saved there, the calibration of the bench itself, 1 to 54 MHz."""
        got = self._read(f"place-{n}", None)
        if got and isinstance(got.get("p"), dict) and "cal" in got and all(isinstance(got["p"].get(k), (int, float)) for k in ("f0", "f1")):
            return got                           # anything else counts as empty
        if n == 0 and self.bench.ready():
            p = new_props(self.look, antenna=True) | {"f0": 1_000_000, "f1": 54_000_000, "points": 101}
            for m in p["markers"]:
                m["at"] = m["at"] * 100 // (self.look.most - 1)
            return {"p": p, "cal": {"kind": "bench", "low": 1_000_000, "high": 54_000_000, "points": 101, "apply": True}}
        return None

    def _load(self, kept, n):
        """A whole set-up taken over. A broken one is not: the unit stands as out of the box then."""
        self.p, self.cal, self.place = new_props(self.look), cal.Cal(), None
        if kept:
            try:
                p = new_props(self.look) | {k: v for k, v in kept["p"].items() if k in self.p}
                c = cal.back(kept["cal"], self.bench.raw)
                if c.kind == "bench" and not self.bench.ready():
                    raise ValueError("the bench has no table")
                if not (LOWEST <= p["f0"] <= p["f1"] <= HIGHEST and 21 <= p["points"] <= self.look.most and len(p["traces"]) == 4 and len(p["markers"]) == 8):
                    raise ValueError("a set-up out of bounds")
                self.p, self.cal, self.place = p, c, n
                self.span_changed()
                plot.picture(self)               # it must be fit to be drawn, too
                return
            except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
                print("a place that cannot be used:", n, type(e).__name__, e, flush=True)
                self.p, self.cal, self.place = new_props(self.look), cal.Cal(), None
        self.span_changed()

    def save(self, n):
        self._write(f"place-{n}", {"p": self.p, "cal": self.cal.kept()})
        self.place = n
        self.stack.pop()
        self.mode = "plot"

    def recall(self, n):
        kept = self.kept_place(n)
        if kept or n:
            self._load(kept, n if kept else None)
        else:
            self._load(None, None)

    def save_config(self):
        self._write("config", self.c)
        self.stack.pop()
        self.mode = "plot"

    def clear_all(self):
        """Everything forgotten, as new from the factory; the pictures on the card stay."""
        for n in range(self.look.places):
            self._path(f"place-{n}").unlink(missing_ok=True)
        self._path("state").unlink(missing_ok=True)
        self._write("config", new_config())
        self.on()
        self._load(None, None)

    # ---- what may change
    def changed(self):
        """Something on the screen is different: a new picture. What has to survive the switch is written down."""
        if self.power and self.c["remember"]:
            now = {k: self.p[k] for k in ("f0", "f1", "points", "var", "middle")} | {"lever": self.lever}
            if now != self._read("state", {}):
                self._write("state", now)
        self.shown = plot.picture(self)
        self.told()

    def set(self, **what):
        self.p.update(what)
        self.work()

    def setup(self, **what):
        self.c.update(what)
        if "comma" not in what:
            self.work()

    def switch(self, words, name):
        return menus.Key(words, lambda: self.setup(**{name: not self.c[name]}), menus.tick(self.c[name]))

    @property
    def point(self):
        return "," if self.c["comma"] else "."

    def si(self, v, places=3):
        return say.si(v, places, point=self.point)

    def now(self):
        """The unit's clock: the PC's, and what was set on it."""
        return time.localtime(time.time() + self.c["clock"])

    def set_clock(self, date=None, clock=None):
        t, typed = list(self.now()), (date or clock or "").ljust(6, "0")[:6]
        two = [int(typed[n:n + 2]) if typed[n:n + 2].isdigit() else 0 for n in (0, 2, 4)]
        if date is not None:
            t[0], t[1], t[2] = 2000 + two[0], max(1, min(12, two[1])), max(1, two[2])
            t[2] = min(t[2], [31, 29 if t[0] % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][t[1] - 1])
        else:
            t[3], t[4], t[5] = min(23, two[0]), min(59, two[1]), min(59, two[2])
        t[8] = -1
        self.c["clock"] = time.mktime(tuple(t)) - time.time()

    # ---- the span
    def grid(self):
        return np.round(np.linspace(self.p["f0"], self.p["f1"], self.p["points"]))

    def step(self):
        return (self.p["f1"] - self.p["f0"]) / (self.p["points"] - 1)

    def span_changed(self):
        """New frequencies: markers stay at theirs, the running sweep is thrown away, the old curve stands until the new one is there."""
        old, self.f = len(self.f), self.grid()
        n = self.p["points"]
        if old != n and old:
            where = np.linspace(0, old - 1, n)
            self.s11, self.s21 = (np.interp(where, np.arange(old), s.real) + 1j * np.interp(where, np.arange(old), s.imag) for s in (self.s11, self.s21))
            self.stored = None if self.stored is not None and len(self.stored[0]) != n else self.stored
        elif not old:
            self.s11, self.s21 = np.ones(n, complex), np.full(n, 1e-5, complex)
        self.r11 = self.r21 = None
        low, high = self.p["f0"], self.p["f1"]
        for m in self.p["markers"]:
            if m["f"]:
                m["at"] = 0 if m["f"] <= low else n - 1 if m["f"] >= high else int(round((m["f"] - low) / (high - low) * (n - 1)))
            m["at"] = min(max(int(m["at"]), 0), n - 1)
            m["f"] = int(self.f[m["at"]])
        self.done, self.wanted = 0.0, self.wanted + 1

    def set_points(self, n):
        self.p["points"] = max(21, min(self.look.most, int(n)))
        self.span_changed()

    def set_freq(self, what, f):
        """START, STOP, CENTER, SPAN, CW, STEP or VAR, in hertz, held within what can be typed in."""
        p = self.p
        f = int(f)
        if what not in ("span", "step", "var"):
            f = max(f, LOWEST)
        if what == "step":
            f = f * (p["points"] - 1)
            what = "span" if p["middle"] else "stop"
            f += p["f0"] if what == "stop" else 0
        f = min(max(f, 0), HIGHEST)
        middle = (p["f0"] + p["f1"]) // 2
        if what == "var":
            p["var"] = f
            return
        if what in ("start", "stop"):
            p["middle"] = False
            p["f0" if what == "start" else "f1"] = f
            if p["f0"] > p["f1"]:                # past each other: both to the one just typed
                p["f0"] = p["f1"] = f
        elif what == "cw":
            p["middle"], p["f0"], p["f1"] = True, f, f
        else:
            half = (p["f1"] - p["f0"] + 1) // 2 if what == "center" else f // 2
            if what == "center":
                middle = f
                half = min(half, middle - LOWEST, HIGHEST - middle)
            else:
                middle = max(LOWEST + half, min(HIGHEST - half, middle))
            p["middle"], p["f0"], p["f1"] = True, middle - half, middle + half
        self.span_changed()

    # ---- readings
    def took(self, r11, r21):
        """A whole sweep, uncorrected."""
        self.r11, self.r21, self.loaded = np.asarray(r11, complex), np.asarray(r21, complex), False
        self.work()

    def work(self):
        """What is shown, out of the last sweep: corrected, turned by E-DELAY, smoothed, seen over time."""
        if self.r11 is None or len(self.r11) != self.p["points"]:
            return
        s11, s21 = self.cal.correct(self.f, self.r11, self.r21, self.p["enhanced"])
        s11 = s11 * np.exp(2j * np.pi * self.f * self.p["edelay"][0])
        s21 = s21 * np.exp(2j * np.pi * self.f * self.p["edelay"][1]) * 10 ** (self.p["s21off"] / 20)
        if self.c["smooth"]:
            s11, s21 = self._smoothed(s11), self._smoothed(s21)
        if self.p["time"]:
            s11, s21 = self._over_time(s11), self._over_time(s21)
        self.s11, self.s21 = s11, s21
        if self.p["track"]:
            self.search()

    def _smoothed(self, s):
        """Every point the mean of itself and its neighbours, again and again. Geom: the cube root of the three multiplied, which leaves single wild points out."""
        def mean(v):
            a, b, c = v[:-2], v[1:-1], v[2:]
            if self.c["arith"]:
                return (a + 2 * b + c) / 4
            return np.cbrt(np.abs(a * b * c)) * np.where(a + b + c < 0, -1, 1)
        for _ in range(2 ** (self.c["smooth"] - 1)):
            s = np.concatenate([s[:1], mean(s.real) + 1j * mean(s.imag), s[-1:]])
        return s

    def _over_time(self, s):
        """The echoes one after another, by an inverse Fourier sum. Low pass: the span taken as if it went on below nothing, mirrored."""
        n, size, low = len(s), self.look.fft, self.p["func"] != "bandpass"
        beta = {"MINIMUM": 0, "NORMAL": 6, "MAXIMUM": 13}[self.p["window"]]
        whole = 2 * n if low else n
        k = np.arange(n) + (n if low else 0)
        shape = np.i0(2 * beta * np.sqrt(k * (whole - 1 - k)) / (whole - 1))
        row = np.zeros(size, complex)
        row[:n] = s * shape
        if low:
            row[-(n - 1):] = np.conj(row[1:n][::-1])
        out = np.fft.ifft(row) * size
        if low:
            out = out.real
        if self.p["func"] == "step":
            return np.cumsum(out)[:n] / (size * np.i0(2 * beta * 0.5)) + 0j
        return out[:n] / (shape.sum() * (2 if low else 1)) + 0j

    def seconds(self, i):
        """The time view's place, in seconds there and back."""
        span = self.p["f1"] - self.p["f0"]
        return i * (self.p["points"] - 1) / (self.look.fft * span) if span else 0.0

    def metres(self, i):
        return self.p["vf"] / 100 * 299792458 / 2 * self.seconds(i)

    def time_view(self):
        self.p["time"], self.lever = not self.p["time"], "marker"
        self.work()

    # ---- calibration
    def cal_fits(self):
        return self.cal.fits(self.p["f0"], self.p["f1"], self.p["points"])

    def back_to_calibrated(self):
        if not self.cal_fits() and self.cal.points:
            self.p.update(f0=self.cal.low, f1=self.cal.high, points=self.cal.points, power=self.cal.power)
            self.span_changed()

    def cal_reset(self):
        self.cal, self.place = cal.Cal(), None
        self.work()

    def cal_apply(self):
        if self.cal.terms:
            self.cal.apply = not self.cal.apply
        self.work()

    def collect(self, part):
        """OPEN, SHORT, LOAD, ISOLN, THRU: the next sweep is that standard's."""
        self.collecting, self.done = part, 0.0
        self.wanted += 1

    def collected(self, r11, r21):
        """That sweep is there. Another span than the last calibration's: that one is wiped first."""
        part, self.collecting = self.collecting, None
        if not self.cal_fits() or self.cal.kind == "bench":
            self.cal = cal.Cal(self.p["f0"], self.p["f1"], self.p["points"], self.p["power"])
        self.cal.power = self.p["power"]
        self.cal.took(part, r21 if part in ("thru", "isoln") else r11)
        self.chosen = {"open": 1, "short": 2, "load": 3, "isoln": 4, "thru": 6}[part]               # the lever stands on the next one

    def cal_done(self, save):
        if self.cal.kind != "bench" and self.cal.points:
            self.cal.done()
            self.place = None
        self.stack.pop()
        if save:
            self.push("save")
        self.work()

    # ---- traces
    def active_trace(self):
        n = self.p["trace"]
        return None if n is None else self.p["traces"][n]

    def tap_trace(self, n):
        t = self.p["traces"][n]
        if t["on"] and n != self.p["trace"]:
            self.p["trace"] = n
            return
        t["on"] = not t["on"]
        self.p["trace"] = n if t["on"] else next((k for k, o in enumerate(self.p["traces"]) if o["on"]), None)

    def next_trace(self):
        if self.p["trace"] is not None:
            on = [k for k, t in enumerate(self.p["traces"]) if t["on"]]
            self.p["trace"] = next((k for k in on if k > self.p["trace"]), on[0])

    def format(self, kind, ch):
        t = self.active_trace()
        if not t:
            return
        if kind == "smith" and t["kind"] == "smith" and t["ch"] == ch:
            self.push("marks21" if ch else "marks11")
            return
        if t["kind"] != kind:
            t.update(kind=kind, scale=traces.KINDS[kind].scale, ref=traces.KINDS[kind].ref)
        t["ch"] = ch

    def mark_format(self, how):
        if t := self.active_trace():
            t["mark"] = how

    def other_channel(self):
        t = self.active_trace()
        if t and t["kind"] in traces.BOTH:
            t["ch"] ^= 1

    def store_trace(self):
        if self.stored is not None:
            self.stored = None
        elif self.p["trace"] is not None:
            self.stored = plot.path(self, self.p["trace"])

    def set_scale(self, v):
        if (t := self.active_trace()) and v:
            t["scale"] = v

    def set_ref(self, v):
        if t := self.active_trace():
            t["ref"] = v

    def set_edge(self, top, v):
        """The plot's top or bottom line typed in: the other one stays."""
        t = self.active_trace()
        if not t:
            return
        low, high = -t["ref"] * t["scale"], (traces.ROWS - t["ref"]) * t["scale"]
        v -= 1 if t["kind"] == "swr" else 0
        low, high = (low, v) if top else (v, high)
        if high == low:
            return
        t["scale"] = (high - low) / traces.ROWS
        t["ref"] = -low / t["scale"]

    def auto_scale(self):
        t = self.active_trace()
        if not t or t["kind"] in traces.ROUND:
            return
        v = traces.numbers(t["kind"], self.s21 if t["ch"] else self.s11, self.f)
        if not len(v) or not np.isfinite(v).all():
            return                               # something endless in it, as SWR has: nothing is changed
        low, high = float(v.min()), float(v.max())
        tall = (high - low) * 1.1 if high > low else 2.0 if low == 0 else abs(low) * 1.2
        unit = 10.0 ** np.floor(np.log10(tall))
        while tall * 2 / traces.ROWS < unit:     # a half, a quarter, an eighth of a round number, as fine as it still fits
            unit /= 2
        middle = (high + low) / 2 - (1 if t["kind"] == "swr" else 0)
        t["scale"], t["ref"] = float(unit), traces.ROWS / 2 - float(np.trunc(middle / unit + 0.5))
        self.mode = "plot"

    def set_edelay(self, v):
        t = self.active_trace()
        self.p["edelay"][t["ch"] if t else 0] = v
        self.work()

    def edelay(self):
        t = self.active_trace()
        return self.p["edelay"][t["ch"]] if t else 0.0

    def set_cable(self, v):
        self.cable_length = max(0.0, v)

    # ---- markers
    def active_marker(self):
        n = self.p["marker"]
        return None if n is None else self.p["markers"][n]

    def put_marker(self, n, i):
        m = self.p["markers"][n]
        m["at"] = min(max(int(i), 0), self.p["points"] - 1)
        m["f"] = int(self.f[m["at"]])

    def tap_marker(self, n):
        p, m = self.p, self.p["markers"][n]
        if m["on"] and n == p["marker"]:
            m["on"] = False
            n, p["marker"] = p["before"], None
        elif not m["on"]:
            m["on"] = True
        p["before"], p["marker"] = p["marker"], n
        self._check_markers()

    def _check_markers(self):
        """An active one that is off, or none before it: the next best."""
        p = self.p
        on = [k for k, m in enumerate(p["markers"]) if m["on"]]
        if p["marker"] not in on:
            p["marker"] = on[-1] if on else None
        others = [k for k in on if k != p["marker"]]
        if p["before"] not in others:
            p["before"] = others[-1] if others else None

    def markers_off(self):
        for m in self.p["markers"]:
            m["on"] = False
        self.p["marker"] = self.p["before"] = None

    def search_other(self):
        self.c["search_min"] = not self.c["search_min"]
        self.search()

    def search(self):
        """The active marker onto the highest or lowest place of the active trace, as drawn."""
        if self.p["trace"] is None or self.p["marker"] is None:
            return
        y = plot.path(self, self.p["trace"])[1]
        self.put_marker(self.p["marker"], np.argmax(y) if self.c["search_min"] else np.argmin(y))   # the screen's rows count from the top

    def search_side(self, way):
        """The next hill (or dip) to one side: down from this one first, then up again as far as it goes."""
        self.p["track"] = False
        m = self.active_marker()
        if m is None or self.p["trace"] is None:
            return
        y = plot.path(self, self.p["trace"])[1]
        y = -y if self.c["search_min"] else y                                                    # now the smaller number is what is looked for
        i, last, found = m["at"] + way, y[m["at"]], None
        while 0 <= i < len(y) and y[i] >= last:
            last, i = y[i], i + way
        while 0 <= i < len(y) and y[i] <= last:
            last, found, i = y[i], i, i + way
        if found is not None:
            self.put_marker(self.p["marker"], found)

    def from_marker(self, what):
        m, p = self.active_marker(), self.p
        if not m:
            return
        if what == "SPAN":
            other = p["markers"][p["before"]] if p["before"] is not None else None
            if other:
                a, b = sorted((m["f"], other["f"]))
                self.set_freq("start", a)
                self.set_freq("stop", b)
            else:
                self.set_freq("span", abs((p["f0"] + p["f1"]) // 2 - m["f"]) * 2)
        elif what == "E-DELAY":
            if t := self.active_trace():
                late = float(traces.numbers("delay", self.s21 if t["ch"] else self.s11, self.f)[m["at"]])
                self.set_edelay(p["edelay"][t["ch"]] + (late if np.isfinite(late) else 0.0))
        else:
            self.set_freq(what.lower(), m["f"])
        self.mode = "plot"

    # ---- menus and screens
    def push(self, name):
        if len(self.stack) < 5:
            self.stack.append(name)
        else:
            self.stack[-1] = name
        self.chosen = min(self.chosen, len(menus.keys(self)) - 1)

    def back(self):
        if len(self.stack) > 1:
            self.stack.pop()
        self.chosen = min(self.chosen, len(menus.keys(self)) - 1)

    def pause(self, stop):
        self.sweeping = not stop
        self.wanted += 1

    def keypad(self, name):
        self.mode, self.asking, self.typed, self.chosen = "keypad", name, "", -1

    def browse(self, ending):
        self.mode, self.chosen = "browser", -1
        self.files.open(self.home / "sd", ending)

    def show(self, what):
        self.mode, self.drawing, self.chosen = what, [], -1

    def tell(self, head, words):
        self.box = (head, words, time.monotonic() + BOX)

    # ---- the card
    def save_file(self, ending):
        if self.c["auto_name"]:
            self.write_file(ending, time.strftime("VNA_%y%m%d_%H%M%S", self.now()))
        else:
            self.keypad(f"name_{ending}")

    def write_file(self, ending, name):
        self.mode = "plot"
        safe = "".join(c for c in name if c.isalnum() or c in "_-")[:60] or "VNA"
        try:
            card.write(self, self.home / "sd" / f"{safe}.{ending}", ending)
            self.tell("SD CARD SAVE", f"{safe}.{ending}")
        except OSError as e:
            print("not written:", e, flush=True)
            self.tell("SD CARD SAVE", "  Fail write  ")

    def open_file(self, path, ending):
        """A file of the card shown or taken over; what is wrong with it is told."""
        if ending == "cmd":
            from . import shell
            self.mode = "plot"
            for line in path.read_text(errors="replace").splitlines()[:500]:
                shell.run(self, line)
            return
        try:
            self.mode = "picture" if ending in ("bmp", "tif") else "plot"
            card.load(self, path, ending)
        except (OSError, ValueError, IndexError) as e:
            print("not taken:", path.name, e, flush=True)
            self.mode = "plot"
            self.tell("Format err", path.name)

    # ---- a finger on the screen, the lever at its edge
    def touch(self, x, y, how):
        with self.lock:
            if not self.power or self.collecting:
                return
            if self.c["flip"]:
                x, y = self.look.wide - 1 - x, self.look.high - 1 - y
            if how == "down":
                self.box = None
                self.held = getattr(self, f"_down_{self.mode}", self._down_plot)(x, y)
            elif self.held and how == "move":
                if len(self.held) > 1:
                    self.held[1](x, y)
            elif self.held and how == "up":
                held, self.held = self.held, None
                if held[0]:
                    held[0]()
            self.changed()

    def _down_plot(self, x, y):
        """-> (what happens when it is let go, and while it slides)."""
        look, p = self.look, self.p
        near, best = look.pick ** 2, None
        for t, trace in enumerate(p["traces"]):
            if trace["on"]:
                xs, ys = plot.path(self, t)
                for n, m in enumerate(p["markers"]):
                    far = (xs[m["at"]] + look.left - x) ** 2 + (ys[m["at"]] - y) ** 2
                    if m["on"] and far < near:
                        near, best = far, (t, n)
        if best:
            t, n = best
            if p["marker"] != n:
                p["before"], p["marker"] = p["marker"], n
            p["track"], p["trace"], self.lever = False, t, "marker"
            return None, self._slide
        first, second, middle = look.freq_x
        if y >= look.plot_h and middle <= x <= second:
            return (lambda: self.save_file("tif" if self.c["tiff"] else "bmp"),)
        moves = None
        if y > look.plot_h and not p["time"]:
            moves = "f0" if x < second else "f1"
        elif y < 30:
            moves = "edelay" if x < look.wide / 2 and self.edelay() else "marker"
        if moves:
            return (lambda: self._lever_moves(moves),)
        trace = self.active_trace()
        if trace and trace["kind"] != "smith" and look.left - 5 <= x <= look.left + 15 and y <= look.plot_h + 1:
            zone, rows = min(3, y * 4 // look.plot_h), traces.ROWS
            if zone in (0, 3):
                trace["ref"] += 0.5 if zone == 0 else -0.5
            else:                                # the middle row stays where it is
                times = 2.0 if zone == 1 else 0.5
                trace["scale"], trace["ref"] = trace["scale"] * times, (trace["ref"] - rows / 2) / times + rows / 2
            return (None,)
        return (self._open_menu,)

    def _slide(self, x, y):
        xs, ys = plot.path(self, self.p["trace"])
        far = (xs + self.look.left - x) ** 2 + (ys - y) ** 2
        i = int(np.argmin(far))
        if far[i] < self.look.pick ** 2:
            self.put_marker(self.p["marker"], i)

    def _lever_moves(self, what):
        if self.lever != what:
            self.lever = what
        elif what != "marker":
            self.keypad({"f0": "center" if self.p["middle"] else "start", "f1": "span" if self.p["middle"] else "stop", "edelay": "edelay"}[what])

    def _open_menu(self):
        self.mode = "menu"
        self.chosen = min(self.chosen, len(menus.keys(self)) - 1)

    def _down_menu(self, x, y):
        keys = menus.keys(self)
        n = (y - 1) // plot.menu_row(self, len(keys))
        if x > self.look.wide - self.look.menu_w and 0 <= n < len(keys):
            self.chosen = n

            def go():
                self.chosen = -1
                keys[n].do()
            return (go,)

        def close():
            self.mode = "plot"
        return (close,)

    def _down_keypad(self, x, y):
        words, kind, _ = menus.PADS[self.asking]
        cell = plot.pad_cells(self, kind)
        for n, (c, r, what) in enumerate(menus.pad(kind)):
            left, top, w, h = cell(c, r)
            if what and left <= x < left + w and top <= y < top + h:
                self.chosen = n

                def go():
                    self.chosen = -1
                    self.type(what)
                return (go,)
        return None

    def type(self, what):
        """One key of the keypad."""
        words, kind, do = menus.PADS[self.asking]
        done = False
        if kind == "text":
            if what in "⏎←" and not self.typed:
                self.mode = "plot"
                return
            if what == "⏎":
                done = True
            elif what == "←":
                self.typed = self.typed[:-1]
            elif len(self.typed) < 20:
                self.typed += what
        elif what in ("k", "M", "G", "x1", "ENTER", "%", "m", "u", "n", "p"):
            if not self.typed:
                self.mode = "plot"
                return
            if what in "kMG":
                self.typed = str(say.shifted(self.typed, what))
            elif what in "munp":
                self.typed += what
            done = True
        elif what == "BS":
            if not self.typed:
                self.mode = "plot"
                return
            self.typed = self.typed[:-1]
        elif what == "-":
            self.typed = self.typed[1:] if self.typed.startswith("-") else "-" + self.typed
        elif len(self.typed) < (6 if self.asking in ("date", "clock") else 12) and not (what == "." and ("." in self.typed or self.asking in ("date", "clock"))):
            self.typed += what
        if done:
            self.mode = "plot"
            do(self, self.typed)

    def _down_browser(self, x, y):
        n = plot.browser_at(self, x, y)
        if n is None:
            return None
        self.chosen = n

        def go():
            self.chosen = -1
            self.files.press(self, n)
        return (go,)

    def _down_picture(self, x, y):
        return (lambda: self.files.turn(self, 0 if x < self.look.wide / 3 else 1 if x > self.look.wide * 2 / 3 else None),)

    def _down_version(self, x, y):
        return (lambda: self.show("plot"),)

    def _down_dfu(self, x, y):
        return None

    def _down_bright(self, x, y):
        return None

    def _down_touchcal(self, x, y):
        """Two crosses to tap; a mouse is always true, so nothing is reckoned from them."""
        def next_one():
            self.drawing.append((x, y))
            if len(self.drawing) == 2:
                self.show("plot")
        return (next_one,)

    def _down_touchtest(self, x, y):
        self.drawing = self.drawing[-400:] + [[(x, y)]]
        return None, lambda a, b: self.drawing[-1].append((a, b)) if len(self.drawing[-1]) < 2000 else None

    def turn(self, way, again=0):
        """The lever: 'left', 'right' or 'press'; again: how often it has come already while it is held."""
        with self.lock:
            if not self.power or self.collecting or way not in ("left", "right", "press"):
                return
            self.box = None
            getattr(self, f"_turn_{self.mode}", self._turn_other)(1 if way == "right" else -1 if way == "left" else 0, again)
            self.changed()

    def _turn_other(self, way, again):
        if way == 0 and self.mode != "dfu":
            self.mode = "plot"

    def _turn_plot(self, way, again):
        if way == 0:
            self._open_menu()
        elif self.lever == "marker":
            m = self.active_marker()
            if m:
                self.put_marker(self.p["marker"], m["at"] + way * ((8 + again) >> 3))
        elif again:
            return                               # frequencies and E-DELAY go one step a push
        elif self.lever == "edelay":
            v, each = self.edelay(), self.p["var_delay"]
            self.set_edelay(v + way * each if each else v * (1 + way * (0.2 if v > 0 else -0.2)))
        else:
            self._lever_freq(way)

    def _lever_freq(self, way):
        p = self.p
        span = p["f1"] - p["f0"]
        what = {("f0", False): "start", ("f1", False): "stop", ("f0", True): "center", ("f1", True): "span"}[self.lever, p["middle"]]
        f = {"start": p["f0"], "stop": p["f1"], "center": (p["f0"] + p["f1"]) // 2, "span": span}[what]
        if what == "span" and not p["var"]:
            f = rounded(f * 4 + 1) if way > 0 else rounded(f - 1)
        else:
            f += way * (p["var"] or rounded(span / 4))
        if LOWEST <= f <= HIGHEST:
            self.set_freq(what, f)

    def _turn_menu(self, way, again):
        keys = menus.keys(self)
        if way == 0:
            if 0 <= self.chosen < len(keys):
                keys[self.chosen].do()
            else:
                self.mode = "plot"
            return
        self.chosen += way
        if not 0 <= self.chosen < len(keys):
            self.mode, self.chosen = "plot", -1

    def _turn_keypad(self, way, again):
        keys = menus.pad(menus.PADS[self.asking][1])
        if way == 0:
            if self.chosen >= 0:
                self.type(keys[self.chosen][2])
            return
        while True:
            self.chosen = (self.chosen + way) % len(keys) if self.chosen >= 0 else (0 if way > 0 else len(keys) - 1)
            if keys[self.chosen][2]:
                return

    def _turn_browser(self, way, again):
        if way == 0:
            if self.chosen >= 0:
                self.files.press(self, self.chosen)
            return
        most = 4 + len(self.files.page_files(self.look))
        self.chosen = (self.chosen + way) % most if self.chosen >= 0 else (0 if way > 0 else most - 1)

    def _turn_picture(self, way, again):
        self.files.turn(self, None if way == 0 else 1 if way > 0 else 0)

    def _turn_bright(self, way, again):
        if way == 0:
            self.mode = "plot"
        self.c["bright"] = max(0, min(100, self.c["bright"] + 5 * way))

    def tick(self):
        """Once in a while: a message that has stood long enough goes; the clock on the VERSION screen moves."""
        with self.lock:
            if self.box and time.monotonic() > self.box[2]:
                self.box = None
                self.changed()
            elif self.power and self.mode == "version":
                self.changed()

    def copy_props(self):
        return copy.deepcopy(self.p)


def rounded(v):
    """The round number (1, 2 or 5 and noughts) below: 6791 -> 5000."""
    v = int(v)
    ten = 1
    while ten * 10 < v:
        ten *= 10
    return ten if ten * 2 > v else ten * 2 if ten * 5 > v else ten * 5
