#!/usr/bin/env python3
"""Tries the NanoVNA look-alike with the made-up Pico: its numbers against known parts, its own calibration, every key of every menu, taps, lever, keypad, its card.

    python tests/test_nano.py

Code written by Anthropic's Claude Opus.
"""
import json
import math
import pathlib
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pc"))
import bench_app
from nano import cal, jobs, menus, plot, say, shell, traces
from nano.run import Behind
from nano.unit import Unit, new_config, rounded

PORT = 8872


def near(a, b, off):
    assert abs(a - b) <= off, (a, b, off)


def try_words():
    """Numbers as the real one writes them (worked out by hand from its rules)."""
    for v, places, want in ((59.6e-12, 3, "59.6p"), (1.24, 3, "1.24"), (0, 3, "0"), (999.6, 3, "999.6"), (27.185e6, 6, "27.185M"), (90400, 3, "90.4k"), (1e-9, 4, "1n"), (0.25, 3, "250m"), (-0.0021, 3, "-2.1m"),
                            (math.inf, 3, "∞ "), (12.3456, 4, "12.346")):
        assert say.si(v, places) == want, (v, places, say.si(v, places), want)
    assert say.freq(27_185_000) == "27.185 000 M" and say.freq(999) == "999 " and say.freq(1_234_567_890) == "1.234 567 890 G" and say.freq(27_185_999, 3) == "27.185M" and say.freq(500, 3) == "500 "
    near(say.value("-1.5n"), -1.5e-9, 1e-18), near(say.value("7,1M"), 7.1e6, 1e-3)
    assert say.value("rubbish") == 0 and say.value("") == 0 and say.shifted("7.1", "M") == 7_100_000 and say.shifted("27.185", "M") == 27_185_000
    assert say.value("1" + "0" * 400) == 0 and [rounded(v) for v in (10942, 6791, 341, 1, 0)] == [10000, 5000, 200, 1, 1]


def try_kinds():
    """All 30 ways to look at a reflection, against parts whose values are known."""
    f = np.array([10e6, 20e6])
    w = 2 * np.pi * f
    z = 30 + 1j * w * 1e-6                       # 30 ohm and a coil of 1 microhenry
    s = (z - 50) / (z + 50)
    get = lambda k, s=s: traces.numbers(k, s, f)
    for k, want in (("r", z.real), ("x", z.imag), ("z", abs(z)), ("ls", [1e-6] * 2), ("q", z.imag / z.real), ("g", (1 / z).real), ("b", (1 / z).imag), ("y", 1 / abs(z)), ("rp", 1 / (1 / z).real), ("xp", -1 / (1 / z).imag),
                    ("lp", -1 / (1 / z).imag / w), ("zp", np.degrees(np.angle(z))), ("swr", (1 + abs(s)) / (1 - abs(s))), ("logmag", 20 * np.log10(abs(s))), ("linear", abs(s)), ("real", s.real), ("imag", s.imag),
                    ("phase", np.degrees(np.angle(s))), ("cs", -1 / (w * z.imag)), ("cp", (1 / z).imag / w)):
        assert np.allclose(get(k), want, rtol=1e-9), (k, get(k), want)
    part = 1j * w * 1e-6
    for k, want, s21 in (("xser", part.imag, 100 / (100 + part)), ("zser", abs(part), 100 / (100 + part)), ("rser", [0, 0], 100 / (100 + part)), ("xsh", part.imag, part / (part + 25)), ("zsh", abs(part), part / (part + 25)),
                         ("rsh", [0, 0], part / (part + 25))):
        assert np.allclose(get(k, s21), want, atol=1e-6), (k, get(k, s21), want)
    late = np.exp(-2j * np.pi * np.linspace(1e6, 50e6, 101) * 7e-9)
    assert np.allclose(traces.numbers("delay", late, np.linspace(1e6, 50e6, 101)), 7e-9)
    for k in traces.KINDS:                       # nothing falls over at the ends of the chart
        if k not in traces.ROUND:
            v = traces.numbers(k, np.array([1, -1, 0, 1j, 2, complex(np.nan, 0)]), np.linspace(1e6, 2e6, 6))
            assert not np.isnan(v).any(), k
            for one in v:
                assert "nan" not in traces.written(k, float(one)) + traces.written(k, float(one), True)
    for how in traces.MARKS:
        assert "nan" not in "".join(traces.round_mark(how, np.array([1, -1, 0, 0.3 + 0.2j]), np.array([1e6, 2e6, 3e6, 4e6]), i) for i in range(4))
    assert traces.round_mark("rlc", s, f, 0) == "30Ω 1µH" and traces.round_mark("rx", s, f, 0) == "30+j62.83Ω"


