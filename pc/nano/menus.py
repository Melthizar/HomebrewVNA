"""The menus and the keypad: which keys there are, in the real one's order, and what each does to the unit (unit.py).

A menu is a function that gives its keys as they stand now: words, a small box in front (on, off, ring, dot, auto), a colour, what a tap does. After \\v the words are a
value, in the link colour. BACK is put under every menu but the first.

Code written by Anthropic's Claude Opus.
"""
from dataclasses import dataclass
from typing import Callable

from . import say, traces

ROWS = traces.ROWS


@dataclass
class Key:
    words: str
    do: Callable
    icon: str | None = None
    colour: str = "menu"


def tick(on):
    return "on" if on else "off"


def sub(u, words, name):
    return Key(words, lambda: u.push(name))


def choice(words, on, do):
    return Key(words, do, "dot" if on else "ring")


def top(u):
    return [sub(u, "DISPLAY", "display"), sub(u, "MARKER", "marker"), sub(u, "STIMULUS", "stimulus"), sub(u, "CALIBRATE", "cal"), sub(u, "RECALL", "recall"),
            Key("MEASURE", lambda: u.push(measure_name(u))), sub(u, "SD CARD", "sd"), sub(u, "CONFIG", "config"),
            Key(("PAUSE" if u.sweeping else "RESUME") + "\nSWEEP", lambda: u.pause(u.sweeping), tick(not u.sweeping))]


# ---- DISPLAY
def display(u):
    t = u.active_trace()
    return [Key("TRACE", lambda: u.push("traces"), colour=f"t{u.p['trace']}" if t else "menu"), sub(u, "FORMAT\n S11 (REFL)", "s11"), sub(u, "FORMAT\n S21 (THRU)", "s21"),
            Key("CHANNEL\n \v" + ("" if not t else "S21 (THRU)" if t["ch"] else "S11 (REFL)"), u.other_channel), sub(u, "SCALE", "scale"), sub(u, "TRANSFORM", "transform"),
            sub(u, f"IF BANDWIDTH\n \v{u.c['bw']}Hz", "bandwidth"), sub(u, "DATA SMOOTH", "smooth")]


def trace_list(u):
    out = []
    for n, t in enumerate(u.p["traces"]):
        out.append(Key(f"TRACE {n}", lambda n=n: u.tap_trace(n), "on" if t["on"] and u.p["trace"] == n else None, f"t{n}" if t["on"] else "menu"))
    return out + [Key(("CLEAR" if u.stored is not None else "STORE") + " TRACE", u.store_trace)]


def format_key(u, kind, ch):
    t, k = u.active_trace(), traces.KINDS[kind]
    words = k.key
    if t and kind == "smith" and t["mark"] in (traces.MARKS_S21 if ch else traces.MARKS_S11):
        words = ("ADMIT" if t["mark"] in traces.ADMITTANCE else "SMITH") + "\n\v" + traces.MARKS[t["mark"]][0]
    return Key(words, lambda: u.format(kind, ch), "on" if t and t["kind"] == kind and t["ch"] == ch else None)


def formats(ch, kinds, more=None):
    return lambda u: [format_key(u, k, ch) for k in kinds] + ([sub(u, "→ MORE", more)] if more else [])


def marks(ch):
    def keys(u):
        t = u.active_trace()
        return [choice(traces.MARKS[m][0], bool(t) and t["mark"] == m, lambda m=m: u.mark_format(m)) for m in (traces.MARKS_S21 if ch else traces.MARKS_S11)]
    return keys


def scale(u):
    t = u.active_trace()
    if not t:
        nothing = lambda: None
        top_, bottom, each, ref, name, colour = Key("TOP", nothing), Key("BOTTOM", nothing), Key("SCALE", nothing), Key("REF POSITION", nothing), "TRACE", "menu"
    else:
        k, flat, one = traces.KINDS[t["kind"]], t["kind"] not in traces.ROUND, 1.0 if t["kind"] == "swr" else 0.0
        n = "n" if k.small else ""
        name, colour = f"TRACE {u.p['trace']}", f"t{u.p['trace']}"
        each = Key(f"SCALE\n \v{u.si(t['scale'], 4)}{k.unit}/Div", lambda: u.keypad(n + "scale"))
        if flat:
            top_ = Key(f"TOP\n \v{u.si((ROWS - t['ref']) * t['scale'] + one, 4)}{k.unit}", lambda: u.keypad(n + "top"))
            bottom = Key(f"BOTTOM\n \v{u.si(-t['ref'] * t['scale'] + one, 4)}{k.unit}", lambda: u.keypad(n + "bottom"))
            ref = Key(f"REF POSITION\n \v{u.si(t['ref'], 4)}", lambda: u.keypad("refpos"))
        else:
            top_, bottom, ref = Key("TOP", lambda: None), Key("BOTTOM", lambda: None), Key("REF POSITION", lambda: None)
    ch = t["ch"] if t else 0
    return [Key(name, u.next_trace, colour=colour), Key("AUTO SCALE", u.auto_scale), top_, bottom, each, ref,
            Key(f"E-DELAY S{ch + 1}1\n \v{u.si(u.p['edelay'][ch], 7)}s", lambda: u.keypad("edelay")), Key(f"S21 OFFSET\n \v{u.si(u.p['s21off'], 3)}dB", lambda: u.keypad("s21off")),
            u.switch("SHOW GRID\nVALUES", "show_grid"), u.switch("DOT GRID", "dot_grid")]


