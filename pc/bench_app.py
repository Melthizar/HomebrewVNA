#!/usr/bin/env python3
"""The antenna bench on the PC: runs a Pico, does the sums, keeps the runs, and serves the page that shows them.

    python pc/bench_app.py              http://127.0.0.1:8861/, with the Pico on the USB cable, or else on the Wi-Fi
    python pc/bench_app.py --air        never the cable, only the Pico on the Wi-Fi (wifi_setup.py gives it that)
    python pc/bench_app.py --pretend    a made-up Pico, balun and antennas: for trying the page (port 8862, its own folder);
                                                       a number after it: another port, to try two at once
    ... --open                                         the page opened in the browser as well

Only this PC can reach it, and a phone that was let in, while the door for it is open (door.py; POST /api/phone {"do": "open" | "close" | "forget"}). One thread talks to the Pico, one job after another; the page asks how it stands a few times a second.

  GET  /api/state?seen=<n>     how it stands; only {"n": n} when nothing changed since n
  POST /api/set     {"what": "open" | "short" | "known" | "more", "ohm": 50}       one step of the setting: a sweep over the whole span; more: a further known resistor, the table gets truer
  POST /api/wire    {"inches": 3} or {"learn": true}                      extra wire between the plug and the antenna, taken out by a sum; learn: from the resistor that is on
  POST /api/job     {"do": "open" | "fill" | "go" | "stop" | "chart", ...}   the jobs' face (jobs.py)
  POST /api/sweep   {"from": MHz, "to": MHz, "points": n, "again": true, "careful": true, "proof": true}  measures what hangs on the plug, once or till stopped; careful: every tone
                                                                          four times
  POST /api/target  {"mhz": 27.185} or {"mhz": null}                        the frequency the antenna is for: judged there, and which way to cut
  POST /api/stop    {}
  POST /api/ohm     {"ohm": 330}                                           the known resistor was another size than was said: nothing is measured again
  POST /api/save    {"name": "...", "note": "..."}                        keeps the sweep that is shown
  POST /api/show    {"id": "...", "on": true}                             lays a kept run over the live one
  POST /api/rename  {"id": "...", "name": "..."}
  GET  /api/s1p?id=<id>        a kept run as the file other antenna programs read
  GET  /api/run?id=<id>        the same as the page's own rows
  POST /api/pretend {"on_the_plug": "open" | "short" | "50" | "100" | "dipole" | "loop"}     only with --pretend
  POST /api/face    {"face": "bench" | "nano" | "jobs"}                   which of its faces the bench shows: its own, a NanoVNA's look-alike (nano/), one job at a time
  GET  /api/nano/screen?seen=<n>   the look-alike's picture, one byte a dot, as soon as it is another than n (head: X-N, X-W, X-H); 204 when nothing changed for 5 s
  GET  /api/nano/colours           what the bytes mean
  POST /api/nano/touch {"x": 0, "y": 0, "how": "down" | "move" | "up"} · /api/nano/lever {"way": "left" | "right" | "press", "again": 0} · /api/nano/power {} · /api/nano/model {"model": "H" | "H4"}
  POST /api/nano/command {"line": "sweep 7000000 7300000"}         the real one's plain words -> {"said": "..."}

The table (the three steps of the setting) belongs to one Pico and its wires: it is kept on the PC under the Pico's number, data/bench/settings/, and on the
Pico itself as setting.json. When a Pico comes on, the newer of the two is taken, and the other one brought up to it.

Code written by Anthropic's Claude Opus.
"""
import json
import pathlib
import queue
import re
import shutil
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import door
import reader
import sums
import tones
from jobs import Jobs
from nano.run import Nano, palette

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SPAN = (1e6, 54e6)                               # what the setting covers; above it is television (tones.py, KEPT_OUT)
LONGEST_NONSTOP = 180                            # seconds: then it stops by itself, so that it never sends on and on into an antenna
SPACING = 0.25e6                                 # and how fine: between two set tones the sums go straight (sums.between); below 4 MHz, where the balun's own
                                                 # coil bends them, two and a half times as fine
INCH = 20e-9                                     # henries an inch of wire makes
MOST_MORE = 3                                    # further known resistors: each makes the table on the Pico 6 KB longer
UNSURE = 0.02                                    # how far off a reflection may be when no proof was made: the middle of several proofs
CARE = 5                                         # looks at each tone of the setting: every reading after it leans on these three
STEPS = ("open", "short", "known")
FACES = ("bench", "nano", "jobs")
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2"}


class NoProgram(RuntimeError):
    """A Pico is there, but the measuring program is not on it."""


