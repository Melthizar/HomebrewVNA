"""The look-alike at work: sweeps with the bench's Pico as long as somebody watches, gives the readings to the unit, and hands its pictures to the page.

It asks the bench (bench_app.py) for the Pico, one sweep after another, and steps back whenever the bench has another job. A real Pico sends while it sweeps: so it stops
by itself 3 minutes after the last tap, and at once when nobody looks at the page.

Code written by Anthropic's Claude Opus.
"""
import json
import threading
import time

import numpy as np

from . import shell
from .screen import COLOURS, LOOKS
from .unit import Unit

LOW, HIGH = 1e6, 54e6                            # the Pico's own span
LOOKS_FOR = {4000: 1, 2000: 1, 1000: 1, 333: 2, 100: 4, 30: 10}                            # how often a tone is looked at, for the unit's bandwidth
LONGEST = 180                                    # seconds after the last tap
WATCHED = 4.0                                    # seconds without a page that asks: nobody looks
STILL = ("touchcal", "touchtest", "dfu", "version", "bright", "picture")                   # screens on which the real one does not sweep either


class Behind:
    """What the unit may know of the bench."""
    def __init__(self, bench):
        self.bench = bench

    def ready(self):
        return len(self.bench.grid) > 1

    def about(self):
        return self.bench.vitals or {}

    def turned(self, m):
        """The Pico's number (how much of the tone is left between the wires) as a rough reflection, by the two 1K and, when it is there, the 9:1 balun: what a real
        unit shows without calibration."""
        k = 50 * (9 if self.balun() else 1) / 2070
        with np.errstate(all="ignore"):
            return (m - k * (2 - m)) / (m + k * (2 - m))

    def balun(self):
        """The bench's known resistor looks nine times its size through the balun."""
        import sums
        with self.bench.lock:
            o, s, k = (self.bench.steps.get(x, {}) for x in ("open", "short", "known"))
            seen = [abs(sums.size_by_legs(o[f], s[f], k[f])) for f in o.keys() & s.keys() & k.keys() if 1.5e6 < f < 6e6]
            return not seen or float(np.median(seen)) > 3 * self.bench.set_ohm

    def raw(self, f, reflection):
        """What the unit reads, uncorrected, with a known reflection on the plug: the bench's table the other way round. Without a table: the reflection itself."""
        f = np.asarray(f, float)
        g = np.broadcast_to(np.asarray(reflection, complex), f.shape)
        with self.bench.lock:
            grid, table = self.bench.grid, self.bench.table
        if len(grid) < 2:
            return g.copy()
        a, b, c = (np.interp(f, grid, table[:, k].real) + 1j * np.interp(f, grid, table[:, k].imag) for k in range(3))
        return self.turned((a + g * b) / (1 - g * c))


