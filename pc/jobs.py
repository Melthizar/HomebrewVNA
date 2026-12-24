"""The bench's third face: one job at a time, one big answer. Which jobs there are, what each asks for, what it measures, and what it says.

The page draws what state() gives and sends orders back: open a job, fill in a field, go, stop. What a job says is worked out here and in the files it calls
(sums.py, cable.py, detective.py, fixit.py, ear.py), never on the page.

Code written by Anthropic's Claude Opus.
"""
import json
import re
import time

import numpy as np

import cable
import detective
import ear
import fixit
import sums
from bands import BANDS

JOBS = {                                         # name on the page, what it is for
    "check": ("ANTENNA CHECK", "one band: does it fit, and what to cut"),
    "bands": ("ALL BANDS", "every band, one after another"),
    "trim": ("TRIM", "one frequency, live, while you cut or turn"),
    "what": ("WHAT IS THIS", "tells what hangs on the plug"),
    "fix": ("FIX IT", "what to add, out of the parts at hand"),
    "hold": ("HOLD THE CABLE", "is the cable part of the antenna"),
    "cable": ("CABLE", "how long it is, and is it whole"),
    "ohms": ("CABLE OHMS", "its ohms and how fast it is"),
    "listen": ("LISTEN", "what comes in with our tone off"),
    "setup": ("SET IT UP", "three parts on the plug, one by one"),
}
LONGEST_TRIM = 180                               # seconds: then it stops by itself, as NONSTOP does
LISTENS = 5                                      # the Pico's program that can listen


class Stopped(Exception):
    pass


class Told(Exception):
    """It cannot be done, and why: for the page. Not a fault of the Pico's."""


def swr_words(v):
    return "over 99" if v > 99 else f"{v:.1f}" if v >= 10 else f"{v:.2f}"


def loud(words):
    """In capitals, but for the units of coils and capacitors: 481 nH, 2.6 \u00b5H, 22 pF."""
    return re.sub(r"(?<=\d )([PN\u00b5M])(?=[HF]\b)", lambda m: m[0].lower(), words.upper().replace("\u039c", "\u00b5"))


def z_words(r, x):
    return "open" if abs(r) > 9000 or abs(x) > 9000 else f"{r:.0f} {'-' if x < 0 else '+'} j{abs(x):.0f} \u03a9"


def tone_of(squares):
    return "good" if squares >= 4 else "fair" if squares >= 2 else "poor"