def transform(u):
    p = u.p
    way = lambda words, f: choice(words, p["func"] == f, lambda: u.set(func=f))
    after = {"MINIMUM": "NORMAL", "NORMAL": "MAXIMUM", "MAXIMUM": "MINIMUM"}
    return [Key("TRANSFORM\n" + ("ON" if p["time"] else "OFF"), u.time_view, "on" if p["time"] else None), way("LOW PASS\nIMPULSE", "impulse"), way("LOW PASS\nSTEP", "step"), way("BANDPASS", "bandpass"),
            Key(f"WINDOW\n \v{p['window']}", lambda: u.set(window=after[p["window"]])), Key(f"VELOCITY F.\n \v{p['vf']}%", lambda: u.keypad("vf"))]


def bandwidth(u):
    return [choice(f"{b} Hz", u.c["bw"] == b, lambda b=b: u.setup(bw=b)) for b in (4000, 2000, 1000, 333, 100, 30)]


def smooth(u):
    return [Key("SMOOTH\n \v" + ("Arith" if u.c["arith"] else "Geom") + " avg", lambda: u.setup(arith=not u.c["arith"])),
            choice("SMOOTH\nOFF", u.c["smooth"] == 0, lambda: u.setup(smooth=0))] + [choice(f"x{n}", u.c["smooth"] == n, lambda n=n: u.setup(smooth=n)) for n in (1, 2, 4, 5, 6)]


# ---- MARKER
def marker(u):
    return [sub(u, "SELECT\nMARKER", "markers"), Key("SEARCH\n \v" + ("MINIMUM" if u.c["search_min"] else "MAXIMUM"), u.search_other), Key("SEARCH\n ←LEFT", lambda: u.search_side(-1)),
            Key("SEARCH\n →RIGHT", lambda: u.search_side(1)), sub(u, "OPERATIONS", "marker_ops"), Key("TRACKING", lambda: u.set(track=not u.p["track"]), tick(u.p["track"]))]


def markers(u):
    out = [Key(f"MARKER {n + 1}", lambda n=n: u.tap_marker(n), "auto" if n == u.p["marker"] else "on" if m["on"] else None) for n, m in enumerate(u.p["markers"])]
    return out + [Key("ALL OFF", u.markers_off), Key("DELTA", lambda: u.set(delta=not u.p["delta"]), tick(u.p["delta"]))]


def marker_ops(u):
    return [Key(f"→ {w}", lambda w=w: u.from_marker(w)) for w in ("START", "STOP", "CENTER", "SPAN", "E-DELAY")]


# ---- STIMULUS
def stimulus(u):
    jog = "AUTO"
    if u.lever == "edelay":
        jog, pad = (u.si(u.p["var_delay"]) + "s" if u.p["var_delay"] else jog), "var_delay"
    else:
        jog, pad = (say.freq(u.p["var"], 3) + "Hz" if u.p["var"] else jog), "var"
    ask = lambda words, name: Key(words, lambda: u.keypad(name))
    return [ask("START", "start"), ask("STOP", "stop"), ask("CENTER", "center"), ask("SPAN", "span"), ask("CW FREQ", "cw"), ask(f"FREQ STEP\n \v{u.si(u.step())}Hz", "step"), ask(f"JOG STEP\n \v{jog}", pad),
            sub(u, f"SWEEP POINTS\n \v{u.p['points']}", "points")]


def points(u):
    return [Key(f"SET POINTS\n \v{u.p['points']}", lambda: u.keypad("points"))] + [choice(f"{n} point", u.p["points"] == n, lambda n=n: u.set_points(n)) for n in u.look.ready]