def try_cal():
    """Its own calibration takes out a made-up error; without all parts it does what the real one does."""
    n, f = 51, np.linspace(1e6, 50e6, 51)
    rng = np.random.default_rng(1)
    ed, es, er = (rng.uniform(-0.2, 0.2) + 1j * np.linspace(0, 0.2, n) for _ in range(3))
    er = er + 0.9
    read = lambda g: ed + er * g / (1 - es * g)
    c = cal.Cal(1e6, 50e6, n)
    for part, g in (("open", 1), ("short", -1), ("load", 0)):
        c.took(part, read(np.full(n, g, complex)))
    c.took("isoln", np.full(n, 0.001 + 0j))
    c.took("thru", np.full(n, 0.5 + 0.001 + 0j))
    c.done()
    true = 0.4 * np.exp(1j * np.linspace(0, 6, n))
    got, over = c.correct(f, read(true), np.full(n, 0.25 + 0.001 + 0j), False)
    assert np.allclose(got, true, atol=1e-9) and np.allclose(over, 0.5) and c.have == {"load", "er", "es", "et", "isoln"}
    again = cal.back(json.loads(json.dumps(c.kept())), None)
    assert np.allclose(again.correct(f, read(true), true, False)[0], true, atol=1e-5) and again.have == c.have
    only = cal.Cal(1e6, 50e6, n)
    only.took("open", np.full(n, 0.8 + 0j))
    only.done()
    assert np.allclose(only.correct(f, np.full(n, 0.4 + 0j), true, True)[0], 0.5) and only.have == {"er"}
    c.took("open", read(np.ones(n, complex)))
    assert not c.apply and c.have == {"load", "open", "et", "isoln"}
    for broken in ({}, {"kind": "own"}, c.kept() | {"points": 7}, c.kept() | {"terms": "x"}):
        try:
            cal.back(broken, None)
        except ValueError:
            continue
        raise AssertionError(broken)


class Alone:
    """A unit without a bench behind it: what it reads is given to it."""
    def ready(self): return False
    def about(self): return {"volts": 4.2, "kind": "none", "id": "x"}
    def raw(self, f, g): return np.broadcast_to(np.asarray(g, complex), np.shape(f)).copy()


def alone(folder, model="H4", low=1e6, high=50e6, points=101):
    u = Unit(model, pathlib.Path(folder), Alone())
    u.p.update(f0=int(low), f1=int(high), points=points)
    u.span_changed()
    return u


def give(u, z=None, s=None, s21=None):
    s = (z - 50) / (z + 50) if s is None else s
    u.took(s, np.full(len(u.f), 1e-5 + 0j) if s21 is None else s21)
    u.changed()