class OnTheCable(reader.Quick):
    """The real Pico, over USB. saved: where the programs of a Pico go before ours takes their place."""
    PROGRAM = 4                                                              # the oldest pico/bench.py's VERSION that this program talks to
    NEWEST = 6                                                               # the one beside it: goes onto a Pico with an older one on a press only (newest())
    LISTEN = 1 << 16 | 125 << 6 | 6 << 3 | 2                                  # the clock while it listens: its usual 125 MHz

    def __init__(self, saved=None):
        self.pico, self.at_the_end, self.saved = None, {}, saved

    def _open(self):
        from pico_link import Pico
        if self.pico is None:
            pico = Pico()
            pico.__enter__()
            self.pico = pico

    def vitals(self):
        """How the Pico is, when it answers; opens the cable the first time."""
        self._open()
        try:
            told = json.loads(self.pico.run("import bench, json\nprint(json.dumps(bench.vitals()))", 8))
            if told["program"] < self.PROGRAM:
                from pico_link import FILES
                for name in FILES:
                    self.pico.put(name, (ROOT / "pico" / name).read_bytes())
                self.pico.serial.write(b"import machine\nmachine.reset()\n\x04")
                time.sleep(0.5)
                raise RuntimeError("a newer measuring program was put on the Pico: it starts again")
            self.program = told["program"]
            return told
        except json.JSONDecodeError as e:
            raise RuntimeError("the Pico gave an answer that makes no sense") from e
        except RuntimeError as e:
            if "ImportError" in str(e) or "no attribute" in str(e):
                raise NoProgram("this Pico has no measuring program yet: press NEW PROGRAM") from e
            raise

    def newest(self):
        """The program that lies beside this one onto the Pico. The old one is read off it first; when the new one does not answer and measure at once, the old one is put back."""
        import ast

        from pico_link import FILES
        self._open()
        there = self.pico.run("import os\nprint(os.listdir('/'))", 5)
        was = {n: ast.literal_eval(self.pico.run(f"print(open({n!r},'rb').read())", 30).strip()) if repr(n) in there else None for n in FILES}
        if self.saved and any(was.values()):                                      # somebody's own program may be among them
            place = self.saved / time.strftime("%Y%m%d-%H%M%S")
            place.mkdir(parents=True, exist_ok=True)
            for n, data in was.items():
                if data is not None:
                    (place / n).write_bytes(data)
        try:
            for n in was:
                data = (ROOT / "pico" / n).read_bytes()
                if self.pico.put(n, data) != len(data):
                    raise RuntimeError(f"{n} did not get onto it whole")
            told = json.loads(self.pico.run("import sys\nsys.modules.pop('bench',None)\nsys.modules.pop('adder',None)\nimport bench,json\nprint(json.dumps(bench.vitals()))", 10))
            looks = self.pico.run(f"import bench\nbench.tell([({self.LISTEN},16,101),({self.LISTEN},0,101)],64)", 10).splitlines()      # a tone of 7.8 MHz for a blink of an eye, then none
            if told["program"] != self.NEWEST or len(looks) != 2:
                raise RuntimeError("it answers, but not as it should")
        except Exception as e:
            for n, data in was.items():
                self.pico.put(n, data) if data is not None else self.pico.run(f"import os\nos.remove({n!r})", 5)
            raise RuntimeError(f"the new program did not work on this Pico ({str(e).splitlines()[-1][:80]}): the old one is back on it") from e
        finally:
            self.pico.serial.write(b"import machine\nmachine.reset()\n\x04")
            time.sleep(0.5)
            self.close()

    def wave(self, tone):
        import base64
        text = self.pico.run(f"import bench\nbench.tell({[tuple(tone[1:])]!r},2048)", 10)
        return reader.wave(base64.b64decode(text.split(" ", 3)[3]), tone[0], tone[3])

    def kept(self):
        """The table on the Pico itself, as text; nothing when it has none."""
        return self.pico.run("import os\nif 'setting.json' in os.listdir('/'):\n f=open('/setting.json')\n while 1:\n  t=f.read(1024)\n  if not t: break\n  print(t,end='')\n f.close()", 15)

    def keep(self, text):
        """Written beside the old one and then put in its place: a cable pulled in the middle leaves the old one."""
        size = self.pico.put("/setting.new", text.encode())
        if size != len(text.encode()):
            raise RuntimeError("the table did not get onto the Pico whole")
        self.pico.run("import os\nos.rename('/setting.new','/setting.json')", 5)

    def bare(self, plan, times):
        yield from ((f, m, over) for f, m, over, _ in reader.over_usb(self.pico, plan, 1024, times, at_the_end=self.at_the_end))

    def sums(self, orders, count, times=1):
        text = self.pico.run(f"import bench\nbench.summed({orders!r},{count},{times})", 30)
        return [[int(n) for n in line.split()] for line in text.splitlines()]

    def silent(self, paces, count=1024, tone=None):
        """What comes in with our tone off: bare looks, one lot for each pace."""
        import base64
        text = self.pico.run(f"import bench\nbench.tell({[(self.LISTEN, 0, t) for t in paces]!r},{count})", 15)
        return [base64.b64decode(line.split(" ", 3)[3]) for line in text.splitlines()]

    def close(self):
        if self.pico:
            try:
                self.pico.__exit__()
            except OSError:
                pass
            self.pico = None
        self.fast = None                                                     # another one may come: tried anew


class OverTheAir(reader.Quick):
    """The real Pico, over the home Wi-Fi: on a battery, at the antenna."""
    def __init__(self, folder):
        from air_link import Air
        self.air, self.at_the_end = Air(folder), {}

    def vitals(self):
        told = self.air.vitals()
        if told["program"] < OnTheCable.PROGRAM:
            raise RuntimeError("the Pico on the Wi-Fi has an older program: plug it into the USB once")
        self.program = told["program"]
        return told

    def kept(self):
        return self.air.kept()

    def keep(self, text):
        self.air.keep(text)

    def wave(self, tone):
        looks = next(iter(list(self.air.looks([tone[1:]], 2048))))[3]
        return reader.wave(looks, tone[0], tone[3])

    def sums(self, orders, count, times=1):
        return self.air.sums(orders, count, times)

    def bare(self, plan, times):
        yield from ((f, m, over) for f, m, over, _ in reader.averaged(self.air.looks([t[1:] for t in sorted(plan, key=lambda t: (t[1], t[2]))], 1024, times), self.at_the_end))

    def silent(self, paces, count=1024, tone=None):
        return [looks for *_, looks in self.air.looks([(OnTheCable.LISTEN, 0, t) for t in paces], count)]

    def close(self):
        self.air.close()
        self.fast = None