# ---- CALIBRATE, SAVE, RECALL
def cal(u):
    c = u.cal
    span = Key("RANGE", lambda: None)
    if c.have:
        span = Key(f"CAL: {c.points}p\n {u.si(c.low, 6)}Hz\n {u.si(c.high, 6)}Hz", u.back_to_calibrated, colour="menu" if u.cal_fits() else "joined")
    power = u.p["power"]
    return [sub(u, "CALIBRATE", "calop"), sub(u, "POWER  AUTO" if power == "auto" else f"POWER\v  {power}mA", "power"), sub(u, "SAVE", "save"), span, Key("RESET", u.cal_reset),
            Key("APPLY", u.cal_apply, tick(c.apply)), Key("ENHANCED\nRESPONSE", lambda: u.set(enhanced=not u.p["enhanced"]), tick(u.p["enhanced"]))]


def calop(u):
    read = lambda words, part: Key(words, lambda: u.collect(part), "on" if part in u.cal.have else None)
    return [read("OPEN", "open"), read("SHORT", "short"), read("LOAD", "load"), read("ISOLN", "isoln"), read("THRU", "thru"), Key("DONE", lambda: u.cal_done(True)), Key("DONE IN RAM", lambda: u.cal_done(False))]


def power(u):
    return [choice("AUTO", u.p["power"] == "auto", lambda: u.set(power="auto"))] + [choice(f"{n} mA", u.p["power"] == n, lambda n=n: u.set(power=n)) for n in (2, 4, 6, 8)]


def place_words(u, n):
    k = u.kept_place(n)
    return f"{u.si(k['p']['f0'], 6)}Hz\n{u.si(k['p']['f1'], 6)}Hz" if k else f"Empty {n}"


def save(u):
    return [Key("SAVE TO\n SD CARD", lambda: u.save_file("cal"))] + [Key(place_words(u, n), lambda n=n: u.save(n)) for n in range(u.look.places)]


def recall(u):
    return [Key("LOAD FROM\n SD CARD", lambda: u.browse("cal"))] + [Key(place_words(u, n), lambda n=n: u.recall(n), "on" if u.place == n else None) for n in range(u.look.places)]


# ---- MEASURE: while a job is on, only its own short menu
JOBS = {"none": "OFF", "lc": "L/C MATCH", "cable": "CABLE\n (S11)", "resonance": "RESONANCE\n (S11)", "shunt": "SHUNT LC\n (S21)", "series": "SERIES LC\n (S21)", "xtal": "SERIES\nXTAL (S21)",
        "filter": "FILTER\n (S21)"}


def measure_name(u):
    return {"none": "measure", "lc": "m_lc", "cable": "m_cable", "resonance": "m_resonance", "filter": "m_filter"}.get(u.p["measure"], "m_s21")


def job_keys(u, *names):
    def on(n):
        u.set(measure=n)
        u.stack[-1] = measure_name(u)
    return [choice(JOBS[n], u.p["measure"] == n, lambda n=n: on(n)) for n in names]


def m_cable(u):
    long = f"CABLE LENGTH\n \v{u.si(u.cable_length, 4)}m" if u.cable_length else "CABLE LENGTH"
    return job_keys(u, "none", "cable") + [Key(f"VELOCITY F.\n \v{u.p['vf']}%", lambda: u.keypad("vf")), Key(long, lambda: u.keypad("cable_length"))]


def m_s21(u):
    return job_keys(u, "none", "shunt", "series", "xtal") + [Key(f" Rl = \v{u.si(u.c['measure_r'], 4)}Ω", lambda: u.keypad("measure_r"))]


# ---- SD CARD
def sd(u):
    picture = "tif" if u.c["tiff"] else "bmp"
    return [sub(u, "LOAD", "sd_load"), Key("SAVE S1P", lambda: u.save_file("s1p")), Key("SAVE S2P", lambda: u.save_file("s2p")), Key("SCREENSHOT", lambda: u.save_file(picture)),
            Key("SAVE\nCALIBRATION", lambda: u.save_file("cal")), u.switch("AUTO NAME", "auto_name"), Key("IMAGE FORMAT\n \v" + ("TIFF" if u.c["tiff"] else "BMP"), lambda: u.setup(tiff=not u.c["tiff"]))]


def sd_load(u):
    picture = "tif" if u.c["tiff"] else "bmp"
    return [Key("LOAD\nSCREENSHOT", lambda: u.browse(picture)), Key("LOAD S1P", lambda: u.browse("s1p")), Key("LOAD S2P", lambda: u.browse("s2p")), Key("LOAD CAL", lambda: u.browse("cal"))]