def try_jobs(folder):
    # a cable of 25 feet, its far end open: length, ohms and loss come back
    u = alone(folder, low=1e6, high=30e6, points=401)
    metres, vf, ohm = 7.62, 0.66, 75.0
    gamma = 0.02 * np.sqrt(u.f * 1e-9) + 2j * np.pi * u.f / (vf * jobs.LIGHT)
    give(u, z=ohm / np.tanh(gamma * metres))
    u.set(vf=66, measure="cable")
    said = " ".join(map(str, jobs.lines(u)))
    near(u.found["metres"], metres, 0.02), near(u.found["ohm"], ohm, 1.0)
    assert "Length = 7.6" in said and "Z0 = 7" in said, said
    u.set_cable(metres)
    jobs.lines(u)
    near(u.found["speed"], 0.66, 0.002)
    # two places in tune
    u = alone(folder, low=5e6, high=30e6, points=401)
    give(u, z=50 + 1j * 300 * np.tan(np.pi * (u.f / 7.1e6 - 1)) / 5)
    u.set(measure="resonance")
    said = jobs.lines(u)
    assert said[1].startswith("7.09") or said[1].startswith("7.10"), said
    # matching parts: every way offered makes 50 ohm
    for r, x in ((20, 30), (200, -80), (30, 0), (60, 200), (10, -400), (49, 12)):
        for shunt, line, load in jobs.solutions(r, x):
            z = complex(r, x)
            z = 1 / (1 / z + 1 / (1j * load)) if load else z
            z += 1j * line
            z = 1 / (1 / z + 1 / (1j * shunt)) if shunt else z
            assert abs(z - 50) < 6, (r, x, z)
    assert jobs.solutions(0.1, 5) is None and jobs.solutions(51, 1) == []
    # through the second plug, from a file or a made-up one: a filter, a part in line, one to ground, a crystal
    u = alone(folder, low=5e6, high=9e6, points=401)
    give(u, s=np.zeros(401, complex), s21=1 / (1 + 1j * 20 * (u.f / 7e6 - 7e6 / u.f)))
    u.set(measure="filter")
    said = " ".join(map(str, jobs.lines(u)))
    assert "f: 7" in said or "f: 6.99" in said, said
    w = 2 * np.pi * u.f
    coil, cap, r = 20e-6, 1 / ((2 * np.pi * 7e6) ** 2 * 20e-6), 12.0
    z = r + 1j * (w * coil - 1 / (w * cap))
    give(u, s=np.zeros(401, complex), s21=100 / (100 + z))
    got = jobs.series(u)
    near(got[0], 7e6, 2e3), near(got[1], coil, coil * 0.02), near(got[3], r, 0.3)
    give(u, s=np.zeros(401, complex), s21=z / (z + 25))
    u.set(measure="shunt")
    assert "Fs=7.00" in " ".join(jobs.lines(u)) or "Fs=6.99" in " ".join(jobs.lines(u)), jobs.lines(u)
    for name in jobs.JOBS:                       # nothing on the second plug, everything back on the first: words, no fall
        give(u, s=np.ones(401, complex))
        u.set(measure=name)
        assert jobs.lines(u)


def try_time(folder):
    """An echo 10 metres down a cable stands at 10 metres, in all three ways to look."""
    u = alone(folder, low=0.5e6, high=100e6, points=201)
    there = 2 * 10 / (0.7 * jobs.LIGHT)
    for how in ("bandpass", "impulse", "step"):
        u.set(func=how, time=True)
        give(u, s=0.8 * np.exp(-2j * np.pi * u.f * there))
        v = np.abs(u.s11) if how != "step" else np.abs(np.diff(u.s11.real))
        near(u.metres(int(np.argmax(v))), 10, 0.45)
    u.set(func="bandpass", time=False)
    give(u, s=0.8 * np.exp(-2j * np.pi * u.f * there))
    u.set_edelay(there)
    assert np.allclose(u.s11, 0.8, atol=1e-6)
    u.set(s21off=20.0)
    assert np.allclose(np.abs(u.s21), 1e-4)
    noisy = 0.5 + 0.1 * np.random.default_rng(2).standard_normal(201)
    u.set_edelay(0.0)
    for arith in (False, True):
        u.setup(smooth=0, arith=arith)
        give(u, s=noisy + 0j)
        rough = np.std(u.s11.real)
        u.setup(smooth=4)
        assert np.std(u.s11.real) < rough / 2


def tap(u, x, y):
    u.touch(x, y, "down")
    u.touch(x, y, "up")


def key(u, words):
    """The place of a menu's key, by its words."""
    keys = menus.keys(u)
    n = next(k for k, m in enumerate(keys) if words in m.words.replace("\n", " "))
    return u.look.wide - 20, 1 + n * plot.menu_row(u, len(keys)) + 5