class Nearest:
    """The Pico on the USB cable; with none there, the one on the Wi-Fi. Chosen anew whenever the one in use is lost."""
    def __init__(self, folder, air_only=False):
        self.cable, self.air, self.air_only, self.now = OnTheCable(folder.parent / "pico-saved"), OverTheAir(folder), air_only, None

    def vitals(self):
        if self.now is None:
            from pico_link import PICO
            from serial.tools import list_ports
            on_usb = not self.air_only and any(p.vid == PICO for p in list_ports.comports())
            self.now = self.cable if on_usb else self.air
        return self.now.vitals() | {"by": "USB" if self.now is self.cable else "Wi-Fi"}

    def __getattr__(self, name):                                             # kept, keep, wave, rows: of the one in use
        if name.startswith("_") or self.__dict__.get("now") is None:
            raise AttributeError(name)
        return getattr(self.now, name)

    def close(self):
        self.cable.close()
        self.air.close()
        self.now = None


class Pretend:
    """A made-up Pico with a made-up balun; what hangs on the plug is told by /api/pretend."""
    plug = "open"
    program = OnTheCable.NEWEST
    odd = 0.0                                                                # how differently it reads a tone by the steps it was made with, round 20 MHz, as the real one does
    sky = ()                                                                 # made-up stations: (MHz, volts)

    def __init__(self, number="e661pretend00001"):
        self.began, self.number, self.storage, self.at_the_end = time.monotonic(), number, "", {}

    def kept(self):
        return self.storage

    def keep(self, text):
        self.storage = text

    def newest(self):
        self.program = OnTheCable.NEWEST

    def vitals(self):
        if not self.program:
            raise NoProgram("this Pico has no measuring program yet: press NEW PROGRAM")
        up = time.monotonic() - self.began
        return {"kind": "Pretend Pico W with RP2040", "python": "v1.29.0", "program": self.program, "by": "USB", "id": self.number, "c": round(27 + 3 * np.sin(up / 20), 1), "mhz": 125, "volts": 4.85,
                "memory_free": 164960, "memory": 192768, "disk_free": 847872, "disk": 868352, "up_s": int(up)}

    def wave(self, tone):
        z = self.load(tone[0])
        left = 1.0 if z is None else abs(9 * z) / abs(9 * z + 2070)
        up = [min(1.0, (i % 60) / 4, max(0.0, 1 - (i % 60 - 30) / 4)) if i % 60 < 34 else 0.0 for i in range(120)]
        return [[round(0.5 + (u - 0.5) * left, 3) for u in up], [round(0.5 - (u - 0.5) * left, 3) for u in up], up]

    def load(self, f):
        w = 2j * np.pi * f
        if self.plug == "dipole":                                           # a wire that fits 7.1 MHz, and again at three times that
            q = np.tan(np.pi / 2 * f / 7.1e6)
            return complex(62 + 25 * (f / 7.1e6 - 1) ** 2, float(np.clip(-420 / q if abs(q) > 1e-6 else 9e3, -9e3, 9e3)))
        if self.plug == "loop":
            return 4 + w * 2.6e-6
        if self.plug in ("cable", "cut"):                                    # 25 feet of RG-58, its far end open; or cut through 14 feet from here
            import cable
            return complex(sums.impedance(cable.made_up(np.array([f]), [(50, 14 if self.plug == "cut" else 25, 0.66, 1)])[0]))
        if self.plug == "ring":                                              # 21 feet of wire back to where it began
            way = 0.12 * np.sqrt(f / 24e6) + 1j * np.pi / 2 * f / 23.5e6
            return complex(420 * np.tanh(way))
        return {"open": None, "short": 1e-9}.get(self.plug, 0) if self.plug in ("open", "short") else complex(float(self.plug))

    def rows(self, plan, times):
        rng = np.random.default_rng()
        for f, _, steps, _ in (t if len(t) == 4 else (*t, 0, 0, 0)[:4] for t in plan):
            w = 2j * np.pi * f
            z = self.load(f)
            y = 1 / (w * 290e-6) + w * 30e-12 + (0 if z is None else 1 / (9 * z + w * 0.6e-6 + 13))
            a, b = np.linalg.solve(np.array([[1 / 1040 + w * 8e-12 + y, -y], [-y, 1 / 1030 + w * 8e-12 + y]]), np.array([1 / 1040, -1 / 1030]))
            time.sleep(0.004 * times)
            in_the_way = sum(v / 1.2 * np.exp(6.28j * rng.uniform()) for mhz, v in self.sky if abs(mhz * 1e6 - f) < 400)       # a station right on the tone
            by_make = 1 + self.odd * np.sin(5 * steps) / (1 + ((f - 20e6) / 3e6) ** 2)
            yield f, (a - b) * by_make * (1 + 40 * w * 8e-12) + 0.0004 * complex(*rng.standard_normal(2)) + in_the_way, 60.0

    def silent(self, paces, count=1024, tone=None):
        import ear
        time.sleep(0.05 * len(paces))
        return [ear.made_up(self.sky, t, count) for t in paces]

    def close(self):
        pass