# ---- CONFIG
def config(u):
    out = [Key("TOUCH CAL", lambda: u.show("touchcal")), Key("TOUCH TEST", lambda: u.show("touchtest")), sub(u, "EXPERT\nSETTINGS", "device"), Key("SAVE CONFIG", u.save_config),
           sub(u, "CONNECTION", "connection"), Key("VERSION", lambda: u.show("version"))]
    if u.look.dims:
        out.append(Key(f"BRIGHTNESS\n \v{u.c['bright']}%", lambda: u.show("bright")))
    return out + [sub(u, "DATE/TIME", "clock")]


def device(u):
    ask = lambda words, name: Key(words, lambda: u.keypad(name))
    return [ask(f"THRESHOLD\n \v{say.freq(u.c['threshold'], 6)}", "threshold"), ask(f"TCXO\n \v{say.freq(u.c['tcxo'], 6)}", "tcxo"), ask(f"VBAT OFFSET\n \v{u.c['vbat']}mV", "vbat"),
            sub(u, f"IF OFFSET\n \v{u.c['if_off']}Hz", "offset"), u.switch("REMEMBER\nSTATE", "remember"), u.switch("FLIP\nDISPLAY", "flip"), sub(u, "→DFU", "dfu"), sub(u, "→ MORE", "device1")]


def device1(u):
    makers = ("Si5351", "MS5351", "SWC5351")
    return [Key(f"MODE\n \v{makers[u.c['gen']]}", lambda: u.setup(gen=(u.c["gen"] + 1) % 3)), Key("SEPARATOR\n \v" + ("COMMA ','" if u.c["comma"] else "DOT '.'"), lambda: u.setup(comma=not u.c["comma"])),
            u.switch("USB DEVICE\nUID", "uid"), Key("DUMP\nFIRMWARE", lambda: u.save_file("bin")), Key("LOAD COMMAND\n SCRIPT", lambda: u.browse("cmd")), sub(u, "CLEAR CONFIG", "clear")]


def offset(u):
    return [choice(f"{n}Hz", u.c["if_off"] == n, lambda n=n: u.setup(if_off=n)) for n in range(4000, 32001, 4000)]


def connection(u):
    return [Key("CONNECTION\n \v" + ("SERIAL" if u.c["serial"] else "USB"), lambda: u.setup(serial=not u.c["serial"])), sub(u, f"SERIAL SPEED\n \v{u.c['speed']}", "speed")]


def speed(u):
    return [choice(str(n), u.c["speed"] == n, lambda n=n: u.setup(speed=n)) for n in (19200, 38400, 57600, 115200, 230400, 460800, 921600, 1843200, 2000000, 3000000)]


def clock(u):
    return [Key("SET DATE", lambda: u.keypad("date")), Key("SET TIME", lambda: u.keypad("clock")), Key(f"RTC CAL\n \v{say.plain(u.c['rtc_cal'], 3, True, u.point)}ppm", lambda: u.keypad("rtc_cal")),
            Key("RTC 512Hz\n Led2 " + ("ON" if u.c["rtc_out"] else "OFF"), lambda: u.setup(rtc_out=not u.c["rtc_out"]), "on" if u.c["rtc_out"] else None)]


MENUS = {
    "top": top, "display": display, "traces": trace_list, "scale": scale, "transform": transform, "bandwidth": bandwidth, "smooth": smooth,
    "s11": formats(0, ("logmag", "phase", "delay", "smith", "swr", "r", "x", "z"), "s11b"), "s11b": formats(0, ("polar", "linear", "real", "imag", "q", "g", "b", "y"), "s11c"),
    "s11c": formats(0, ("zp", "cs", "ls", "rp", "xp", "cp", "lp")), "s21": formats(1, ("logmag", "phase", "delay", "smith", "polar", "linear", "real", "imag"), "s21b"),
    "s21b": formats(1, ("rser", "xser", "zser", "rsh", "xsh", "zsh", "q21")), "marks11": marks(0), "marks21": marks(1),
    "marker": marker, "markers": markers, "marker_ops": marker_ops, "stimulus": stimulus, "points": points, "cal": cal, "calop": calop, "power": power, "save": save, "recall": recall,
    "measure": lambda u: job_keys(u, *JOBS), "m_lc": lambda u: job_keys(u, "none", "lc"), "m_cable": m_cable, "m_resonance": lambda u: job_keys(u, "none", "resonance"), "m_s21": m_s21,
    "m_filter": lambda u: job_keys(u, "none", "filter"), "sd": sd, "sd_load": sd_load, "config": config, "device": device, "device1": device1, "offset": offset, "connection": connection, "speed": speed,
    "clock": clock, "dfu": lambda u: [Key("RESET AND\nENTER DFU", lambda: u.show("dfu"))], "clear": lambda u: [Key("CLEAR ALL\nAND RESET", u.clear_all)],
}