def pick(u, *words):
    """Opens the menu from the plot and goes down it by taps."""
    if u.mode != "menu":
        u.mode, u.stack = "plot", ["top"]
        tap(u, u.look.wide // 2, u.look.plot_h - 12)
        assert u.mode == "menu", u.mode
    for w in words:
        tap(u, *key(u, w))


def typing(u, text):
    """On the keypad, by taps."""
    kind = menus.PADS[u.asking][1]
    cell = plot.pad_cells(u, kind)
    for c in text if isinstance(text, list) else list(text):
        col, row, _ = next(k for k in menus.pad(kind) if k[2] == c)
        x, y, w, h = cell(col, row)
        tap(u, x + w // 2, y + h // 2)


def try_hands(folder, model):
    u = alone(folder, model)
    give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f))
    pick(u, "STIMULUS", "START")
    typing(u, ["6", ".", "5", "M"])
    assert u.p["f0"] == 6_500_000 and u.mode == "plot"
    pick(u, "BACK", "STIMULUS", "STOP") if False else None
    u.stack = ["top"]
    pick(u, "STIMULUS", "STOP")
    typing(u, ["9", "BS", "8", "M"])
    assert (u.p["f0"], u.p["f1"]) == (6_500_000, 8_000_000)
    u.stack = ["top"]
    pick(u, "STIMULUS", "CENTER")
    typing(u, ["7", ".", "1", "M"])
    u.stack = ["top"]
    pick(u, "STIMULUS", "SPAN")
    typing(u, ["2", "0", "0", "k"])
    assert (u.p["f0"], u.p["f1"], u.p["middle"]) == (7_000_000, 7_200_000, True)
    u.stack = ["top"]
    pick(u, "STIMULUS", "START")
    typing(u, ["BS"])                             # nothing typed: away again, nothing changed
    assert u.mode == "plot" and u.p["f0"] == 7_000_000
    u.set_freq("start", 9_000_000)
    assert u.p["f0"] == u.p["f1"] == 9_000_000   # past the other end: both there
    u.set_freq("start", 1_000_000), u.set_freq("stop", 50_000_000)
    give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f))
    u.p["traces"][1]["on"] = u.p["traces"][3]["on"] = False      # their markers lie on the bottom line and would be taken first, as on the real one
    # the bottom line: once for the lever, again for the keypad
    tap(u, 90, u.look.high - 3)
    assert u.lever == "f0" and u.mode == "plot"
    u.turn("right")
    assert u.p["f0"] == 1_000_000 + rounded(49e6 / 4), u.p["f0"]
    tap(u, 90, u.look.high - 3)
    assert u.mode == "keypad" and u.asking == "start"
    typing(u, ["1", "M"])
    tap(u, u.look.wide - 60, u.look.high - 3)
    assert u.lever == "f1"
    tap(u, u.look.wide // 2, 5)
    assert u.lever == "marker"
    # a marker slides along its curve; the lever moves it, faster when held
    give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f))
    xs, ys = plot.path(u, 0)
    i = u.p["markers"][0]["at"]
    u.touch(int(xs[i]) + u.look.left, int(ys[i]), "down")
    u.touch(int(xs[i + 15]) + u.look.left, int(ys[i + 15]), "move")
    u.touch(int(xs[i + 30]) + u.look.left, int(ys[i + 30]), "move")
    u.touch(0, 0, "up")
    assert abs(u.p["markers"][0]["at"] - i - 30) <= 2 and u.mode == "plot"
    was = u.p["markers"][0]["at"]
    u.turn("left")
    assert u.p["markers"][0]["at"] == was - 1
    for k in range(200):
        u.turn("left", k)
    assert u.p["markers"][0]["at"] == 0
    # the left edge: scale and reference
    t = u.active_trace()
    scale, ref = t["scale"], t["ref"]
    tap(u, u.look.left + 2, u.look.plot_h * 3 // 8)
    assert t["scale"] == scale * 2
    tap(u, u.look.left + 2, u.look.plot_h * 5 // 8)
    assert t["scale"] == scale and t["ref"] == ref
    tap(u, u.look.left + 2, 55 if u.look.name == "H" else 74)      # clear of the marker that lies at the very left
    assert t["ref"] == ref + 0.5
    # the lever through the menu; past its end the menu closes
    u.stack, u.chosen = ["top"], -1
    u.turn("press"), u.turn("right"), u.turn("right"), u.turn("press")
    assert u.stack[-1] == "marker"
    for _ in range(30):
        if u.mode == "menu":
            u.turn("right")
    assert u.mode == "plot"
    # scale typed in, top and bottom, for SWR which begins at 1
    u.stack = ["top"]
    u.format("swr", 0)
    pick(u, "DISPLAY", "SCALE", "TOP")
    typing(u, ["5", "ENTER"])
    near((traces.ROWS - t["ref"]) * t["scale"] + 1, 5, 1e-9), near(-t["ref"] * t["scale"] + 1, 1, 1e-9)
    # markers: on, off, delta, search
    u.format("logmag", 0)
    u.stack = ["top"]
    pick(u, "MARKER", "SELECT", "MARKER 4")
    assert u.p["marker"] == 3 and u.p["before"] == 0
    pick(u, "MARKER 4")
    assert u.p["marker"] == 0 and u.p["before"] is None
    u.c["search_min"] = True
    u.search()
    near(u.p["markers"][0]["f"], 7e6, 0.5e6)
    u.put_marker(0, 60)
    u.search_side(-1)
    near(u.p["markers"][0]["f"], 7e6, 0.5e6)
    u.from_marker("CENTER")
    assert abs((u.p["f0"] + u.p["f1"]) // 2 - u.p["markers"][0]["f"]) < 2e6
    u.markers_off()
    u.turn("right"), u.changed()
    # traces: off to the last one, all still drawn
    for n in range(4):
        while u.p["traces"][n]["on"]:
            u.tap_trace(n)
    assert u.p["trace"] is None
    u.changed()
    for name in menus.MENUS:                     # every menu with no trace and no marker
        u.mode, u.stack = "menu", ["top", name]
        u.changed()
    u.tap_trace(2)
    assert u.p["trace"] == 2


def try_every_key(folder, model):
    """Every key of every menu tapped once, each from a fresh start: something may happen or nothing, but nothing falls."""
    count = 0
    for name in menus.MENUS:
        u = alone(pathlib.Path(folder) / f"{model}-{name}", model)
        give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f))
        u.c["auto_name"] = True
        u.mode, u.stack = "menu", ["top", "display", name] if name != "top" else ["top"]
        for n in range(len(menus.keys(u))):
            u.mode, u.stack, u.chosen, u.collecting, u.power = "menu", ["top", "display", name] if name != "top" else ["top"], -1, None, True
            keys = menus.keys(u)
            if n >= len(keys):
                break
            tap(u, u.look.wide - 20, 1 + n * plot.menu_row(u, len(keys)) + 5)
            assert u.shown.shape == (u.look.high, u.look.wide)
            for _ in range(3):                   # and the screen it led to takes the lever and a tap
                u.turn("right")
            u.turn("press")
            tap(u, 200, 100)
            u.box = None
            give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f)) if len(u.f) == u.p["points"] else None
            count += 1
    return count