class Nano:
    def __init__(self, bench, home):
        self.bench, self.home, self.behind = bench, home, Behind(bench)
        home.mkdir(parents=True, exist_ok=True)
        self.cv, self.n, self.making = threading.Condition(), 1, threading.Lock()
        self.looked, self.touched = 0.0, time.monotonic()
        self.units, self.plans, self.rng = {}, {}, np.random.default_rng()
        self.model = "H4"
        try:
            kept = json.loads((home / "which.json").read_text(encoding="utf-8"))
            self.model = kept if kept in LOOKS else "H4"
        except (OSError, ValueError):
            pass
        self.closed, self.had_table = False, self.behind.ready()
        threading.Thread(target=self._live, daemon=True).start()

    @property
    def unit(self):
        model = self.model                       # once: another thread may switch it meanwhile
        with self.making:
            fresh = model not in self.units
            if fresh:
                self.units[model] = Unit(model, self.home / model, self.behind, self._new_picture)
            u = self.units[model]
        if fresh:
            u.changed()
        return u

    def _new_picture(self):
        with self.cv:
            self.n += 1
            self.cv.notify_all()

    # ---- what the page and Claude ask
    def screen(self, seen, longest=5.0):
        """The picture, as soon as it is another than the one seen: (its number, its dots); None when nothing changed for a while."""
        self.looked = time.monotonic()
        self.unit                                # made on the first look
        with self.cv:
            if not self.cv.wait_for(lambda: self.n != seen or self.closed, longest):
                return None
            return self.n, self.unit.shown

    def state(self):
        u = self.unit
        return {"model": self.model, "n": self.n, "on": u.power, "sweeping": u.sweeping, "bright": u.c["bright"] if u.look.dims else 100, "span": [u.p["f0"], u.p["f1"]],
                "past": u.p["f0"] < LOW or u.p["f1"] > HIGH, "mode": u.mode, "collecting": u.collecting, "ready": self.behind.ready()}

    def do(self, what, ask):
        """An order -> an answer. What is not one raises ValueError."""
        u = self.unit
        self.touched = time.monotonic()
        if what == "touch":
            x, y = int(ask["x"]), int(ask["y"])
            if ask.get("how") not in ("down", "move", "up"):
                raise ValueError("down, move or up")
            u.touch(max(0, min(u.look.wide - 1, x)), max(0, min(u.look.high - 1, y)), ask["how"])
        elif what == "lever":
            if ask.get("way") not in ("left", "right", "press"):
                raise ValueError("left, right or press")
            u.turn(ask["way"], max(0, min(400, int(ask.get("again", 0)))))
        elif what == "power":
            u.switch_power()
        elif what == "model":
            if ask.get("model") not in LOOKS:
                raise ValueError("H or H4")
            u.wanted += 1
            self.model = ask["model"]
            (self.home / "which.json").write_text(json.dumps(self.model), encoding="utf-8")
            self.unit.changed()
        elif what == "command":
            with u.lock:
                if not u.power:
                    raise ValueError("it is switched off")
                said = shell.run(u, str(ask.get("line", ""))[:200])
                u.changed()
            return {"ok": True, "said": said}
        else:
            raise ValueError("no such order")
        return {"ok": True}

    # ---- sweeping
    def _live(self):
        while not self.closed:
            try:
                u = self.unit
                u.tick()
                if self.behind.ready() and not self.had_table and u.place is None and not u.cal.points:
                    with u.lock:                 # the bench's table came after the unit was switched on: its first place is there now
                        u.on()
                        u.changed()
                self.had_table = self.behind.ready()
                if not self._may(u):
                    time.sleep(0.05)
                    continue
                if not self.bench.pretends() and u.sweeping and not u.collecting and time.monotonic() - self.touched > LONGEST:
                    with u.lock:
                        u.pause(True)
                        u.tell("PAUSED", f"{LONGEST // 60} minutes without a tap")
                        u.changed()
                    continue
                self._one(u)
                time.sleep(0.02)
            except Exception as e:               # whatever it was: told, and the unit goes on
                print("the look-alike:", type(e).__name__, e, flush=True)
                time.sleep(1)

    def _may(self, u):
        watched = time.monotonic() - self.looked < WATCHED
        return self.bench.face == "nano" and self.bench.pico and u.power and (u.collecting or u.sweeping and watched and u.mode not in STILL)

    def _one(self, u):
        """One sweep as a job of the bench's; waits for its end, also when the bench threw it away because the Pico was gone."""
        begun, ended, before = threading.Event(), threading.Event(), self.bench.jobs_done

        def job():
            begun.set()
            try:
                self._sweep(u)
            finally:
                ended.set()
        self.bench.jobs.put(job)
        while not ended.wait(0.2):
            if not begun.is_set() and self.bench.jobs.empty() and self.bench.jobs_done > before:
                return

    def _plan(self, f):
        """The tones for a row of points, nothing outside the Pico's span; kept, for it takes a moment."""
        key = (f[0], f[-1], len(f), self.bench.simple(), self.bench.whose, *self.bench.set_at.values())
        if key not in self.plans:
            inside = f[(f >= LOW) & (f <= HIGH)]
            if len(self.plans) > 40:
                self.plans.clear()
            self.plans[key] = self.bench.plan(inside) if len(inside) else []
        return self.plans[key]

    def _sweep(self, u):
        with u.lock:
            token, f, part, bw = u.wanted, u.grid(), u.collecting, u.c["bw"]
        plan, care, got, began = self._plan(f), LOOKS_FOR[min(bw, 100) if part else bw], [], time.monotonic()
        still = f[0] == f[-1]                    # CW: the same tone again and again, one point after another
        parts = [plan[:1]] * len(f) if still and plan else [plan[k:k + 12] for k in range(0, len(plan), 12)]
        shown = began
        for k, some in enumerate(parts):
            if u.wanted != token or not u.power or self.bench.face != "nano" or self.closed or (not part and (not self.bench.jobs.empty() or not u.sweeping)):
                u.done = 0.0
                return
            got += [(t, m) for t, m, _ in self.bench.device.rows(some, care)]
            now = time.monotonic()
            if (now - began > 0.8 or part or bw <= 100) and now - shown > 0.15:           # the thin line along the top, when it takes a while
                with u.lock:
                    u.done, shown = (k + 1) / len(parts), now
                    u.changed()
        if time.monotonic() - self.bench.asked > 5:
            self.bench._ask_how_it_is()
        r11 = self._row(f, got, still)
        r21 = 10 ** (-85 / 20) * (self.rng.standard_normal(len(f)) + 1j * self.rng.standard_normal(len(f))) / np.sqrt(2)                  # the second plug: nothing there
        with u.lock:
            u.done = 0.0
            if u.wanted == token and len(f) == u.p["points"]:
                u.collected(r11, r21) if part and u.collecting == part else u.took(r11, r21) if not part else None
            u.changed()

    def _row(self, f, got, still):
        """The readings, uncorrected, at the unit's own points: straight lines between the tones that were made. Outside the Pico's span: as with nothing on the plug."""
        open_ = self.behind.raw(f, 1.0)
        out = open_ + 3e-4 * (self.rng.standard_normal(len(f)) + 1j * self.rng.standard_normal(len(f)))
        if not got:
            return out
        tone = np.array([t for t, _ in got])
        if self.behind.ready():                  # by the bench's table, which knows how each tone was made, and back to what this unit would read there
            back = np.array([g if (g := self.bench.plug(t, m)) is not None else 1.0 for t, m in got], complex)
            m = back if not still else self.behind.raw(tone, back)
        else:
            back, m = None, self.behind.turned(np.array([m for _, m in got]))
        if still:
            return m[:len(f)] if len(m) >= len(f) else np.resize(m, len(f))
        order = np.argsort(tone)
        inside = (f >= LOW) & (f <= HIGH)
        lines = np.interp(f[inside], tone[order], m.real[order]) + 1j * np.interp(f[inside], tone[order], m.imag[order])
        out[inside] = lines if back is None else self.behind.raw(f[inside], lines)
        return out

    def close(self):
        self.closed = True
        with self.cv:
            self.cv.notify_all()


def palette():
    return [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in COLOURS.values()]