def number(value, what):
    """What was typed as a number; anything else is refused in words."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(what) from None
    if not np.isfinite(v):
        raise ValueError(what)
    return v


class Jobs:
    def __init__(self, bench, home):
        self.bench, self.path = bench, home / "jobs.json"
        self.open, self.running, self.answers, self.stop = "", "", {}, False
        self.given = {"band": "40 M", "target": None, "type": "RG-58", "feet": None, "speed": None}
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
            for k, v in kept.items() if isinstance(kept, dict) else ():
                self.fill(k, v)
        except (OSError, ValueError, TypeError):
            pass
        self.rows, self.rows_at = [], ""          # the last job's readings: FIX IT may go on from them
        self.free = []                            # HOLD THE CABLE: the reading with no hand on it
        self.ends = {}                            # CABLE OHMS: the readings with the far end open and shorted

    # ---- what the page fills in
    def fill(self, name, value):
        if name == "band":
            if value not in BANDS and value != "MY OWN":
                raise ValueError("no such band")
            self.given["band"] = value
            if value in BANDS:
                self.given["target"] = BANDS[value][2]
        elif name == "target":
            v = number(value, "a frequency from 1 to 54 MHz")
            if not 1 <= v <= 54:
                raise ValueError("a frequency from 1 to 54 MHz")
            self.given["target"] = v
            self.given["band"] = next((b for b, (lo, hi, _) in BANDS.items() if lo <= v <= hi), "MY OWN")
        elif name == "type":
            if value not in cable.TYPES and value != "my own":
                raise ValueError("no such cable")
            self.given["type"] = value
        elif name == "feet":
            v = None if value in (None, "", 0) else number(value, "a length from half a foot to 1000 feet")
            if v is not None and not 0.5 <= v <= 1000:
                raise ValueError("a length from half a foot to 1000 feet")
            self.given["feet"] = v
        elif name == "speed":
            v = None if value in (None, "") else number(value, "a speed from 0.3 to 1 of light")
            if v is not None and not 0.3 <= v <= 1:
                raise ValueError("a speed from 0.3 to 1 of light")
            self.given["speed"] = v
        else:
            raise ValueError("no such field")

    def keep(self):
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(self.given), encoding="utf-8")
        fresh.replace(self.path)

    def target(self):
        return self.given["target"] or BANDS["40 M"][2]

    def speed(self):
        return self.given["speed"] or 0.66 if self.given["type"] == "my own" else cable.TYPES[self.given["type"]][0]

    def cable_ohm(self):
        return 75.0 if self.given["type"].startswith("RG-6,") else 50.0                  # TV cable; every other kind in the list is a 50 ohm one

    # ---- orders
    def do(self, ask):
        what = ask.get("do")
        if what == "open":
            if ask.get("job") not in ("", *JOBS):
                raise ValueError("no such job")
            if self.running and ask["job"] != self.open:
                self.halt()
            self.open = ask["job"]
        elif what == "fill":
            self.fill(ask.get("name"), ask.get("value"))
            self.keep()
        elif what == "go":
            self.go(ask.get("with", ""))
        elif what == "stop":
            self.halt()
        elif what == "chart":                     # the same readings on the bench's own page, with all its charts
            if not self.rows:
                raise ValueError("nothing measured yet")
            self.bench.live, self.bench.live_at, self.bench.kind = list(self.rows), self.rows_at, ""
            self.bench.over = [self.rows[0][0] / 1e6, self.rows[-1][0] / 1e6]
            self.bench.face = "bench"
        else:
            raise ValueError("open, fill, go, stop or chart")

    def halt(self):
        self.stop = True
        self.bench.stop.set()

    def go(self, part):
        name = self.open
        if name not in JOBS:
            raise ValueError("open a job first")
        if self.running or self.bench.doing:
            raise ValueError("it is still measuring")
        if name == "setup":
            step, ohm = (part or self.step()[0]), self.bench.set_ohm if "known" in self.bench.steps else 50.0
            if step == "proof":
                self.bench.sweep(2e6, 30e6, 57, False, 4, True)
            else:
                self.bench.set_step(step, ohm)
            return
        if not self.bench.pico:
            raise ValueError("no Pico: " + (self.bench.trouble or "still looking for it"))
        if name != "listen" and not len(self.bench.grid):
            raise ValueError("set it up first: OPEN, SHORT and the resistor")
        work = getattr(self, f"_{name}")
        self.stop = False

        def job():
            self.running = name
            self.bench.changed(doing="job", part=0.0)
            try:
                work(part)
            except Stopped:
                if not self.answers.get(name):
                    self.say(name, None)
            except Told as e:
                self.say(name, {"big": "", "headline": loud(str(e)), "label": "NOT YET", "word": "", "tone": "poor", "facts": [], "say": []})
            finally:
                self.running = ""
        self.running = name
        self.bench.jobs.put(job)

    def say(self, name, answer):
        self.answers[name] = answer and answer | {"at": time.strftime("%H:%M:%S")}
        self.bench.changed()

    # ---- measuring
    def measure(self, low, high, points, care=1, keep=True):
        got = {}

        def each(rows):
            for f, m, over in rows:
                g = self.bench.plug(f, m)
                if g is not None:
                    got[f] = (f, g, float(over))
        if not self.bench._measure(np.linspace(max(low, 1e6), min(high, 54e6), points), care, each) or self.stop:
            raise Stopped
        rows = [got[f] for f in sorted(got)]
        if not rows:
            raise Told("no tone can be made there")
        if keep:
            self.rows, self.rows_at = rows, time.strftime("%Y-%m-%d %H:%M:%S")
        return rows

    @staticmethod
    def chart(rows, low=None, high=None, target=None):
        return {"kind": "swr", "rows": [[round(f / 1e6, 4), round(sums.swr(g), 3)] for f, g, *_ in rows], "band": [low, high], "target": target}

    def _check(self, _):
        mhz = self.target()
        low, high, _ = BANDS.get(self.given["band"], (mhz * 0.98, mhz * 1.02, mhz))
        room = max(0.10 * mhz, 0.6 * (high - low))
        rows = self.measure((low - room) * 1e6, (high + room) * 1e6, 61)
        two = [(f, g) for f, g, _ in rows]
        j, wide = sums.judged(two, mhz * 1e6, (low * 1e6, high * 1e6)), None
        if j["wider"] and j["swr"] > 1.5:                                                # no dip near: look further out for it
            wide = self.measure(0.5 * mhz * 1e6, 1.8 * mhz * 1e6, 81, keep=False)
            further = sums.judged([(f, g) for f, g, _ in wide], mhz * 1e6)
            j["hint"], j["wider"] = further["hint"] if further else None, further["wider"] if further else True
        b, say = sums.best(two), []
        said = {"big": swr_words(j["swr"]), "word": j["word"], "tone": tone_of(j["squares"]), "squares": j["squares"], "label": f"SWR AT {mhz:g} MHz", "swr": j["swr"]}
        if j["hint"]:
            h = j["hint"]
            say.append({"text": f"{'SHORTEN' if h['do'] == 'SHORTEN' else 'LENGTHEN'} {h['percent']} %", "small": f"its best spot lies {h['khz']:.0f} kHz {'below' if h['side'] == 'below' else 'above'}", "tone": "fair"})
        elif j["swr"] < 1.5:
            say.append({"text": "LEAVE IT", "small": "it is right there", "tone": "good"})
        elif sums.no_match(wide or rows):
            say.append({"text": "NO MATCH ANYWHERE NEAR", "small": f"nowhere under 10 from {(wide or rows)[0][0] / 1e6:.1f} to {(wide or rows)[-1][0] / 1e6:.1f} MHz: WHAT IS THIS may tell more", "tone": "poor"})
        else:
            say.append({"text": "CUTTING WILL NOT DO IT", "small": "its best spot is here already: FIX IT says what to add", "tone": "fair"})
        facts = [["best spot", f"{swr_words(b['swr'])} at {b['mhz']:.3f} MHz" if not sums.no_match(rows) else "none"], ["the antenna there", z_words(j["r"], j["x"])],
                 ["under 2:1", f"{(b['to'] - b['from']) * 1000:.0f} kHz wide" + (" at least" if rows[0][0] / 1e6 >= b["from"] or rows[-1][0] / 1e6 <= b["to"] else "") if b["under2"] else "nowhere"],
                 ["at the band's ends", " and ".join("--" if e is None else swr_words(e) for e in j["edges"])], ["comes back", f"{100 * 10 ** (-j['loss_db'] / 10):.0f} % of the power"]]
        off = self.bench.unsure(rows, mhz * 1e6)
        if j["swr"] < 20:
            facts.append(["may be off by", f"{off:.2f}"])
        self.say("check", said | {"facts": facts, "say": say + self._heard(rows), "chart": self.chart(rows, low, high, mhz)})

    def _heard(self, rows):
        """A station on our own tones, when the Pico can listen: told, for it spoils the reading."""
        if self.bench.vitals.get("program", 0) < LISTENS:
            return []
        paces = {}                                # one listening at a pace tells it for all tones that are looked at with that pace
        for f, _, _, ticks in self.bench.last_plan:
            paces.setdefault(ticks, []).append(f)
        some = sorted(paces, key=lambda t: -len(paces[t]))[:24]
        bad = []
        for ticks, looks in zip(some, self.bench.device.silent(some)):
            bad += [(share, f / 1e6) for f in paces[ticks] if (share := ear.disturbance(looks, f, ticks, 1500)) > 0.01]
        if not bad:
            return []
        share, mhz = max(bad)
        return [{"text": "A STATION COMES IN", "small": f"near {mhz:.2f} MHz, {100 * share:.0f} % as strong as our tone: the reading there may be off by about as much. LISTEN shows it", "tone": "poor"}]

    def _bands(self, _):
        out = []
        for name, (low, high, _) in BANDS.items():
            wide = max(high - low, 0.1)
            rows = self.measure((low - 0.1 * wide) * 1e6, (high + 0.1 * wide) * 1e6, 13, keep=False)
            two = [(f, g) for f, g, _ in rows]
            b = sums.best(two)
            squares, word = sums.rating(b["swr"])
            out.append({"name": name, "squares": squares, "tone": tone_of(squares), "text": f"{swr_words(b['swr'])} at {b['mhz']:.3f}" if squares else "no match", "do": {"job": "check", "band": name}})
            fit = [r["name"] for r in out if r["squares"] >= 3]
            self.say("bands", {"big": str(len(fit)), "label": "BANDS IT FITS" if len(fit) != 1 else "BAND IT FITS", "word": "", "tone": "good" if fit else "poor", "list": out,
                               "say": [] if len(out) < len(BANDS) else [{"text": ", ".join(fit) or "NONE", "small": "under 2:1 somewhere in the band" if fit else "WHAT IS THIS may tell what it is", "tone": "good" if fit else "poor"}]})

    def _trim(self, _):
        mhz, began, line, best, jumps, was = self.target(), time.monotonic(), [], None, 0, None
        tone = self.bench.plan([mhz * 1e6])
        while not self.stop and not self.bench.stop.is_set():
            f, m, over = next(iter(self.bench.device.rows(tone, 4)))
            g = self.bench.plug(f, m)
            v, z = sums.swr(g), sums.impedance(g)
            jumps += was is not None and abs(g - was) > max(0.12, 6 * self.bench.off(f, g, over))                    # so much from one look to the next: no hand cuts so fast
            was = g
            line = line[-239:] + [[round(time.monotonic() - began, 1), round(v, 3)]]
            best = v if best is None else min(best, v)
            squares, word = sums.rating(v)
            way = "" if abs(z.imag) < 8 or abs(z) > 5000 else "like a coil: too long for this frequency" if z.imag > 0 else "like a capacitor: too short for this frequency"
            self.say("trim", {"big": swr_words(v), "swr": round(v, 3), "word": word, "tone": tone_of(squares), "squares": squares, "label": f"SWR AT {f / 1e6:.3f} MHz", "live": True,
                              "facts": [["the best so far", swr_words(best)], ["the antenna there", z_words(z.real, z.imag)], ["it acts", way or "right in tune"], ["jumps", str(jumps)]],
                              "say": [{"text": "IT JUMPS", "small": "a loose contact: move one plug or joint after the other and see which one makes it jump", "tone": "poor"}] if jumps >= 4 else [], "chart": {"kind": "time", "rows": line}})
            if time.monotonic() - self.bench.asked > 5:
                self.bench._ask_how_it_is()
            if time.monotonic() - began > LONGEST_TRIM:
                self.answers["trim"] |= {"live": False, "say": [{"text": "STOPPED BY ITSELF", "small": "after 3 minutes, so that it does not send on and on: GO begins again", "tone": "fair"}]}
                self.bench.changed()
                return
            time.sleep(0.05)
        if self.answers.get("trim"):
            self.answers["trim"]["live"] = False
            self.bench.changed()

    def _what(self, _):
        rows = self.measure(1e6, 54e6, 161)
        first, bad = [(f, g) for f, g, _ in rows], None
        if detective.ragged(first):                                                  # looked at once more: a loose clip reads differently each time, a long cable does not
            bad = detective.loose(first, [(f, g) for f, g, _ in self.measure(1e6, 54e6, 161, keep=False)])
        got = bad or detective.told(first, None)
        self.say("what", {"big": "", "headline": loud(got["what"]), "label": "IT IS MOST LIKELY", "word": "", "tone": "poor" if bad else "good", "lines": [{"text": t, "sure": how} for t, how in got["lines"]], "facts": [], "say": [], "chart": self.chart(rows)})

    def _fix(self, part):
        mhz = self.target()
        rows = self.rows if part == "same" and self.rows and self.rows[0][0] <= 0.9 * mhz * 1e6 and self.rows[-1][0] >= 1.1 * mhz * 1e6 else self.measure(0.55 * mhz * 1e6, 1.8 * mhz * 1e6, 101)
        stand, ways = fixit.recipes([(f, g) for f, g, _ in rows], mhz)
        squares, word = sums.rating(stand["swr"])
        if not ways:
            say = [{"text": "NOTHING TO MEND" if stand["swr"] < 1.5 else "NO WAY FOUND", "small": "it fits as it is" if stand["swr"] < 1.5 else "with one or two of the parts at hand. A real antenna tuner would", "tone": "good" if stand["swr"] < 1.5 else "poor"}]
        else:
            say = [{"text": f"THE MISFIT COSTS {stand['lost_db']:.1f} dB", "small": "for listening that hardly matters below 30 MHz: the noise of the air is lost with it" if stand["lost_db"] < 6 else "", "tone": "fair"}]
        self.say("fix", {"big": swr_words(stand["swr"]), "label": f"SWR AT {mhz:g} MHz NOW", "word": word, "tone": tone_of(squares), "squares": squares, "facts": [["the antenna there", z_words(stand["r"], stand["x"])]], "say": say,
                         "ways": [{"title": w["title"], "then": swr_words(w["swr"]), "tone": tone_of(sums.rating(w["swr"])[0]), "how": w["how"] + ([f"Good from {w['wide'][0]:.2f} to {w['wide'][1]:.2f} MHz."] if w.get("wide") else [])} for w in ways]})

    def _hold(self, part):
        """The same antenna twice: untouched, then with a hand round its cable. What changes runs on the cable's outside."""
        mhz = self.target()
        rows = self.measure(0.85 * mhz * 1e6, 1.15 * mhz * 1e6, 41, care=2)
        base = {"label": f"ROUND {mhz:g} MHz", "word": "", "facts": [], "chart": self.chart(rows, None, None, mhz)}
        if part != "held":
            self.free = rows
            self.say("hold", base | {"big": "", "headline": "NOW HOLD THE CABLE", "tone": "plain", "say": [{"text": "A HAND ROUND IT, A FOOT OR TWO FROM THE ANTENNA", "small": "keep it there and press HAND ON IT", "tone": "plain"}]})
            return
        if not self.free or abs(self.free[0][0] / rows[0][0] - 1) > 0.01:
            raise Told("first the reading with no hand on it")
        far = [(abs(g - was), f, sums.swr(was), sums.swr(g)) for f, g, _ in rows if (was := sums.at([(a, b) for a, b, _ in self.free], f)) is not None]
        most, f, before, after = max(far)
        doubt = float(np.median([self.bench.off(f, g, over) for f, g, over in rows]))
        moved = float(np.median([x[0] for x in far]))
        good = moved < max(0.03, doubt)
        self.say("hold", base | {"big": "", "headline": "THE CABLE IS ONLY A CABLE" if good else "THE CABLE IS PART OF THE ANTENNA", "tone": "good" if good else "poor",
                                 "facts": [["moved most", f"at {f / 1e6:.2f} MHz, SWR {swr_words(before)} to {swr_words(after)}"], ["moved in the middle", f"{100 * moved:.1f} % of the wave"]],
                                 "say": [{"text": "NOTHING TO DO" if good else "IT WANTS A CHOKE", "small": "your hand changes nothing worth telling" if good else "current runs on the cable's outside: every reading, and the noise it hears, change with where the cable lies. Some turns of the cable itself through or round ferrite, right at the antenna", "tone": "good" if good else "fair"}]})

    def _cable(self, _):
        rows = self.measure(1e6, 54e6, 161)
        feet, kind, speed = self.given["feet"], self.given["type"], self.speed()
        c = cable.look([(f, g) for f, g, _ in rows], speed, feet, self.cable_ohm())
        if c["kind"] == "ended":
            self.say("cable", {"big": "", "headline": "NOTHING COMES BACK", "label": "THE CABLE", "word": "", "tone": "fair", "facts": [], "say": [{"text": "TAKE OFF WHAT IS AT ITS FAR END", "small": "a 50 ohm part or an antenna there swallows the wave; the far end must be open or shorted", "tone": "fair"}]})
            return
        if c["kind"] == "odd":
            self.say("cable", {"big": "", "headline": "THAT IS NO CABLE", "label": "THE CABLE", "word": "", "tone": "fair", "facts": [], "chart": {"kind": "echo", "rows": c["echo"]},
                               "say": [{"text": "AN ANTENNA, OR PARTS", "small": "it does not read like a cable with an open or a shorted far end: WHAT IS THIS tells more", "tone": "fair"}]})
            return
        said = {"big": f"{c['feet']:.1f}" if c.get("feet") else "--", "unit": "ft", "label": "THE CABLE'S LENGTH", "word": {"open": "OPEN END", "shorted": "SHORTED END"}.get(c.get("end"), "") if c["kind"] == "cable" else "MIXED", "tone": "good"}
        facts, say = [], []
        if c["kind"] == "cable":
            if "leads" in c:                                                             # what its ohms and its loss are cannot be told well behind them
                inches = detective.loop_inches(c["leads"])
                facts += [["wire before it", f"about {detective.long(inches)}, not counted"], ["late, one way", f"{c['late_ns']:.1f} ns"]]
                say.append({"text": "CLIP LEADS TAKEN OUT", "small": f"about {detective.long(inches)} of plain wire comes before the cable. The length is without it, right within half a foot or so; truest is the cable right on the two wires", "tone": "fair"})
            else:
                facts += [["ohms", f"{c['ohm']:.0f}"], ["lost one way", f"{c['loss_10']:.2f} dB at 10 MHz, {c['loss_10'] * 5 ** 0.5:.2f} at 50"], ["late, one way", f"{c['late_ns']:.1f} ns"]]
            new = cable.loss(kind, 10, c["feet"]) if kind in cable.TYPES and "leads" not in c else None
            if new and c["feet"] > 10 and kind != "not known":
                worse = c["loss_10"] / new
                facts.append(["new it would lose", f"{new:.2f} dB at 10 MHz"])
                if worse > 1.8 and c["loss_10"] - new > 0.15:
                    say.append({"text": "IT LOSES TOO MUCH", "small": f"{worse:.1f} times what a new {kind} does: old, wet, or another kind", "tone": "poor"})
            if feet:
                off = c["feet"] - feet
                if abs(off) < max(1.0, 0.04 * feet):
                    say.insert(0, {"text": "WHOLE", "small": f"it ends where it should, at {feet:g} feet", "tone": "good"})
                elif off < 0:
                    say.insert(0, {"text": f"BROKEN {c['feet']:.0f} FEET FROM HERE", "small": f"{'cut: the wire is open there' if c['end'] == 'open' else 'squashed or wet: middle and braid touch there'}, of {feet:g} feet", "tone": "poor"})
                    said["tone"] = "poor"
                else:
                    say.insert(0, {"text": "LONGER THAN SAID", "small": f"or it is a faster kind: {feet:g} feet would mean a speed of {c['speed']:.2f}" + (f", like {', '.join(near)}" if (near := cable.nearest_type(c["speed"], c["ohm"])) else ""), "tone": "fair"})
            if c.get("weak"):
                say.append({"text": f"A WEAK SPOT NEAR {c['weak'][0]:.0f} FEET", "small": f"{100 * c['weak'][1]:.0f} % comes back from there: a plug, a joint, a kink or water", "tone": "fair"})
        else:
            say.append({"text": "MORE THAN ONE THING COMES BACK", "small": "from " + ", ".join(f"{a:.0f} feet ({100 * b:.0f} %)" for a, b in c["spots"][:4]) + ": take off what is at the far end, or look for damage there", "tone": "fair"})
            said["tone"] = "fair"
        if not feet and c["kind"] == "cable":
            say.append({"text": "HOW LONG IS IT REALLY?", "small": "fill that in, and it tells whether the cable is whole, or how fast it is", "tone": "plain"})
        self.say("cable", said | {"facts": facts + [["reckoned as", f"{kind}, speed {speed:.2f}"]], "say": say, "chart": {"kind": "echo", "rows": c["echo"], "end": c.get("feet")}, "speed": c.get("speed") if said["tone"] != "poor" else None})       # a cut cable tells nothing of its speed

    def _ohms(self, part):
        if part not in ("open", "shorted"):
            raise Told("far end open, or far end shorted")
        rows = self.measure(1e6, 54e6, 161)
        self.ends[part] = [(f, g) for f, g, _ in rows]
        done, facts, say = self.ends, [["far end open", "read" if "open" in self.ends else "still to do"], ["far end shorted", "read" if "shorted" in self.ends else "still to do"]], []
        got = cable.look(self.ends[part], self.speed(), self.given["feet"], self.cable_ohm())
        if got["kind"] == "cable" and got["end"] != part:
            say.append({"text": f"THAT READS {got['end'].upper()}", "small": f"the far end should be {part} for this step", "tone": "poor"})
        two = cable.ohms(done["open"], done["shorted"]) if len(done) == 2 else None
        said = {"big": "--", "unit": "\u03a9", "label": "THE CABLE'S OHMS", "word": "", "tone": "fair"}
        if two:
            ohm, wander, many, low, high = two
            said |= {"big": f"{ohm:.0f}", "tone": "good", "word": "50 OHM CABLE" if abs(ohm - 50) < 5 else "75 OHM CABLE" if abs(ohm - 75) < 6 else ""}
            facts.append(["taken from", f"{many} tones, {low / 1e6:.0f} to {high / 1e6:.0f} MHz, within {100 * wander:.0f} %"])
        elif got["kind"] == "cable":
            said |= {"big": f"{got['ohm']:.0f}", "word": "FROM ONE END ONLY"}
        if got.get("speed"):
            near = cable.nearest_type(got["speed"], got.get("ohm"))
            facts.append(["how fast", f"{got['speed']:.2f} of light" + (f", like {', '.join(near)}" if near else "")])
        elif got["kind"] == "cable":
            say.append({"text": "HOW LONG IS IT?", "small": "fill that in, and it tells how fast the cable is", "tone": "plain"})
        self.say("ohms", said | {"facts": facts, "say": say, "speed": got.get("speed")})

    def _listen(self, _):
        if self.bench.vitals.get("program", 0) < LISTENS:
            self.say("listen", {"big": "", "headline": "THIS PICO CANNOT LISTEN YET", "label": "", "word": "", "tone": "fair", "facts": [], "say": [{"text": "PLUG IT INTO THIS PC, PRESS NEW PROGRAM", "small": "on the bench's own page; after that it listens over the Wi-Fi too", "tone": "fair"}]})
            return
        heard = []
        for k, t in enumerate(ear.PACES):
            if self.stop:
                raise Stopped
            heard.append((self.bench.device.silent([t])[0], t))
            self.bench.changed(part=(k + 1) / (len(ear.PACES) + 1))
        found, hiss = ear.stations(heard)
        level = [float(ear.split(h).mean()) for h, _ in heard]
        sure = [s for s in found if s["sure"]]
        say = []
        if not 300 < np.mean(level) < 3800:
            say.append({"text": "THE WIRES LIE AT ONE END OF THE CONVERTER", "small": "it hears only half of every wave now: read with care", "tone": "poor"})
        if found and found[0]["steps"] > 15:
            say.append({"text": "LOUD ENOUGH TO SPOIL A READING", "small": f"{found[0]['volts'] * 1000:.0f} thousandths of a volt: near {found[0]['mhz']:.2f} MHz measure carefully, or at night", "tone": "poor"})
        self.say("listen", {"big": str(len(sure)), "label": "STATIONS IT IS SURE OF" if len(sure) != 1 else "STATION IT IS SURE OF", "word": "" if found else "QUIET", "tone": "good" if not say else "fair", "say": say or [{"text": "NOTHING SPOILS OUR READINGS" if found else "NOTHING LOUD COMES IN", "small": "its ear is dull: only strong ones show", "tone": "good"}],
                            "list": [{"name": f"{s['mhz']:.3f} MHz", "tone": "good" if s["sure"] else "plain", "text": f"{s['volts'] * 1000:.1f} mV", "small": (s["name"] or "no known band") + ("" if s["sure"] else ", not sure") + (f"; or {s['or'][0]:.3f}" if s["or"] and not s["name"] else "")} for s in found],
                            "facts": [["its own hiss", f"{hiss * ear.VOLTS * 1000:.2f} mV"]]})

    # ---- setting it up, step by step
    def step(self):
        """-> (what comes next, what is wrong with the last one)."""
        at, wrong = self.bench.set_at, self.bench.health()
        if "open" not in at:
            return "open", ""
        if "short" not in at or at["short"] < at["open"]:
            return "short", ""
        if wrong.startswith("OPEN and SHORT"):
            return "short", "That reads like the OPEN: a wire is loose, or the short is not touching."
        if "known" not in at or at["known"] < at["short"]:
            return "known", ""
        if wrong:
            return "known", wrong + "."
        return "proof", ""

    def setup(self):
        now, wrong = self.step()
        b, order = self.bench, ("open", "short", "known", "proof")
        words = {"open": ("TAKE EVERYTHING OFF THE PLUG", "nothing may touch it"), "short": ("JOIN MIDDLE AND OUTSIDE", "a short bare wire, right on the plug, both ends touching well"),
                 "known": (f"PUT THE RESISTOR ON: {b.set_ohm:g} OHM", "short legs, in the very same place; its size is set on the bench's own page"), "proof": ("PUT ONE 100 OHM ON", "it must read 2.00")}
        steps = [{"name": {"open": "OPEN", "short": "SHORT", "known": "RESISTOR", "proof": "PROOF"}[s], "text": "now" if s == now else (b.set_at[s][5:16] if s in b.set_at else "") if s != "proof" else ("" if b.proof is None else sums.proof_words(b.proof)),
                  "tone": "fair" if s == now else "good" if s in b.set_at or s == "proof" and b.proof is not None else "plain"} for s in order]
        right = b.proof is not None and abs(b.proof - 2) < 0.1
        done = now == "proof" and right
        return {"big": "", "headline": "SET AND PROVED" if done else words[now][0], "label": "DONE" if done else f"STEP {order.index(now) + 1} OF 4", "word": "", "tone": "good" if done else "plain", "facts": [],
                "say": ([{"text": "CHECK THE PART", "small": wrong, "tone": "poor"}] if wrong else []) + ([{"text": "THE PROOF DOES NOT FIT", "small": f"it read {sums.proof_words(b.proof)} where 2.00 was due", "tone": "poor"}] if b.proof is not None and not right else [])
                + ([] if done else [{"text": "THEN PRESS MEASURE", "small": words[now][1], "tone": "plain"}]), "steps": steps, "go": now}

    # ---- what the page draws
    def state(self):
        name = self.open
        out = {"open": name, "running": self.running, "menu": [{"job": k, "name": n, "hint": h} for k, (n, h) in JOBS.items()], "can_listen": self.bench.vitals.get("program", 0) >= LISTENS}
        if not name:
            return out
        bands = {"name": "band", "label": "band", "kind": "pick", "value": self.given["band"], "of": [*BANDS] + (["MY OWN"] if self.given["band"] == "MY OWN" else [])}
        target = {"name": "target", "label": "my frequency", "kind": "number", "value": self.target(), "unit": "MHz"}
        kinds = {"name": "type", "label": "kind", "kind": "pick", "value": self.given["type"], "of": [*cable.TYPES] + (["my own"] if self.given["speed"] else [])}
        feet = {"name": "feet", "label": "its real length", "kind": "number", "value": self.given["feet"], "unit": "feet, if known"}
        asks = {"check": [bands, target], "fix": [bands, target], "trim": [bands, target], "hold": [bands, target], "cable": [kinds, feet], "ohms": [feet]}.get(name, [])
        answer = self.setup() if name == "setup" else self.answers.get(name)
        go = {"text": "MEASURE", "do": {"do": "go"}}
        keys = [go]
        if name == "trim":
            go["text"] = "GO"
        elif name == "listen":
            go["text"] = "LISTEN"
        elif name == "ohms":
            keys = [{"text": "FAR END OPEN", "do": {"do": "go", "with": "open"}}, {"text": "FAR END SHORTED", "do": {"do": "go", "with": "shorted"}}]
        elif name == "hold":
            keys = [{"text": "NO HAND ON IT", "do": {"do": "go", "with": "free"}}, {"text": "HAND ON IT", "do": {"do": "go", "with": "held"}}]
        elif name == "setup":
            go["do"] = {"do": "go", "with": answer["go"]}
        if name in ("cable", "ohms") and answer and 0.3 <= (answer.get("speed") or 0) <= 1:
            keys.append({"text": f"KEEP SPEED {answer['speed']:.2f}", "do": {"do": "fill", "name": "speed", "value": round(answer["speed"], 3)}, "also": {"do": "fill", "name": "type", "value": "my own"}})
        if name in ("check", "what", "fix") and answer and self.rows:
            keys.append({"text": "CHARTS", "do": {"do": "chart"}})
        if name == "check" and answer and answer.get("swr", 0) >= 1.5:
            keys.append({"text": "FIX IT", "do": {"do": "open", "job": "fix"}, "also": {"do": "go"}})
        return out | {"title": JOBS[name][0], "hint": JOBS[name][1], "asks": asks, "keys": keys, "answer": answer}