def try_card(folder):
    u = alone(folder)
    give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f), s21=np.full(101, 0.3 + 0.1j))
    u.mode = "plot"
    for ending in ("s1p", "s2p", "bmp", "tif", "cal", "bin"):
        u.write_file(ending, "try")
        assert u.box[0] == "SD CARD SAVE" and u.box[1] == f"try.{ending}", u.box
    first = (pathlib.Path(folder) / "sd" / "try.s1p").read_text().splitlines()
    assert first[1] == "# Hz S RI R 50" and len([x for x in first if x and x[0] not in "!#"]) == 101
    s11, dots = u.s11.copy(), None
    for ending in ("bmp", "tif"):
        u.box = None
        u.mode = "plot"
        want = plot.picture(u)
        u.write_file(ending, "same")
        u.box = None
        u.open_file(pathlib.Path(folder) / "sd" / f"same.{ending}", ending)
        assert u.mode == "picture" and np.array_equal(plot.in_colour(u.files.shown), plot.in_colour(want)), ending
    u.mode = "plot"
    u.set_freq("stop", 20_000_000)
    u.browse("s2p")
    u.changed()
    x, y, w, h = plot.browser_cells(u)[4]
    tap(u, x + 5, y + 5)
    assert u.p["f1"] == 50_000_000 and np.allclose(u.s11, s11, atol=1e-6) and np.allclose(u.s21, 0.3 + 0.1j) and not u.sweeping, u.mode
    try:
        from PIL import Image                    # other programs can open the pictures; without Pillow this is left out
    except ImportError:
        print("Pillow is not here: the saved pictures were not opened with it")
        Image = None
    for ending in ("bmp", "tif") if Image else ():
        assert Image.open(pathlib.Path(folder) / "sd" / f"same.{ending}").size == (480, 320)
    sd = pathlib.Path(folder) / "sd"
    for name, text in (("a.s1p", "# GHz S MA R 50\n1 2 3\n"), ("b.s1p", ""), ("c.s1p", "1 2 3\n0 1 1\n"), ("d.s1p", "x y z"), ("e.cal", "{}"), ("f.cal", "[1]"), ("g.bmp", "BM"), ("h.bmp", "BM" + "x" * 200), ("i.tif", "II*"),
                       ("j.cal", json.dumps({"unit": "H4", "p": {}, "cal": {"kind": "own"}}))):
        (sd / name).write_text(text)
        was = json.dumps(u.p)
        u.mode, u.box = "plot", None
        u.open_file(sd / name, name[-3:])
        assert u.box and u.box[0] == "Format err" and json.dumps(u.p) == was and u.mode == "plot", (name, u.box)
    (sd / "k.cmd").write_text("sweep 7000000 7300000 51\ntrace 0 swr\n# words\nnonsense\nmarker 2 on\n")
    u.open_file(sd / "k.cmd", "cmd")
    assert (u.p["f0"], u.p["f1"], u.p["points"], u.p["traces"][0]["kind"], u.p["markers"][1]["on"]) == (7_000_000, 7_300_000, 51, "swr", True)
    many = [sd / f"m{n:03}.s1p" for n in range(75)]
    for m in many:
        m.write_text("x")
    u.browse("s1p")
    assert u.files.pages(u.look) == 3
    u.files.press(u, 0)
    assert u.files.page == 2 and len(u.files.page_files(u.look)) > 0
    u.files.press(u, 3), u.files.press(u, 4)
    assert not u.files.deleting and len(list((pathlib.Path(folder) / "deleted").iterdir())) == 1
    u.mode, u.typed, u.asking = "plot", "", None
    u.setup(auto_name=False)
    u.save_file("s1p")
    typing(u, list("ABC-1") + ["⏎"])
    assert (sd / "ABC-1.s1p").exists()


