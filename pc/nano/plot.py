"""Draws the unit's screen: the plot with its traces and markers, the words round it, menus, keypad, the card's files and the odd screens. It changes nothing.

Places inside the plot are counted from the plot's own left edge (look.left), as the traces' points are: 5 dots in begins the grid.

Code written by Anthropic's Claude Opus.
"""
import functools
import time

import numpy as np

from . import jobs, letters, menus, say, traces
from .screen import COLOURS, FLAGS, ICONS, INDEX, Screen, polar, smith

SIDE = 5                                         # the plot's grid begins so far in
ROWS = traces.ROWS
grid_smith, grid_polar = functools.cache(smith), functools.cache(polar)
VERSION = "1.0"


# ---- where things are
def path(u, n):
    """A trace's points on the screen: (columns, rows), counted from the plot's left edge and top."""
    t, look = u.p["traces"][n], u.look
    s = u.s21 if t["ch"] else u.s11
    if t["kind"] in traces.ROUND:
        radius = look.plot_h // 2
        with np.errstate(all="ignore"):
            s = np.nan_to_num(np.asarray(s, complex), nan=1.0, posinf=1e3, neginf=-1e3) * radius / (t["scale"] or 1)
        x = SIDE + look.plot_w // 2 + np.clip(np.round(s.real), -10000, 10000).astype(int)
        y = radius - np.clip(np.round(s.imag), -10000, 10000).astype(int)
        return np.clip(x, SIDE, SIDE + look.plot_w), np.clip(y, 0, look.plot_h)
    v = traces.numbers(t["kind"], s, u.f) - (1 if t["kind"] == "swr" else 0)
    each = look.row / (t["scale"] or 1)
    with np.errstate(all="ignore"):
        y = look.plot_h - t["ref"] * look.row + 0.5 - v * each
    y = np.where(np.isinf(v), 0, np.clip(np.nan_to_num(y), 0, look.plot_h)).astype(int)
    x = SIDE + (np.arange(len(s)) * look.plot_w / max(len(s) - 1, 1) + 0.5).astype(int)
    return x, y


def menu_row(u, count):
    """How high a key of the menu is: 8 of them fill the screen, more are lower."""
    return (u.look.plot_h + 1) // max(8, min(16, count))


def pad_cells(u, kind):
    """-> a function (column, row) -> left, top, width, height of a key."""
    look, under = u.look, 32
    if kind == "text":
        side = look.wide // 10
        return lambda c, r: (c * side, look.high - under - 4 * side + r * side, side, side)
    w, h = look.wide // 4, (look.high - under) // 4
    return lambda c, r: (c * w, r * h, w, h)


