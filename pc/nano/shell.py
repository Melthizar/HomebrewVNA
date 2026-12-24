"""The real unit's plain words (what programs send it over USB, and what a .cmd file on its card holds), understood by ours: `sweep 7000000 7300000`, `trace 0 swr`, `marker 1 50`.

Not all of them: those that set the unit, and those that ask for the readings. Another word gets the real one's answer, a question mark.

Code written by Anthropic's Claude Opus.
"""
from . import say, traces

SPANS = ("start", "stop", "center", "span", "cw", "step", "var")
WAYS = {"impulse": "impulse", "step": "step", "bandpass": "bandpass"}
WINDOWS = {"minimum": "MINIMUM", "normal": "NORMAL", "maximum": "MAXIMUM"}


def pairs(s):
    return "\r\n".join(f"{c.real:f} {c.imag:f}" for c in s)


def sweep(u, a):
    p = u.p
    if not a:
        return f"{p['f0']} {p['f1']} {p['points']}"
    if a[0] in SPANS and len(a) == 2:
        u.set_freq(a[0], say.value(a[1]))
        return ""
    if not all(w.isdigit() for w in a) or len(a) > 3:
        return "usage: sweep {start(Hz)} [stop(Hz)] [points]\r\n\tsweep {" + "|".join(SPANS) + "} {freq(Hz)}"
    n = [int(w) for w in a] + [0, 0]
    if n[0]:
        u.set_freq("start", n[0])
    if n[1]:
        u.set_freq("stop", n[1])
    if n[2]:
        u.set_points(n[2])
    return ""


def trace(u, a):
    rows = u.p["traces"]
    one = lambda n: f"{n} {traces.KINDS[rows[n]['kind']].name} S{rows[n]['ch'] + 1}1 {rows[n]['scale']:f} {rows[n]['ref']:f}"
    if not a:
        return "\r\n".join(one(n) for n in range(4) if rows[n]["on"])
    if a[:2] == ["all", "off"]:
        for t in rows:
            t["on"] = False
        u.p["trace"] = None
        return ""
    if a[0] not in "0123" or len(a[0]) != 1:
        return "trace {0|1|2|3|all} [" + "|".join(traces.KINDS) + "] [src]"
    n = int(a[0])
    if len(a) == 1:
        return one(n)
    t, what = rows[n], a[1]
    if what == "off":
        t["on"] = False
        u.p["trace"] = next((k for k, o in enumerate(rows) if o["on"]), None)
    elif what in traces.KINDS:
        if t["kind"] != what:
            t.update(kind=what, scale=traces.KINDS[what].scale, ref=traces.KINDS[what].ref)
        if len(a) > 2 and a[2] in ("0", "1"):
            t["ch"] = int(a[2])
        t["on"], u.p["trace"] = True, n
    elif what in traces.MARKS:
        t["mark"] = what
    elif what == "scale" and len(a) > 2 and say.value(a[2]):
        t["scale"] = say.value(a[2])
    elif what == "refpos" and len(a) > 2:
        t["ref"] = say.value(a[2])
    else:
        return "?"
    return ""


def marker(u, a):
    rows = u.p["markers"]
    if not a:
        return "\r\n".join(f"{n + 1} {m['at']} {m['f']}" for n, m in enumerate(rows) if m["on"])
    if a[0] in ("on", "off"):
        for m in rows:
            m["on"] = a[0] == "on"
        u.p["marker"] = 0 if a[0] == "on" else None
        u._check_markers()
        return ""
    if not a[0].isdigit() or not 1 <= int(a[0]) <= 8:
        return "marker [n] [on|off|{index}]"
    n = int(a[0]) - 1
    if len(a) > 1 and a[1] == "off":
        rows[n]["on"] = False
        u.p["marker"] = None if u.p["marker"] == n else u.p["marker"]
    else:
        rows[n]["on"], u.p["marker"] = True, n
        if len(a) > 1 and a[1].isdigit():
            u.put_marker(n, int(a[1]))
    u._check_markers()
    return "" if len(a) > 1 else f"{n + 1} {rows[n]['at']} {rows[n]['f']}"


def cal(u, a):
    if not a:
        return " ".join(sorted(u.cal.have) + (["cal'ed"] if u.cal.apply else []))
    if a[0] in ("load", "open", "short", "thru", "isoln"):
        u.collect(a[0])
    elif a[0] == "done":
        u.cal.done() if u.cal.kind != "bench" and u.cal.points else None
        u.work()
    elif a[0] in ("on", "off"):
        u.cal.apply = a[0] == "on" and bool(u.cal.terms)
        u.work()
    elif a[0] == "reset":
        u.cal_reset()
    else:
        return "usage: cal [load|open|short|thru|isoln|done|on|off|reset]"
    return ""


def transform(u, a):
    for w in a:
        if w in ("on", "off"):
            if u.p["time"] != (w == "on"):
                u.time_view()
        elif w in WAYS:
            u.p["func"] = w
        elif w in WINDOWS:
            u.p["window"] = WINDOWS[w]
        else:
            return "usage: transform {on|off|impulse|step|bandpass|minimum|normal|maximum} [...]"
    u.work()
    return ""


def place(u, a, do):
    if len(a) != 1 or not a[0].isdigit() or int(a[0]) >= u.look.places:
        return f"usage: 0..{u.look.places - 1}"
    mode, stack = u.mode, list(u.stack)
    do(int(a[0]))
    u.mode, u.stack = mode, stack
    return ""


def number(u, a, get, put):
    if not a:
        return f"{get():f}"
    put(say.value(a[-1]))
    u.work()
    return ""


def bandwidth(u, a):
    if a and a[0].isdigit():
        u.setup(bw=min((4000, 2000, 1000, 333, 100, 30), key=lambda b: abs(b - int(a[-1]))))
        return ""
    return f"bandwidth {u.c['bw']}Hz"


def run(u, line):
    """One line -> what the unit answers ('' for done)."""
    words = line.strip().lower().split()
    if not words or words[0].startswith("#"):
        return ""
    name, a = words[0], words[1:]

    def edelay():                                # in millionths of a millionth of a second
        if not a:
            return f"{u.p['edelay'][0] * 1e12:f}"
        u.p["edelay"][a[0] == "s21"] = say.value(a[-1]) * 1e-12
        u.work()
        return ""
    known = {
        "sweep": lambda: sweep(u, a), "trace": lambda: trace(u, a), "marker": lambda: marker(u, a), "cal": lambda: cal(u, a), "transform": lambda: transform(u, a), "bandwidth": lambda: bandwidth(u, a),
        "pause": lambda: u.pause(True) or "", "resume": lambda: u.pause(False) or "", "save": lambda: place(u, a, u.save), "recall": lambda: place(u, a, u.recall), "edelay": edelay,
        "s21offset": lambda: number(u, a, lambda: u.p["s21off"], lambda v: u.set(s21off=v)), "smooth": lambda: u.setup(smooth=max(0, min(8, int(say.value(a[0]))))) or "" if a else str(u.c["smooth"]),
        "frequencies": lambda: "\r\n".join(f"{f:.0f}" for f in u.f), "data": lambda: pairs(u.s21 if a[:1] == ["1"] else u.s11), "vbat": lambda: f"{1000 * (u.bench.about().get('volts') or 0):.0f} mV",
        "version": lambda: "Homebrew VNA", "info": lambda: f"Board: Homebrew VNA, works like a NanoVNA-{u.look.name}", "help": lambda: "There are all commands\r\n" + " ".join(known),
    }
    return known[name]() if name in known else f"{name}?"