def try_places(folder):
    u = alone(folder, "H")
    for part, g in (("open", 1), ("short", -1), ("load", 0)):
        u.collect(part)
        u.collected(np.full(101, 0.05 + 0.9 * g + 0j), np.full(101, 0j))
    u.stack = ["top", "cal", "calop"]
    u.cal_done(True)
    assert u.stack[-1] == "save" and u.place is None
    u.save(3)
    u.switch_power(), u.switch_power()
    assert u.place is None and u.p["f1"] == 900_000_000                   # out of the box: place 0 is empty
    u.recall(3)
    assert u.place == 3 and u.p["f1"] == 50_000_000 and u.cal.apply and u.cal_fits()
    give(u, s=np.full(101, 0.05 + 0.45 + 0j))
    assert np.allclose(u.s11, 0.5)
    u.set_freq("stop", 30_000_000)
    assert not u.cal_fits()
    give(u, s=np.full(101, 0.05 + 0.45 + 0j))
    assert np.allclose(u.s11, 0.5)               # between the calibrated points it still holds
    u.back_to_calibrated()
    assert u.p["f1"] == 50_000_000
    u.setup(remember=True, bw=100)
    u.save_config()
    u.p["f1"] = 40_000_000
    u.span_changed(), u.changed()
    u.switch_power(), u.switch_power()
    assert u.p["f1"] == 40_000_000 and u.c["bw"] == 100
    for text in ("", "{", "[]", '{"p": {}, "cal": {}}', '{"p": {"points": 9999}, "cal": {"kind": "own"}}', '{"p": {"f0": "x", "f1": 5}, "cal": {}}',
                 json.dumps({"p": u.p | {"traces": [{}, {}, {}, {}]}, "cal": cal.Cal(1, 2, 3).kept()}), json.dumps({"p": u.p | {"markers": [{"on": True, "at": "x", "f": None}] * 8}, "cal": cal.Cal(1, 2, 3).kept()})):
        (pathlib.Path(folder) / "place-1.json").write_text(text)
        u.recall(1)
        assert u.p["points"] == 101
        u.changed()
        u.mode, u.stack = "menu", ["top", "recall"]
        u.changed()
    u.clear_all()
    assert u.p["f1"] == 900_000_000 and u.kept_place(3) is None and u.c == new_config()