def browser_cells(u):
    """-> [(left, top, width, height)]: previous, next, leave, delete, then the files."""
    look = u.look
    small, half, low = 6 * look.letters.wide, look.wide // 2, look.high - 20
    cols = look.wide // 160
    out = [(small, low, half - 2 * small, 20), (half + small, low, half - 2 * small, 20), (look.wide - small, low, small, 20), (0, low, small, 20)]
    h = low // 10
    return out + [(c * (look.wide // cols), r * h, look.wide // cols, h) for c in range(cols) for r in range(10)]


def browser_at(u, x, y):
    for n, (left, top, w, h) in enumerate(browser_cells(u)):
        if left <= x < left + w and top <= y < top + h:
            return n if n < 4 + len(u.files.page_files(u.look)) else None
    return None


# ---- the plot
def upright(u):
    """The columns of the upright grid lines: at least four, a step of 1, 2 or 5 and noughts."""
    span, w = u.p["f1"] - u.p["f0"], u.look.plot_w
    if span <= 0:
        return [0, w]
    each = next(step for ten in (10 ** k for k in range(9, -1, -1)) for step in (5 * ten, 2 * ten, ten) if span // step >= 4) if span >= 4 else 1
    first = -(-u.p["f0"] // each) * each
    return [0, w] + [int((f - u.p["f0"]) * w / span) for f in range(first, u.p["f1"] + 1, each)]


def grid(u, d):
    look, kinds = u.look, [t for t in u.p["traces"] if t["on"]]
    step = 2 if u.c["dot_grid"] else 1
    left, bottom = look.left + SIDE, look.plot_h
    if any(t["kind"] not in traces.ROUND for t in kinds):
        for x in upright(u):
            if left + x < d.edge:
                d.dots[0:bottom + 1:step, left + x] = INDEX["grid"]
        for r in range(ROWS + 1):
            d.dots[r * look.row, left:min(left + look.plot_w + 1, d.edge):step] = INDEX["grid"]
    radius = bottom // 2
    corner = left + look.plot_w // 2 - radius
    charts = [t for t in kinds if t["kind"] == "smith"]
    if charts:
        d.stamp(corner, 0, grid_smith(radius, all(t["mark"] in traces.ADMITTANCE for t in charts)), "grid")
    elif any(t["kind"] == "polar" for t in kinds):
        d.stamp(corner, 0, grid_polar(radius), "grid")


def curves(u, d):
    look = u.look
    if u.stored is not None:
        d.path(u.stored[0] + look.left, u.stored[1], "stored")
    for n in range(3, -1, -1):
        if u.p["traces"][n]["on"]:
            x, y = path(u, n)
            d.path(x + look.left, y, f"t{n}")


def flags(u, d):
    look = u.look
    wide, high = look.mark
    for k, m in enumerate(u.p["markers"]):
        if not m["on"]:
            continue
        for n in range(4):
            if not u.p["traces"][n]["on"]:
                continue
            xs, ys = path(u, n)
            i = min(m["at"], len(xs) - 1)
            x, y = int(xs[i]) + look.left - wide // 2, int(ys[i])
            plate, number = FLAGS[look.name][k + 1]
            under = y < high * 2                 # near the top: the flag hangs under its point
            y = y + 1 if under else y - high
            if under:
                plate = plate[::-1]
                number = np.roll(number, high // 2 - 1 if wide > 9 else 3, 0)
            d.stamp(x, y, plate, f"t{n}")
            d.stamp(x, y, number, "shadow")


def side_values(u, d):
    """The numbers of the grid's rows for the active trace, at the right."""
    t = u.active_trace()
    if not t or t["kind"] in traces.ROUND:
        return
    x = u.look.left + u.look.plot_w - 5 * u.look.small.wide
    for r in range(ROWS):
        v = (ROWS - t["ref"] - r) * t["scale"] + (1 if t["kind"] == "swr" else 0)
        d.words(x, 2 + r * u.look.row, u.si(v).rjust(6), u.look.small, f"t{u.p['trace']}", True)


def about_markers(u, d):
    """The words at the top: with one marker every trace's value at it, with more the active trace's value at each."""
    look, p, font = u.look, u.p, u.look.letters
    m = u.active_marker()
    if m is None or p["trace"] is None:
        return
    say_ = lambda x, y, words, colour="front": d.words(look.left + x, y, words, font, colour, True)
    column = lambda j: 1 + SIDE + (j % 2) * (look.plot_w // 2)
    row = lambda j: 1 + (j // 2) * font.high
    w, j = font.wide, 0
    after = lambda: 1 + (j + 1) // 2 * font.high
    where = lambda i: f"{u.si(u.seconds(i))}s ({u.si(u.metres(i))}m)"

    def value(n, i, other=None):
        t = p["traces"][n]
        s = u.s21 if t["ch"] else u.s11
        if t["kind"] in traces.ROUND:
            return traces.round_mark(t["mark"] if t["kind"] == "smith" else "ri", s, u.f, i, u.point)
        v = traces.numbers(t["kind"], s, u.f)
        if other is None:
            return traces.written(t["kind"], float(v[i]), point=u.point)
        with np.errstate(all="ignore"):
            return traces.written(t["kind"], float(v[i]) - (float(v[other]) if np.isfinite(v[i]) else 0.0), True, u.point)
    if p["before"] is not None:
        colour = f"t{p['trace']}"
        for k, one in enumerate(p["markers"]):
            if not one["on"]:
                continue
            x, y = column(j), row(j)
            j += 1
            if k == p["marker"] and u.lever == "marker":
                say_(x, y, "▸", colour)
            say_(x + w, y, f"M{k + 1}", colour)
            apart = p["delta"] and k != p["marker"]
            f = abs(one["f"] - m["f"]) if apart else one["f"]
            say_(x + 4 * w - 2, y, ("Δ" if apart else "") + say.freq(f, None if look.whole_freq else 3) + "Hz", colour)
            say_(x + 4 * w - 2 + (116 if look.whole_freq else 67), y, value(p["trace"], one["at"], m["at"] if apart else None))
        if not p["delta"]:
            other = p["markers"][p["before"]]
            words = where(m["at"] - other["at"]) if p["time"] else ("+" if m["f"] >= other["f"] else "-") + say.freq(abs(m["f"] - other["f"])) + "Hz"
            say_(column(1) + 20, after(), f"Δ{p['marker'] + 1}-{p['before'] + 1}:")
            say_(column(1) + 22 + 5 * w, after(), words)
    else:
        for n, t in enumerate(p["traces"]):
            if not t["on"]:
                continue
            x, y = column(j), row(j)
            j += 1
            if n == p["trace"]:
                say_(x, y, "▸", f"t{n}")
            k = traces.KINDS[t["kind"]]
            name = "ADMIT" if t["kind"] == "smith" and t["mark"] in traces.ADMITTANCE else k.name
            if t["kind"] in traces.ROUND:
                name += f" {t['scale']:.1f}FS" if t["scale"] != 1 else ""
            else:
                name += f" {u.si(t['scale'])}{k.unit}/"
            end = say_(x + w, y, f"S{2 if t['ch'] else 1}1", f"t{n}")
            end = say_(end - look.left + w - 2, y, name, f"t{n}")
            say_(end - look.left + w - 3, y, value(n, m["at"]))
        x = column(1) + 20
        if u.lever == "marker":
            say_(x, after(), "▸")
        say_(x + w, after(), f"M{p['marker'] + 1}:")
        say_(x + 4 * w + 4, after(), where(m["at"]) if p["time"] else say.freq(m["f"]) + "Hz")
    y = after()
    if late := u.edelay():
        say_(18 + SIDE + 1, y, ("▸" if u.lever == "edelay" else " ") + f"Edelay: {u.si(late)}s ({u.si(late * 299792458 * p['vf'] / 100)}m)")
        y += font.high
    if p["s21off"]:
        say_(18 + SIDE + 1, y, f"S21 offset: {u.si(p['s21off'])}dB")


def job_words(u, d):
    """What the MEASURE job found."""
    look, x, y = u.look, 2 * u.look.left, 80
    for line in jobs.lines(u):
        if isinstance(line, list):
            wide = [0, 10, 20] if len(line) == 3 and line[0] not in ("", "f(-3):", "f(-6):", "Roll:") else [0, 6, 18]
            for k, words in enumerate(line):
                d.words(x + wide[k] * look.letters.wide, y, words, look.letters, "front", True)
        else:
            d.words(x, y, line, look.letters, "front", True)
        y += look.letters.high + 1


def edges(u, d):
    """The reference marks at the left, battery, calibration letters, the bottom line."""
    look, p, c = u.look, u.p, u.cal
    for n, t in enumerate(p["traces"]):
        if t["on"] and t["kind"] not in traces.ROUND:
            y = look.plot_h - int(round(t["ref"] * look.row))
            for k, w in enumerate((2, 4, 6, 4, 2)):
                if 0 <= y - 2 + k < look.high:
                    d.fill(look.left, y - 2 + k, w, 1, f"t{n}")
    volts = u.bench.about().get("volts")
    if volts:
        x, y = look.battery
        colour = "low" if volts < 3.3 else "battery"
        body = np.zeros((18, 8), bool)
        body[0:3, 2:6] = True
        body[3:, 0] = body[3:, 7] = body[3] = body[17] = True
        full = int(np.clip((volts - 3.2) / 0.9 * 11, 0, 11))
        body[16 - full:16, 2:6] = True
        d.stamp(x, y, body, colour)
    font, y = look.small, 100
    tell = lambda words, colour="front": d.words(0, y, words, font, colour)
    if c.apply:
        tell(("C" if u.cal_fits() else "c") + ("*" if u.place is None else str(u.place)), "front" if u.cal_fits() else "joined")
    here = "front" if c.apply else "other"
    for letter, part in traces_letters(c):
        y += font.high
        tell(letter, here)
    if p["enhanced"]:
        y += font.high
        tell("E", here)
    y += font.high
    tell("P" + ("a" if p["power"] == "auto" else str(p["power"])), "other" if not c.apply or c.power != p["power"] else "front")
    if u.c["smooth"]:
        y += look.letters.high + font.high
        tell(f"s{u.c['smooth']}")
    # the bottom line
    first, second, middle = look.freq_x
    low = lambda what: "▸" if u.lever == what else " "
    f = lambda v: say.freq(v).rjust(15) + "Hz"
    if p["time"]:
        end = p["points"] - 1
        d.words(first, look.freq_y, f"START 0s    VF = {p['vf']}%", font)
        d.words(second, look.freq_y, f"STOP {u.si(u.seconds(end))}s ({u.si(u.metres(end))}m)", font)
    elif p["f0"] == p["f1"]:
        d.words(first, look.freq_y, f"{low('f0')}CW {f(p['f0'])}", font)
    elif p["middle"]:
        d.words(first, look.freq_y, f"{low('f0')}CENTER {f((p['f0'] + p['f1']) // 2)}", font)
        d.words(second, look.freq_y, f"{low('f1')}SPAN {f(p['f1'] - p['f0'])}", font)
    else:
        d.words(first, look.freq_y, f"{low('f0')}START {f(p['f0'])}", font)
        d.words(second, look.freq_y, f"{low('f1')}STOP {f(p['f1'])}", font)
    d.words(middle, look.freq_y, f"BW:{u.c['bw']}Hz {p['points']}p", font, "bandwidth")
    if u.done:                                   # the running sweep's thin line along the top
        d.fill(look.left + SIDE, 0, int(look.plot_w * u.done), 1, "sweep")


def traces_letters(c):
    from .cal import LETTERS
    return [(letter, part) for letter, part in LETTERS if part in c.have]


def the_plot(u, d):
    menu = u.mode == "menu"
    d.edge = u.look.wide - u.look.menu_w if menu else min(u.look.wide, u.look.left + u.look.area_w)
    grid(u, d)
    curves(u, d)
    if u.c["show_grid"]:
        side_values(u, d)
    flags(u, d)
    about_markers(u, d)
    job_words(u, d)
    d.edge = u.look.wide
    edges(u, d)
    if menu:
        the_menu(u, d)


def the_menu(u, d):
    look, keys = u.look, menus.keys(u)
    x, y, w, h = look.wide - look.menu_w, 1, look.menu_w, menu_row(u, len(keys))
    d.fill(x, 0, w, look.plot_h + 1, "back")
    for n, k in enumerate(keys):
        lit = n == u.chosen
        d.key(x, y, w, h, "menu_lit" if lit else k.colour, lit)
        left, lines = x + 7, k.words.count("\n") + 1
        if k.icon:
            d.stamp(x + 5, y + (h - 11) // 2, ICONS[k.icon], "menu_text")
            left = x + 5 + 14
        font = look.letters if h >= lines * look.letters.tall + 2 else look.small
        d.words(left, y + (h - lines * font.high + (font.high - font.tall)) // 2, k.words, font, "menu_text")
        y += h


# ---- the other screens
def the_keypad(u, d):
    look = u.look
    words, kind, _ = menus.PADS[u.asking]
    cell = pad_cells(u, kind)
    for n, (c, r, what) in enumerate(menus.pad(kind)):
        x, y, w, h = cell(c, r)
        lit = n == u.chosen
        d.key(x, y, w, h, "menu_lit" if lit else "menu", lit)
        if kind == "text":
            d.words(x + w // 2 - look.letters.wide + 1, y + h // 2 - look.letters.tall + 1, what, look.letters, "menu_text", times=2)
        elif what:
            d.stamp(x + (w - 16) // 2, y + (h - 22) // 2, letters.figures[what], "menu_text")
    d.fill(0, look.high - 32, look.wide, 32, "front")
    lines = words.count("\n") + 1
    d.words(10, look.high - (look.letters.high * lines + 32) // 2, words, look.letters, "menu_text")
    if kind == "text":
        d.words(14 + 5 * look.letters.wide, look.high - 16 - look.letters.tall + 1, u.typed[-(look.wide // look.letters.wide // 2 - 6):], look.letters, "menu_text", times=2)
        return
    x, y = 14 + 12 * look.letters.wide, look.high - 27
    whole = u.typed.lstrip("-").split(".")[0]
    in_twos = u.asking in ("date", "clock")
    at = -len(whole)                             # the place before the point: -1 is the last whole figure
    for ch in u.typed:
        if ch in "0123456789":
            x += 12 if (n_gap(at, in_twos, len(whole))) else 2
            at += 1
        elif ch == ".":
            at = 0
            x += 2
        else:
            x += 2
        d.stamp(x, y, letters.figures[ch], "menu_text")
        x += 16


def n_gap(at, in_twos, whole):
    """Room before a figure: every three from the point (a date: every two)."""
    if in_twos:
        return at != -whole and (at + whole) % 2 == 0
    return at != -whole and at % 3 == 0 and at != 0


def the_files(u, d):
    look, cells = u.look, browser_cells(u)
    d.fill(0, 0, look.wide, look.high, "menu")
    names = ["<", ">", "X", "DEL"] + [p.name for p in u.files.page_files(look)]
    for n, name in enumerate(names):
        x, y, w, h = cells[n]
        d.key(x, y, w, h, "low" if n == 3 and u.files.deleting else "menu", n == u.chosen)
        most = max(1, (w - 8) // look.letters.wide)
        words = name if len(name) <= most else name[:most - 1] + "~"
        left = x + (w - len(words) * look.letters.wide) // 2 if n < 4 else x + look.letters.wide // 2 + 3
        d.words(left, y + (h - look.letters.high) // 2, words, look.letters, "menu_text")
    d.words(look.wide // 2 - 4 * look.letters.wide, look.high - (20 + look.letters.high) // 2, f"- {u.files.page + 1} | {u.files.pages(look)} -", look.letters, "menu_text")


def the_version(u, d):
    look, font, about = u.look, u.look.letters, u.bench.about()
    d.words(5, 5, "Homebrew VNA", font, times=3)
    y = 5 + 3 * font.tall + 10
    volts = f"{about['volts']:.3f}V" if about.get("volts") else "not told"
    for line in (f"Works like a NanoVNA-{'H 4' if look.name == 'H4' else 'H'}. It is not one:", "own code, own hardware, CH0 only", "", f"Version: {VERSION} [p:{look.most}, Lcd:{look.wide}x{look.high}]",
                 "1 to 54 MHz; beyond that and CH1:", "as with nothing connected", "", f"Tones: {about.get('kind') or 'no Pico'}"[:look.wide // font.wide - 2], f"SN: {about.get('id') or '-'}"[:look.wide // font.wide - 2],
                 f"TCXO = {say.freq(u.c['tcxo'])}Hz", "", time.strftime("Time: %Y/%m/%d %H:%M:%S", u.now()), f"Batt: {volts}"):
        d.words(5, y, line, font)
        y += font.high + 1 if line else font.high // 2


def cross(d, x, y):
    d.path([x - 8, x + 8], [y, y], "front")
    d.path([x, x], [y - 8, y + 8], "front")


def the_touchcal(u, d):
    look, first = u.look, not u.drawing
    cross(d, *((16, 16) if first else (look.wide - 17, look.high - 17)))
    words = f"TOUCH {'UPPER LEFT' if first else 'LOWER RIGHT'} *"
    d.words((look.wide - 18 * look.letters.wide) // 2, (look.high - look.letters.tall) // 2, words, look.letters)


def the_touchtest(u, d):
    d.words(u.look.left, u.look.high - u.look.letters.tall, "TOUCH TEST: DRAG PANEL, PRESS BUTTON TO FINISH", u.look.letters)
    for line in u.drawing:
        d.path([p[0] for p in line], [p[1] for p in line], "front")
    if u.drawing:
        d.words(10, 30, "{:3d} {:3d}".format(*u.drawing[-1][-1]), u.look.letters)


def the_dfu(u, d):
    d.words(5, 20, "DFU: Device Firmware Update Mode\nTo exit DFU mode, please reset device yourself.", u.look.letters)


def the_brightness(u, d):
    the_plot(u, d)
    look, w = u.look, u.look.letters.wide
    x, y = look.wide // 2, look.high // 2
    d.fill(x - 12 * w, y - 20, 23 * w, 40, "menu")
    d.words(x - 8 * w, y - 13, f"BRIGHTNESS {u.c['bright']:3d}%", look.letters, "menu_text")
    d.words(x - 11 * w, y + 2, "← USE LEVELER BUTTON →", look.letters, "menu_text")


def the_box(u, d):
    head, words, _ = u.box
    look, font = u.look, u.look.letters
    wide = max(180, len(words) * font.wide + 40)
    x, y = (look.wide - wide) // 2, look.high // 2 - 40
    d.key(x, y, wide, 60, "menu", edge=0)
    for args in ((x, y, wide, 1), (x, y, 1, 60), (x + wide - 1, y, 1, 60), (x, y + 59, wide, 1)):
        d.fill(*args, "fall")
    d.words(x + 10, y + 5, head, font, "menu_text")
    d.fill(x + 3, y + font.high + 8, wide - 6, 60 - font.high - 11, "front")
    d.words(x + 20, y + font.high + 22, words, font, "menu_text")


SCREENS = {"plot": the_plot, "menu": the_plot, "keypad": the_keypad, "browser": the_files, "version": the_version, "touchcal": the_touchcal, "touchtest": the_touchtest, "dfu": the_dfu, "bright": the_brightness}


def picture(u):
    """The whole screen as it is now: rows of colours' numbers."""
    look = u.look
    d = Screen(look.wide, look.high)
    if not u.power:
        return d.dots
    if u.mode == "picture":
        d.dots = u.files.shown.copy()
    else:
        SCREENS[u.mode](u, d)
    if u.box:
        the_box(u, d)
    return d.dots[::-1, ::-1].copy() if u.c["flip"] else d.dots


def in_colour(dots):
    """A picture's dots as red, green, blue."""
    return np.array(list(COLOURS.values()), np.uint8)[dots]