class Bench:
    def __init__(self, device, home):
        self.device, self.home = device, home
        (home / "runs").mkdir(parents=True, exist_ok=True)
        self.lock, self.jobs, self.stop = threading.RLock(), queue.Queue(), threading.Event()
        self.n = 1                                                          # goes up with every change
        self.empty = False                                                   # a Pico is there with no measuring program on it
        self.jobs_done = 0                                                  # and with every job that ended: Claude's tools wait for it
        self.pico, self.trouble, self.doing, self.part = "", "", "", 0.0
        self.vitals, self.wave, self.speed, self.asked = {}, None, 0.0, 0.0  # the Pico's own state; the last wave; tones a second; when it was last asked
        self.made, self.last_plan = {}, []                                   # tone -> how many steps made it; the tones of the last sweep
        self.vitals = {}
        self.touched = {}                                                    # step -> tones at which a wire touched the converter's top or bottom
        self.set_at, self.set_ohm, self.steps = {}, 50.0, {}                # step -> {tone: number}
        self.more = {}                                                       # further known resistors: ohm -> {tone: number}
        self.proved = []                                                     # the last proof with this table: (tone, how far its reflection was off)
        self.wire = 0.0                                                      # inches of extra wire, taken out by a sum
        self.live, self.live_at = [], ""                                     # (tone, reflection, dB over the hiss)
        self.over = None                                                     # the span asked for, in MHz: the page's scale stands still on it while the tones come in
        self.target, self.word = None, ""                                    # the wished frequency in MHz; a word for the page on what it did by itself
        self.kind, self.proof = "", None                                     # "proof": the sweep on the page is one; what the last proof read in the middle
        self.hear = []                                                       # during a step of the setting: (MHz, dB over the hiss) as the tones come in
        self.shown = {}
        self.face = "bench"                                                  # which of its faces is up
        self.runs = self._read_runs()
        self.whose, self.on_pico = "", ""                                   # the number of the Pico the table belongs to; how new the one on the Pico itself is
        self._take_setting(None)
        threading.Thread(target=self._work, daemon=True).start()
        threading.Thread(target=lambda: self.whole_span(False), daemon=True).start()            # some seconds of sums, kept: the first step then begins at once
        self.nano = Nano(self, home / "nano")
        self.helper = Jobs(self, home)
        self.door = door.Door(lambda gate: handler(self, door.PORT, gate), home, self.changed)

    # ---- kept things
    def _read_runs(self):
        out = {}
        for p in sorted((self.home / "runs").glob("*.json")):
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
                out[p.stem] = {"id": p.stem, "name": str(r["name"]), "note": str(r.get("note", "")), "at": str(r["at"]), "rows": r["rows"]}
            except (ValueError, KeyError, OSError) as e:
                print("a kept run could not be read:", p.name, e)
        return out

    @staticmethod
    def _newest(at):
        return max(at.values(), default="")

    @staticmethod
    def _understood(text):
        """A table as kept -> (steps, when, ohm). Anything else raises ValueError."""
        try:
            r = json.loads(text)
            steps = {s: {float(f): complex(*m) for f, m in rows} for s, rows in r["steps"].items() if s in STEPS}
            more = {float(ohm): {float(f): complex(*m) for f, m in rows} for ohm, rows in r.get("more", [])}
            return steps, {s: str(r["at"][s]) for s in steps}, float(r["ohm"]), more, [(float(f), float(off)) for f, off in r.get("proved", [])], r.get("makes") == "one"
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise ValueError("a table that makes no sense") from e

    def _place(self, number):
        return self.home / "settings" / f"{re.sub(r'[^0-9A-Za-z]', '', number) or 'none'}.json"

    def _take_setting(self, got):
        with self.lock:
            self.steps, self.set_at, self.set_ohm, self.more, self.proved, one = got or ({}, {}, 50.0, {}, [], True)
            self.made = {t[0]: t[2] for t in self.whole_span(self.simple())} if one and self.steps else {f: tones.old_make(f) for v in self.steps.values() for f in v}
            self.wire = 0.0
            self._work_out()

    def _choose_setting(self, number):
        """A Pico came on that was not here before: the newer of its two tables, the PC's and its own; what is on the page was another's and goes."""
        found = {}
        for where, read in (("pc", lambda: self._place(number).read_text(encoding="utf-8")), ("pico", self.device.kept)):
            try:
                text = read()
                if text.strip():
                    found[where] = self._understood(text)
            except FileNotFoundError:
                pass
            except ValueError as e:
                print("not taken, from the", where, "for", number, ":", e, flush=True)
        self.on_pico = self._newest(found["pico"][1]) if "pico" in found else ""
        best = max(found, key=lambda w: self._newest(found[w][1]), default=None)
        self.changed(whose=number, live=[], live_at="", hear=[], wave=None)
        self._take_setting(found.get(best))
        if best == "pico":
            self._keep_setting()
        self._to_the_pico()

    def _to_the_pico(self):
        """The table onto the Pico itself, when it is whole and newer than the one there."""
        with self.lock:
            text, new = self._as_text(), self._newest(self.set_at)
            whole = all(s in self.steps for s in STEPS)
        if whole and (new != self.on_pico or text != self.device.kept().strip()):
            self.changed(doing="table")
            self.device.keep(text)
            self.changed(on_pico=new)

    def _as_text(self):
        """As it is kept: short numbers, five figures are finer than any reading."""
        return json.dumps({"pico": self.whose, "at": self.set_at, "ohm": self.set_ohm,
                           "makes": self._makes_text(), "steps": {s: self._rows(v) for s, v in self.steps.items()}} | ({"more": [[ohm, self._rows(v)] for ohm, v in self.more.items()]} if self.more else {})
                          | ({"proved": [[f, round(off, 4)] for f, off in self.proved]} if self.proved else {}), separators=(",", ":"))

    def _makes_text(self):
        """How the table's tones were made, kept short: 'one' when every stretch has its own make, as tones.make() says."""
        return "one" if all(self.made.get(f) in (tones.make(f), 2 * tones.make(f), tones.make(f) // 2) for v in self.steps.values() for f in v) else "old"

    @staticmethod
    def _rows(v):
        return [[f, [float(f"{m.real:.5g}"), float(f"{m.imag:.5g}")]] for f, m in v.items()]

    def _write(self, path, thing):
        fresh = path.with_suffix(".new")
        fresh.write_text(json.dumps(thing), encoding="utf-8")
        fresh.replace(path)

    def _work_out(self):
        """The three numbers for every tone that has all three steps."""
        self.grid, self.table, self.makes, self.by_make = np.array([]), np.zeros((0, 3), complex), {}, {}
        if all(s in self.steps for s in STEPS):
            o, s, k = (self.steps[x] for x in STEPS)
            both = sorted(o.keys() & s.keys() & k.keys())
            self.grid = np.array(both)
            known = [(1.0, o), (-1.0, s), (sums.reflection(self.set_ohm), k)] + [(sums.reflection(ohm), v) for ohm, v in self.more.items()]
            self.table = np.array([sums.setting_many([(g, v[f]) for g, v in known if f in v]) for f in both])
            self.makes = {f: self.made.get(f) or tones.old_make(f) for f in both}
            steps = np.array([self.makes[f] for f in both])
            self.by_make = {int(n): (self.grid[steps == n], self.table[steps == n]) for n in np.unique(steps)}

    def changed(self, **what):
        with self.lock:
            for k, v in what.items():
                setattr(self, k, v)
            self.n += 1

    # ---- the one that talks to the Pico
    def _work(self):
        while True:
            try:
                job = self.jobs.get(timeout=3)
            except queue.Empty:
                job = None
            try:
                if (not self.pico or job is None) and not getattr(job, "on_an_empty_one", False):
                    self._ask_how_it_is()
                if job:
                    self.stop.clear()
                    job()
            except Exception as e:                                          # the cable pulled, a Pico that does not answer: told on the page, and tried again
                self.device.close()
                self.empty = isinstance(e, NoProgram)
                words = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
                if words != self.trouble or self.pico or self.doing:
                    self.changed(pico="", trouble=words, doing="", part=0.0)
            finally:
                if job:
                    self.jobs_done += 1
                    self.helper.running = ""                                # also when it was never begun: the Pico had gone
                if self.doing or job:
                    self.changed(doing="", part=0.0)

    def _ask_how_it_is(self):
        vitals = self.device.vitals()
        self.asked, self.vitals, self.empty = time.monotonic(), vitals, False
        if vitals["id"] != self.whose:
            self._choose_setting(vitals["id"])
        self.changed(vitals=vitals, pico=vitals["kind"].replace("Raspberry Pi ", "").split(" with ")[0], trouble="")

    def newer(self):
        """Could this Pico have a newer program, and can it be put on it here?"""
        return self.empty or bool(self.pico) and self.vitals.get("program", 99) < OnTheCable.NEWEST and self.vitals.get("by") == "USB"

    def simple(self):
        """A Pico 2 is not taught the finer clocks yet."""
        return "RP2350" in self.vitals.get("kind", "")

    def pretends(self):
        return isinstance(self.device, Pretend)

    def plan(self, wishes):
        """The tones for some wishes: the table's own where they are near enough."""
        plan = tones.plan(wishes, simple=self.simple(), table=self.makes or None)
        self.made.update({t[0]: t[2] for t in plan})
        return plan

    def three(self, f):
        """The table's three numbers at a tone, from its neighbours of the same make."""
        own = self.by_make.get(self.made.get(f))
        got = sums.between(*own, f) if own and len(own[0]) else None
        return sums.between(self.grid, self.table, f) if got is None else got

    def _measure(self, wishes, care, each, plan=None):
        """Every wished tone, or the nearest that can be made and heard cleanly, looked at `care` times."""
        plan, done, began = plan or self.plan(wishes), 0, time.monotonic()
        self.last_plan = plan
        for at in range(0, len(plan), 12):
            if self.stop.is_set():
                return False
            rows = list(self.device.rows(plan[at:at + 12], care))
            done += len(rows)
            each(rows)
            self.changed(part=min(1.0, done / len(plan)), speed=round(done * care / max(time.monotonic() - began, 0.01), 1))
        return True

    @staticmethod
    def whole_span(simple):
        """The tones of the setting."""
        return tones.table_plan(*SPAN, lambda f: SPACING / 2.5 if f < 4e6 else SPACING, simple=simple)

    def _keep_setting(self):
        """On the PC, under the Pico's number; the one that was there goes to old/."""
        self._work_out()
        place = self._place(self.whose)
        old = place.parent / "old"
        old.mkdir(parents=True, exist_ok=True)
        if place.exists():
            shutil.copyfile(place, old / f"{place.stem}-{time.strftime('%Y%m%d-%H%M%S')}.json")
        fresh = place.with_suffix(".new")
        fresh.write_text(self._as_text(), encoding="utf-8")
        fresh.replace(place)

    def plug(self, f, m):
        """What the plug's load reflects, from the Pico's number; None outside the table. Extra wire is taken out."""
        three = self.three(f)
        return None if three is None else sums.without_wire(sums.corrected(m, three), f, self.wire * INCH)

    def off(self, f, g, over):
        """How far the reflection may be off there: the hiss, and what the last proof was off near that tone."""
        three = self.three(f)
        if three is None:
            return UNSURE
        near = sorted(self.proved, key=lambda p: abs(p[0] - f))[:5]
        rest = float(np.median([p[1] for p in near])) if near and abs(near[0][0] - f) < 0.2 * f else UNSURE
        return float(np.hypot(sums.noise(g, three, over), max(rest, 0.004)))

    def unsure(self, rows, f):
        """The same as SWR, to each side, at one frequency of a reading."""
        if not rows:
            return 0.0
        f, g, over = min(rows, key=lambda r: abs(r[0] - f))
        low, high = sums.swing(g, self.off(f, g, over))
        return min((high - low) / 2, 99.0)

    def set_step(self, what, ohm):
        def job():
            got, heard = {}, {}
            self.device.at_the_end.clear()
            # what was measured before belongs to the old setting: off the page with it
            self.changed(doing=what, part=0.0, kind="", proof=None, live=[], live_at="", wave=None, hear=[], over=[SPAN[0] / 1e6, SPAN[1] / 1e6])

            def each(rows):
                got.update({f: m for f, m, _ in rows})
                heard.update({round(f / 1e6, 4): round(float(over)) for f, _, over in rows})
                with self.lock:
                    self.hear = sorted(heard.items())
            plan = self.whole_span(self.simple())
            if what != "open" and "open" in self.steps:                          # on the very tones OPEN was read on, also in a table from before the makes
                plan = [t for f in sorted(self.steps["open"]) if (t := tones.nearest(f, self.made.get(f) or tones.old_make(f), 1024, 3, self.simple()))]
            self.made.update({t[0]: t[2] for t in plan})
            if not self._measure(None, CARE, each, plan):
                return
            with self.lock:
                self.proved, self.wire = [], 0.0                                 # they belong to the table as it was
                if what == "more":
                    self.more[ohm] = got
                else:
                    self.steps[what] = got
                    self.set_at[what] = time.strftime("%Y-%m-%d %H:%M:%S")
                    for other in [s for s in self.steps if len(self.steps[s].keys() & got.keys()) < 0.9 * len(got)]:
                        del self.steps[other], self.set_at[other]                    # read on other tones: it does not fit this one any more
                    self.more = {}                                               # read with the wires as they were before
                    self.touched[what] = sorted(f for f, part in self.device.at_the_end.items() if part > 0.02)
                if what == "known":
                    self.set_ohm = ohm
                self._keep_setting()
            self._to_the_pico()
        self.jobs.put(job)

    def sweep(self, low, high, points, again, care, proof=False):
        def job():
            self.changed(doing="sweep", part=0.0, word="", kind="proof" if proof else "")
            began = time.monotonic()
            while not self.stop.is_set():
                got = {}

                def each(rows):
                    with self.lock:
                        for f, m, over in rows:
                            g = self.plug(f, m)
                            if g is not None:
                                got[f] = (f, g, float(over))
                        old = [r for r in self.live if low <= r[0] <= high and r[0] not in got] if again else []
                        self.live = sorted(old + list(got.values()))
                if not self._measure(np.linspace(low, high, points), care, each):
                    return
                self.changed(live=sorted(got.values()), live_at=time.strftime("%Y-%m-%d %H:%M:%S"))
                if proof and got:
                    middle = float(np.median([sums.swr(g) for _, g, _ in got.values()]))
                    if abs(middle - 2) < 0.3 and not self.wire:                          # the 100 ohm was on: what it is off tells how far any reading may be
                        self.proved = [(f, abs(g - sums.reflection(100.0))) for f, g, _ in sorted(got.values())]
                        self._keep_setting()
                    self.changed(proof=round(middle, 3))
                self._look_at_the_wave()
                if time.monotonic() - self.asked > 5:
                    self._ask_how_it_is()
                if not again:
                    return
                if time.monotonic() - began > LONGEST_NONSTOP:
                    self.changed(word=f"Stopped by itself after {LONGEST_NONSTOP // 60} minutes, so it does not send on and on.")
                    return
        self.stop.set()
        self.live, self.hear, self.over = [], [], [low / 1e6, high / 1e6]
        self.jobs.put(job)

    def _look_at_the_wave(self):
        """The wave on the three pins, at the tone where the antenna is best."""
        found = sums.best([(f, g) for f, g, _ in self.live])
        if found:
            tone = self.plan([found["mhz"] * 1e6])[0]
            self.changed(wave={"mhz": round(tone[0] / 1e6, 3), "pins": self.device.wave(tone)})

    # ---- what the page asks
    def health(self):
        """A plain word on the setting: what is wrong with it, or nothing."""
        o, s = self.steps.get("open"), self.steps.get("short")
        if o and s:
            both = [abs(o[f] - s[f]) / max(abs(o[f]), 1e-9) for f in o.keys() & s.keys()]
            if both and np.median(both) < 0.1:
                return "OPEN and SHORT read the same: a wire is loose, or the short is not touching"
        if all(x in self.steps for x in STEPS):
            k = self.steps["known"]
            far = np.median([abs(k[f] - o[f]) / max(abs(o[f] - s[f]), 1e-9) for f in o.keys() & s.keys() & k.keys()])
            if far < 0.03:
                return "The resistor reads like OPEN: it is not touching"
            if np.median([abs(k[f] - s[f]) / max(abs(o[f] - s[f]), 1e-9) for f in o.keys() & s.keys() & k.keys()]) < 0.03:
                return "The resistor reads like SHORT: something else is touching"
            # the two 1K tell its size by themselves, roughly: with the balun on, nine times as much. Something between fits neither: the box was wrong
            seen = np.median([abs(sums.size_by_legs(o[f], s[f], k[f])) for f in o.keys() & s.keys() & k.keys() if 1.5e6 < f < 6e6])
            if not (0.8 < seen / self.set_ohm < 1.25 or 7.5 < seen / self.set_ohm < 11):
                return f"The box says {self.set_ohm:g} ohm, but it looks like about {seen:.0f}: is that the one that was on?"
        return ""

    def notes(self):
        """What is not wrong but good to know."""
        out = []
        if self.wire:
            out.append(f"{self.wire:g} inches of extra wire are taken out")
        if self.grid.size and self._makes_text() == "old":
            out.append("the table is an older kind: OPEN, SHORT and the resistor done once more make every reading between its tones about four times truer")
        if self.more:
            out.append("more known parts: " + ", ".join(f"{o:g}" for o in self.more) + " ohm")
        if n := max((len(v) for v in self.touched.values()), default=0):
            out.append(f"at {n} tones a wire touched the end of the converter's scale: readings of very high ohms are rougher there")
        return "; ".join(out)

    def told(self, rows, live=False):
        out = []
        for f, g, over in rows:
            z = sums.impedance(g)
            low, high = sums.swing(g, self.off(f, g, over)) if live else (0, 0)
            out.append([round(f / 1e6, 4), round(g.real, 5), round(g.imag, 5), round(sums.swr(g), 3), round(float(np.clip(z.real, -99999, 99999)), 1),
                        round(float(np.clip(z.imag, -99999, 99999)), 1), round(over), round(low, 3), round(high, 3)])
        return out

    def state(self, seen):
        with self.lock:
            if seen == self.n:
                return {"n": self.n}
            runs = [{k: r[k] for k in ("id", "name", "note", "at")} | {"shown": r["id"] in self.shown, "best": sums.best([(f, complex(a, b)) for f, a, b, _ in r["rows"]])} for r in self.runs.values()]
            return {"n": self.n, "jobs_done": self.jobs_done, "pico": self.pico, "trouble": self.trouble, "doing": self.doing, "part": round(self.part, 3), "set_at": self.set_at, "ohm": self.set_ohm, "table_on_pico": bool(self.on_pico) and self.on_pico == self._newest(self.set_at),
                    "ready": len(self.grid) > 0, "health": self.health(), "notes": self.notes(), "wire": self.wire, "more": sorted(self.more), "proof_said": None if self.proof is None else sums.proof_words(self.proof), "job": self.helper.state(), "phone": self.door.state(), "span": [SPAN[0] / 1e6, SPAN[1] / 1e6], "live": self.told(self.live, live=True), "hear": self.hear, "target": self.target, "word": self.word, "kind": self.kind, "proof": self.proof,
                    "judged": sums.judged([(f, g) for f, g, _ in self.live], self.target * 1e6) if self.target and len(self.live) > 1 else None, "over": self.over, "live_at": self.live_at, "vitals": self.vitals, "wave": self.wave, "speed": self.speed,
                    "best": sums.best([(f, g) for f, g, _ in self.live]), "runs": runs[::-1], "pretend": self.pretends(), "plug": self.device.plug if self.pretends() else "", "newer": self.newer(), "empty": self.empty, "old_program": self.vitals.get("program", 99) < OnTheCable.NEWEST, "face": self.face,
                    "shown": [{"id": i, "name": self.runs[i]["name"], "rows": self.told([(f, complex(a, b), o) for f, a, b, o in self.runs[i]["rows"]])} for i in self.shown if i in self.runs]}

    def do(self, what, ask):
        if what.startswith("nano/"):
            return self.nano.do(what[5:], ask)
        if what == "phone":
            self.door.do(ask.get("do"))
            return {"ok": True}
        with self.lock:
            if what == "set":
                step, ohm = ask.get("what"), float(ask.get("ohm", 50))
                if step not in (*STEPS, "more") or not 5 <= ohm <= 1000:
                    raise ValueError("open, short, known or more, and a resistor of 5 to 1000 ohm")
                if step == "more" and (not len(self.grid) or abs(ohm - self.set_ohm) < 0.05 * ohm or len(self.more.keys() - {ohm}) >= MOST_MORE):
                    raise ValueError(f"first the three steps; then at most {MOST_MORE} more, each another size than {self.set_ohm:g} ohm")
                if self.doing:
                    raise ValueError("it is still measuring")
                self.set_step(step, ohm)
            elif what == "sweep":
                low, high, points = float(ask["from"]) * 1e6, float(ask["to"]) * 1e6, int(ask.get("points", 101))
                if not (SPAN[0] <= low < high <= SPAN[1] and 2 <= points <= 401):
                    raise ValueError(f"from {SPAN[0] / 1e6:.0f} to {SPAN[1] / 1e6:.0f} MHz, the lower one first")
                if not len(self.grid):
                    raise ValueError("set it first: OPEN, SHORT and the resistor")
                self.sweep(low, high, points, bool(ask.get("again")), 4 if ask.get("careful") else 1, bool(ask.get("proof")))
            elif what == "target":
                mhz = ask.get("mhz")
                if mhz is not None and not SPAN[0] <= float(mhz) * 1e6 <= SPAN[1]:
                    raise ValueError(f"a frequency from {SPAN[0] / 1e6:.0f} to {SPAN[1] / 1e6:.0f} MHz")
                self.target = None if mhz is None else float(mhz)
            elif what == "stop":
                self.stop.set()
            elif what == "job":
                self.helper.do(ask)
            elif what == "newest":                                               # only ever on a press
                if not self.newer():
                    raise ValueError("this Pico has the newest program, or hangs on the Wi-Fi: it takes a new one on the USB cable only")
                if self.doing:
                    raise ValueError("it is still measuring")

                def job():
                    self.changed(doing="newest")
                    self.device.newest()
                    self.changed(pico="", word="The new program is on it.", trouble="")
                job.on_an_empty_one = True
                self.jobs.put(job)
            elif what == "wire":
                if ask.get("learn"):
                    much = sums.wire_in([(f, g) for f, g, _ in self.live])
                    if much is None or not self.live:
                        raise ValueError("measure a resistor first: 50 or 100 ohm on the wires as they are now")
                    inches = round(self.wire + much / INCH, 1)
                else:
                    inches = float(ask["inches"])
                if not -20 <= inches <= 60:
                    raise ValueError("from -20 to 60 inches of wire")
                self.live = [(f, sums.without_wire(g, f, (inches - self.wire) * INCH), o) for f, g, o in self.live]
                self.wire = inches
            elif what == "face":
                if ask.get("face") not in FACES:
                    raise ValueError(" or ".join(FACES))
                if ask["face"] != self.face:
                    self.stop.set()                                          # what the other face was measuring ends with it
                    self.face = ask["face"]
                    self.nano.touched = time.monotonic()
            elif what == "ohm":
                ohm = float(ask["ohm"])
                if not 5 <= ohm <= 1000 or "known" not in self.steps:
                    raise ValueError("5 to 1000 ohm, and the resistor read before")
                self.set_ohm = ohm
                self._keep_setting()
                self.jobs.put(self._to_the_pico)
            elif what == "save":
                name = str(ask.get("name", "")).strip()[:60]
                if not name or not self.live:
                    raise ValueError("a name, and something measured")
                at = time.strftime("%Y-%m-%d %H:%M:%S")
                key = time.strftime("%Y%m%d-%H%M%S") + "-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "run")
                run = {"name": name, "note": str(ask.get("note", ""))[:500], "at": at, "rows": [[f, g.real, g.imag, o] for f, g, o in self.live]}
                self._write(self.home / "runs" / f"{key}.json", run)
                self.runs[key] = run | {"id": key}
            elif what == "show":
                if ask["id"] not in self.runs:
                    raise ValueError("no such run")
                self.shown.pop(ask["id"], None)
                if ask.get("on"):
                    self.shown[ask["id"]] = True
            elif what == "rename":
                run = self.runs[ask["id"]]
                run["name"] = str(ask["name"]).strip()[:60] or run["name"]
                self._write(self.home / "runs" / f"{ask['id']}.json", {k: v for k, v in run.items() if k != "id"})
            elif what == "pretend" and self.pretends():
                if "on_the_plug" in ask:
                    self.device.plug = str(ask["on_the_plug"])
                if "sky" in ask:
                    self.device.sky = [(float(a), float(b)) for a, b in ask["sky"]]
            else:
                raise ValueError("no such order")
            self.n += 1
        return {"ok": True}


def handler(bench, port, gate=None):
    """What answers a browser. gate: the phones' door; without one only this PC is answered."""
    class Page(BaseHTTPRequestHandler):
        def send(self, code, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def screen(self, seen):
            """The look-alike's picture and, in the head, how it stands."""
            got = bench.nano.screen(seen)
            if got is None:
                self.send_response(204)
                self.send_header("Cache-Control", "no-store")
                return self.end_headers()
            n, dots = got
            data = dots.tobytes()
            self.send_response(200)
            for k, v in (("Content-Type", "application/octet-stream"), ("Content-Length", len(data)), ("Cache-Control", "no-store"), ("X-N", n), ("X-W", dots.shape[1]), ("X-H", dots.shape[0]),
                         ("X-Unit", json.dumps(bench.nano.state()))):
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(data)

        def ours(self):
            """Only a page of our own may ask: another site in the browser could otherwise give the Pico orders."""
            if gate:
                return gate.knows(self)
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin")
            return host in (f"127.0.0.1:{port}", f"localhost:{port}") and origin in (None, f"http://{host}")

        def do_GET(self):
            if not self.ours():
                if gate and gate.may_ask(self) and self.path == "/":
                    return self.send(200, door.ASK.encode(), "text/html; charset=utf-8")
                return self.send(403, {"error": "not from here"})
            url = urllib.parse.urlparse(self.path)
            ask = dict(urllib.parse.parse_qsl(url.query))
            if url.path == "/api/state":
                said = bench.state(int(ask["seen"]) if ask.get("seen", "").isdigit() else -1)
                if gate and "phone" in said:                                         # the number for the next phone is shown on the PC only
                    said["phone"]["number"] = ""
                return self.send(200, said)
            if url.path == "/api/nano/colours":
                return self.send(200, palette())
            if url.path == "/api/nano/screen":
                return self.screen(int(ask["seen"]) if ask.get("seen", "").isdigit() else -1)
            if url.path == "/api/s1p":
                run = bench.runs.get(ask.get("id", ""))
                if not run:
                    return self.send(404, {"error": "no such run"})
                return self.send(200, sums.touchstone([(f, complex(a, b)) for f, a, b, _ in run["rows"]], f"{run['name']}, {run['at']}").encode(), "text/plain; charset=utf-8")
            if url.path == "/api/run":
                run = bench.runs.get(ask.get("id", ""))
                if not run:
                    return self.send(404, {"error": "no such run"})
                return self.send(200, {k: run[k] for k in ("id", "name", "note", "at")} | {"rows": bench.told([(f, complex(a, b), o) for f, a, b, o in run["rows"]])})
            base, name = (HERE / "ui", url.path[4:]) if url.path.startswith("/ui/") else (HERE / "web", url.path.lstrip("/") or "index.html")
            path = (base / name).resolve()
            if path.suffix in KINDS and path.is_relative_to(base) and path.is_file():
                return self.send(200, path.read_bytes(), KINDS[path.suffix])
            self.send(404, {"error": "not here"})

        def do_POST(self):
            if gate and self.path == "/api/number" and gate.may_ask(self):
                return self.let_in()
            if not self.ours() or not self.path.startswith("/api/") or gate and self.path == "/api/phone":        # the door itself is worked on the PC only
                return self.send(403, {"error": "not from here"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size > 20_000:
                    raise ValueError("too long")
                self.send(200, bench.do(self.path[5:], json.loads(self.rfile.read(size) or b"{}")))
            except (ValueError, KeyError, TypeError) as e:
                self.send(400, {"error": str(e) or type(e).__name__})

        def let_in(self):
            """The six figures from a phone: right, and it gets its key."""
            try:
                size = int(self.headers.get("Content-Length") or 0)
                key = gate.try_number(json.loads(self.rfile.read(min(size, 200)) or b"{}").get("number", ""), self.headers.get("User-Agent", ""))
            except (ValueError, AttributeError) as e:
                time.sleep(0.5)                                                      # guessing is slow
                return self.send(403, {"error": str(e)})
            self.send_response(200)
            self.send_header("Set-Cookie", f"bench={key}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *_):
            pass
    return Page


def main():
    pretend = "--pretend" in sys.argv
    said = [a for a in sys.argv[1:] if a.isdigit()]
    port = int(said[0]) if said else 8862 if pretend else 8861
    home = ROOT / "data" / (f"pretend-{port}" if pretend else "bench")
    bench = Bench(Pretend() if pretend else Nearest(home / "wifi", "--air" in sys.argv), home)
    if pretend:
        bench.device.plug = "dipole"                                         # something to look at
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(bench, port))
    print(f"Homebrew VNA: http://127.0.0.1:{port}/", flush=True)
    if "--open" in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped", flush=True)
    finally:
        bench.stop.set()
        bench.device.close()


if __name__ == "__main__":
    main()