def try_shell(folder):
    u = alone(folder)
    give(u, z=60 + 1j * 40 * (u.f / 7e6 - 7e6 / u.f))
    assert shell.run(u, "sweep") == "1000000 50000000 101" and shell.run(u, "sweep 7000000 7300000") == "" and shell.run(u, "sweep center 14200000") == ""
    assert u.p["middle"] and len(shell.run(u, "data 0").splitlines()) == 101 == len(shell.run(u, "frequencies").splitlines())
    for line in ("", "help", "info", "version", "trace", "trace 1 swr 0", "trace 1 scale 0.5", "trace 1 refpos 2", "trace 9", "trace 1 off", "trace all off", "trace 0 smith", "trace 0 gb", "marker", "marker 3", "marker 3 40", "marker off",
                 "marker 99", "cal", "cal reset", "cal done", "cal on", "cal x", "transform on step maximum", "transform off", "transform x", "bandwidth", "bandwidth 100", "edelay", "edelay 70", "edelay s21 5", "edelay 0", "s21offset", "s21offset -10",
                 "s21offset 0", "smooth", "smooth 3", "smooth 0", "save 9", "recall 9", "save 2", "recall 2", "pause", "resume", "vbat", "sweep step 1000", "sweep x y", "sweep 5 4 3 2", "nonsense", "smooth x", "trace 0 scale x", "marker x"):
        shell.run(u, line)
        u.changed()
    assert shell.run(u, "nonsense") == "nonsense?"


# ---- with the bench and its made-up Pico, over the page's own way
def ask(path, body=None):
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", None if body is None else json.dumps(body).encode()), timeout=15) as r:
        return json.loads(r.read()) if r.headers["Content-Type"] == "application/json" else (r.headers, r.read())