def keys(u):
    out = MENUS[u.stack[-1]](u)
    return out + [Key("← BACK", u.back)] if len(u.stack) > 1 else out


# ---- the keypad: which figures, what stands under it, what is done with what was typed
NUMBERS = [(0, 0, "7"), (1, 0, "8"), (2, 0, "9"), (0, 1, "4"), (1, 1, "5"), (2, 1, "6"), (0, 2, "1"), (1, 2, "2"), (2, 2, "3"), (0, 3, "0"), (1, 3, "."), (2, 3, "BS")]
RIGHT = {"freq": ("G", "M", "k", "x1"), "ufloat": ("", "", "", "ENTER"), "percent": ("", "", "", "%"), "float": ("", "", "-", "ENTER"), "mfloat": ("u", "m", "-", "ENTER"), "mkufloat": ("", "m", "k", "x1"),
         "nfloat": ("u", "n", "p", "-")}
WRITING = ["1234567890", "QWERTYUIOP", "ASDFGHJKL_", "-ZXCVBNM←⏎"]


def pad(kind):
    """-> [(column, row, what)]"""
    if kind == "text":
        return [(c, r, w) for r, line in enumerate(WRITING) for c, w in enumerate(line)]
    return NUMBERS + [(3, r, w) for r, w in enumerate(RIGHT[kind])]


hertz = lambda name: ("freq", lambda u, t: u.set_freq(name, say.shifted(t, "")))
PADS = {                                         # name -> kind, words under it, what is done
    "start": ("START", *hertz("start")), "stop": ("STOP", *hertz("stop")), "center": ("CENTER", *hertz("center")), "span": ("SPAN", *hertz("span")), "cw": ("CW FREQ", *hertz("cw")),
    "step": ("FREQ STEP", *hertz("step")), "var": ("JOG STEP", *hertz("var")), "points": ("POINTS", "ufloat", lambda u, t: u.set_points(int(say.value(t)))),
    "top": ("TOP", "mfloat", lambda u, t: u.set_edge(True, say.value(t))), "ntop": ("TOP", "nfloat", lambda u, t: u.set_edge(True, say.value(t))),
    "bottom": ("BOTTOM", "mfloat", lambda u, t: u.set_edge(False, say.value(t))), "nbottom": ("BOTTOM", "nfloat", lambda u, t: u.set_edge(False, say.value(t))),
    "scale": ("SCALE", "ufloat", lambda u, t: u.set_scale(say.value(t))), "nscale": ("SCALE", "nfloat", lambda u, t: u.set_scale(say.value(t))),
    "refpos": ("REF POSITION", "float", lambda u, t: u.set_ref(say.value(t))), "edelay": ("E-DELAY", "nfloat", lambda u, t: u.set_edelay(say.value(t))),
    "var_delay": ("JOG STEP", "nfloat", lambda u, t: u.set(var_delay=say.value(t))), "s21off": ("S21 OFFSET", "float", lambda u, t: u.set(s21off=max(-200.0, min(200.0, say.value(t))))),
    "vf": ("VELOCITY%", "percent", lambda u, t: u.set(vf=max(1, min(100, int(say.value(t)))))), "cable_length": ("CABLE LENGTH", "mkufloat", lambda u, t: u.set_cable(say.value(t))),
    "tcxo": ("TCXO 26MHz", "freq", lambda u, t: u.setup(tcxo=say.shifted(t, ""))), "threshold": ("THRESHOLD", "freq", lambda u, t: u.setup(threshold=say.shifted(t, ""))),
    "vbat": ("BAT OFFSET", "ufloat", lambda u, t: u.setup(vbat=min(65535, int(say.value(t))))), "measure_r": ("MEASURE Rl", "ufloat", lambda u, t: u.setup(measure_r=max(0.1, say.value(t)))),
    "date": ("SET DATE\nYY MM DD", "ufloat", lambda u, t: u.set_clock(date=t)), "clock": ("SET TIME\nHH MM SS", "ufloat", lambda u, t: u.set_clock(clock=t)),
    "rtc_cal": ("RTC CAL", "float", lambda u, t: u.setup(rtc_cal=max(-488.0, min(488.0, say.value(t))))),
    **{f"name_{e}": (e.upper(), "text", lambda u, t, e=e: u.write_file(e, t)) for e in ("s1p", "s2p", "bmp", "tif", "cal", "bin")},
}