def try_bench(folder):
    bench_app.SPACING = 0.5e6
    b = bench_app.Bench(bench_app.Pretend(), pathlib.Path(folder))
    server = ThreadingHTTPServer(("127.0.0.1", PORT), bench_app.handler(b, PORT))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def quiet():
        end = time.monotonic() + 30
        while (b.doing or not b.jobs.empty() or not b.pico) and time.monotonic() < end:
            time.sleep(0.02)
        assert not b.doing and b.pico, b.trouble
    quiet()
    nano = b.nano
    assert not nano.behind.ready() and nano.unit.place is None
    for plug, step in (("open", "open"), ("short", "short"), ("50", "known")):
        ask("/api/pretend", {"on_the_plug": plug})
        ask("/api/set", {"what": step, "ohm": 50})
        time.sleep(0.1), quiet()
    ask("/api/face", {"face": "nano"})
    time.sleep(0.3)
    u = nano.unit
    assert u.place == 0 and u.cal.kind == "bench" and u.p["f1"] == 54_000_000      # the bench's table came: the first place is there

    def sweep(n=1):
        for _ in range(n):
            was, end = u.r11, time.monotonic() + 30
            while (u.r11 is was or u.r11 is None) and time.monotonic() < end:
                nano.looked = time.monotonic()
                time.sleep(0.01)
            assert u.r11 is not was, "no sweep"
    for plug, want in (("50", 1), ("100", 2)):
        ask("/api/pretend", {"on_the_plug": plug})
        sweep(2)
        v = traces.numbers("swr", u.s11, u.f)
        assert abs(np.median(v) - want) < 0.05 and np.max(np.abs(v - want)) < 0.4, (plug, v)
    # the unit's own calibration, by taps, on a span of its own: the bench's place 0 is left alone
    u.set_freq("start", 6_000_000), u.set_freq("stop", 9_000_000)
    u.mode, u.stack = "menu", ["top", "cal"]
    pick(u, "RESET")
    assert not u.cal.apply
    pick(u, "CALIBRATE")
    for plug, words in (("open", "OPEN"), ("short", "SHORT"), ("50", "LOAD")):
        ask("/api/pretend", {"on_the_plug": plug})
        x, y = key(u, words)
        for how in ("down", "up"):
            ask("/api/nano/touch", {"x": x, "y": y, "how": how})
        end = time.monotonic() + 40
        while u.collecting and time.monotonic() < end:
            time.sleep(0.02)
        assert not u.collecting
    pick(u, "DONE")
    assert u.cal.apply and u.cal.have == {"load", "er", "es"} and u.stack[-1] == "save"
    tap(u, *key(u, "Empty 2"))
    assert u.place == 2 and u.mode == "plot"
    ask("/api/pretend", {"on_the_plug": "dipole"})
    sweep(2)
    v = traces.numbers("swr", u.s11, u.f)
    near(u.f[int(np.argmin(v))] / 1e6, 7.1, 0.12), near(float(v.min()), 1.24, 0.15)
    # beyond the Pico's span it reads as with nothing on the plug
    u.set_freq("start", 60_000_000), u.set_freq("stop", 900_000_000)
    u.recall(0)
    u.set_freq("start", 60_000_000), u.set_freq("stop", 900_000_000)
    sweep(1)
    assert np.abs(np.abs(u.s11) - 1).max() < 0.05 and nano.state()["past"]
    # one tone only
    u.set_freq("cw", 7_100_000)
    sweep(1)
    assert len(u.s11) == u.p["points"] and np.std(np.abs(u.s11)) < 0.05
    # the page's way: a picture at once, then only a new one; both sizes; off is black
    head, data = ask("/api/nano/screen?seen=-1")
    assert (int(head["X-W"]), int(head["X-H"])) == (480, 320) and len(data) == 480 * 320 and max(data) < len(ask("/api/nano/colours")) and json.loads(head["X-Unit"])["model"] == "H4"
    ask("/api/nano/model", {"model": "H"})
    head, data = ask("/api/nano/screen?seen=-1")
    assert len(data) == 320 * 240
    ask("/api/nano/power", {})
    head, data = ask("/api/nano/screen?seen=-1")
    assert not any(data) and not json.loads(head["X-Unit"])["on"]
    ask("/api/nano/touch", {"x": 1, "y": 1, "how": "down"}), ask("/api/nano/lever", {"way": "press"})
    ask("/api/nano/power", {})
    assert ask("/api/nano/command", {"line": "sweep"})["said"] == "1000000 54000000 101"
    for path, body in (("/api/nano/touch", {"x": 1}), ("/api/nano/touch", {"x": "a", "y": 1, "how": "up"}), ("/api/nano/touch", {"x": 1, "y": 1, "how": "hit"}), ("/api/nano/lever", {"way": "up"}), ("/api/nano/model", {"model": "F"}),
                       ("/api/nano/x", {}), ("/api/face", {"face": "x"})):
        try:
            ask(path, body)
        except urllib.error.HTTPError as e:
            assert e.code == 400
            continue
        raise AssertionError((path, body))
    # nobody looks: it stops sending by itself; the bench's own work goes before it
    u = nano.unit
    sweep(1)
    nano.looked = 0
    time.sleep(0.8)
    was = u.r11
    time.sleep(0.8)
    assert u.r11 is was
    nano.looked = time.monotonic() + 1000
    ask("/api/face", {"face": "bench"})
    time.sleep(0.6)
    was = u.r11
    ask("/api/sweep", {"from": 5, "to": 9, "points": 41})
    time.sleep(0.3), quiet()
    assert b.live and u.r11 is was
    # on a real Pico it stops 3 minutes after the last tap
    ask("/api/face", {"face": "nano"})
    real, b.pretends = b.pretends, lambda: False
    nano.touched = time.monotonic() - 200
    time.sleep(0.8)
    assert not u.sweeping and u.box and "3 minutes" in u.box[1], u.box
    b.pretends = real
    # the Pico goes away in the middle and comes back
    ask("/api/nano/command", {"line": "resume"})
    rows = b.device.rows
    b.device.rows = lambda *_: (_ for _ in ()).throw(OSError("the cable was pulled"))
    time.sleep(1)
    b.device.rows = rows
    sweep(1)
    nano.close(), server.shutdown()


def main():
    began = time.perf_counter()
    try_words(), try_kinds(), try_cal()
    keys = 0
    for work in (try_jobs, try_time, lambda f: try_hands(f, "H4"), lambda f: try_hands(f, "H"), try_card, try_places, try_shell, try_bench):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            work(folder)
    for model in ("H4", "H"):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            keys += try_every_key(folder, model)
    print(f"all right: numbers, calibration, jobs, time view, taps, lever, keypad, card, places, words, the bench behind it, {keys} keys tapped; {time.perf_counter() - began:.0f} s")


if __name__ == "__main__":
    main()
