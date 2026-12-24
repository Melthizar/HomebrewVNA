"""The small screen: its size and the places on it for the two units (H: 320 x 240, H4: 480 x 320), its colours, and the drawing of lines, boxes and words.

A picture is one byte a dot: which colour of COLOURS. The page paints it large.

Code written by Anthropic's Claude Opus.
"""
from dataclasses import dataclass, field

import numpy as np

from . import letters

COLOURS = {                                      # name -> red, green, blue: the unit's own at the start
    "back": (0, 0, 0), "front": (255, 255, 255), "grid": (128, 128, 128), "menu": (230, 230, 230), "menu_text": (0, 0, 0), "menu_lit": (210, 210, 210),
    "t0": (255, 255, 0), "t1": (0, 255, 255), "t2": (0, 255, 0), "t3": (255, 0, 255), "stored": (255, 0, 0), "battery": (31, 227, 0), "low": (255, 0, 0),
    "rise": (255, 255, 255), "fall": (128, 128, 128), "sweep": (0, 0, 255), "bandwidth": (196, 196, 196), "joined": (31, 227, 0), "other": (255, 0, 0), "link": (0, 0, 192),
    "shadow": (0, 0, 0),
}
INDEX = {name: i for i, name in enumerate(COLOURS)}


@dataclass(frozen=True)
class Look:
    name: str
    wide: int
    high: int
    most: int                                    # points
    ready: tuple                                 # the points of the menu
    places: int                                  # to save in
    letters: letters.Letters
    small: letters.Letters
    left: int                                    # where the plot begins; beside it stand battery and calibration
    plot_w: int
    plot_h: int
    pick: int                                    # how near a finger must come to a marker
    freq_x: tuple                                # where the bottom line's three parts begin
    freq_y: int
    mark: tuple                                  # a marker's flag
    whole_freq: bool                             # several markers on: their frequencies in full
    battery: tuple
    fft: int                                     # places of the time view
    dims: bool                                   # its light can be dimmed
    row: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "row", self.plot_h // 8)

    @property
    def area_w(self):                            # the plot with its edges, no menu open
        return 5 + self.plot_w + 1 + 4

    @property
    def menu_w(self):
        return 7 + 12 * self.letters.wide


H = Look("H", 320, 240, 101, (51, 101), 5, letters.normal, letters.small, 10, 300, 232, 20, (10, 320 - 23 * 5, 160 + 10 - 8 * 5), 233, (7, 10), False, (1, 1), 256, False)
H4 = Look("H4", 480, 320, 401, (51, 101, 201, 301, 401), 7, letters.strong, letters.strong, 15, 455, 304, 30, (15, 480 - 22 * 7, 240 + 15 - 7 * 7), 307, (11, 12), True, (3, 2), 512, True)
LOOKS = {"H": H, "H4": H4}


def halo(mask):
    """A mask and all dots beside it."""
    m = np.pad(mask, 1)
    out = m.copy()
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    side = out.copy()
    out[:, 1:] |= side[:, :-1]
    out[:, :-1] |= side[:, 1:]
    return out


class Screen:
    def __init__(self, wide, high):
        self.wide, self.high = wide, high
        self.dots = np.zeros((high, wide), np.uint8)
        self.edge = wide                         # nothing is drawn from here on to the right: the menu lies there

    def fill(self, x, y, w, h, colour):
        self.dots[max(y, 0):max(y + h, 0), max(x, 0):min(max(x + w, 0), self.edge)] = INDEX[colour]

    def stamp(self, x, y, mask, colour):
        """The dots of a mask in one colour; what hangs over the edge is left out."""
        h, w = mask.shape
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.edge), min(y + h, self.high)
        if x0 < x1 and y0 < y1:
            self.dots[y0:y1, x0:x1][mask[y0 - y:y1 - y, x0 - x:x1 - x]] = INDEX[colour]

    def words(self, x, y, text, font, colour="front", shadow=False, link="link", times=1):
        """Words from a corner on; a \\n begins the next line, what follows a \\v up to the line's end has the link colour. Gives back where the last line ended."""
        end = x
        for n, line in enumerate(str(text).split("\n")):
            end = x
            for k, piece in enumerate(line.split("\v")):
                if not piece:
                    continue
                mask = np.hstack([font[c] for c in piece])
                if times > 1:
                    mask = mask.repeat(times, 0).repeat(times, 1)
                if shadow:
                    self.stamp(end - 1, y - 1 + n * font.high * times, halo(mask), "shadow")
                self.stamp(end, y + n * font.high * times, mask, link if k else colour)
                end += mask.shape[1]
        return end

    def path(self, xs, ys, colour, step=1):
        """A line through all points, one dot thick."""
        xs, ys = np.asarray(xs, int), np.asarray(ys, int)
        if len(xs) > 1:
            dx, dy = np.diff(xs), np.diff(ys)
            n = np.maximum(np.maximum(np.abs(dx), np.abs(dy)), 1)
            which = np.repeat(np.arange(len(n)), n)
            k = np.arange(len(which)) - np.repeat(np.cumsum(n) - n, n)
            px = np.append(xs[which] + np.floor(dx[which] * k / n[which] + 0.5).astype(int), xs[-1])[::step]
            py = np.append(ys[which] + np.floor(dy[which] * k / n[which] + 0.5).astype(int), ys[-1])[::step]
        else:
            px, py = xs, ys
        good = (px >= 0) & (px < self.edge) & (py >= 0) & (py < self.high)
        self.dots[py[good], px[good]] = INDEX[colour]

    def key(self, x, y, w, h, colour="menu", down=False, edge=1):
        """A key with a light and a dark side, pressed or not; edge 0: flat."""
        self.fill(x, y, w, h, colour)
        if edge:
            light, dark = ("fall", "rise") if down else ("rise", "fall")
            self.fill(x, y, w, 1, light)
            self.fill(x, y, 1, h, dark if not down else "rise")
            self.fill(x + w - 1, y, 1, h, light)
            self.fill(x, y + h - 1, w, 1, dark)


# ---- the round charts' grids, once for each size
def _ring(d, radius):
    return np.abs(d - radius) <= 0.5


def smith(radius, turned=False):
    """A Smith chart's lines as a mask of (2 radius + 1) square: resistance 1/3, 1 and 3 times the line's, reactance 1/2, 1 and 2 times to each side."""
    y, x = np.mgrid[-radius:radius + 1, -radius:radius + 1].astype(float)
    if turned:
        x = -x
    y = np.abs(y)
    middle = np.hypot(x, y)
    inside = middle <= radius + 0.5
    circle = lambda share: np.hypot(x - radius * (1 - share), y)                        # all resistance circles touch the right end
    arc = lambda share: _ring(np.hypot(x - radius, y - radius * share), radius * share)
    out = _ring(middle, radius) | (y < 0.5)
    one, three = circle(0.5), circle(0.25)
    out |= _ring(circle(0.75), radius * 0.75) | _ring(one, radius * 0.5) | _ring(three, radius * 0.25)
    out |= arc(0.5) | arc(1) & (three > radius * 0.25) | arc(2) & (one > radius * 0.5)     # the finer arcs stop where it would get crowded
    return out & inside


def polar(radius):
    y, x = np.mgrid[-radius:radius + 1, -radius:radius + 1].astype(float)
    d = np.hypot(x, y)
    out = (x == 0) | (y == 0) | ((np.abs(x) == np.abs(y)) & (d > radius * 0.4))
    for share in (0.2, 0.4, 0.6, 0.8, 1.0):
        out |= _ring(d, radius * share)
    return out & (d <= radius + 0.5)


# ---- small pictures: the markers' flags, the menu's boxes
TINY = {"1": "010110010010111", "2": "110001010100111", "3": "110001010001110", "4": "101101111001001", "5": "111100110001110", "6": "011100111101111", "7": "111001010010010",
        "8": "111101111101111"}


def flag(wide, high, number):
    """-> (the flag, its number): a plate with a point downward; the number stands in it."""
    plate, half = np.zeros((high, wide), bool), wide // 2
    body = high - half
    plate[:body] = True
    for n in range(half):
        plate[body + n, n + 1:wide - n - 1] = True
    tiny = np.array([c == "1" for c in TINY[str(number)]]).reshape(5, 3)
    inside = np.zeros((high, wide), bool)
    if wide > 9:                                 # room for a real figure
        g = letters.small[str(number)][:6, :4]
        inside[1:7, half - 2:half + 2] = g
    else:
        inside[1:6, half - 1:half + 2] = tiny
    return plate, inside


def _boxes():
    y, x = np.mgrid[0:11, 0:11]
    square = (x == 0) | (y == 0) | (x == 10) | (y == 10)
    d = np.hypot(x - 5, y - 5)
    ring = np.abs(d - 5) < 0.6
    tick = np.zeros((11, 11), bool)
    for px, py in ((2, 5), (3, 6), (4, 7), (5, 6), (6, 5), (7, 4), (8, 3)):
        tick[py - 1:py + 2, px] = True
    auto = square.copy()
    auto[2:9, 3:8] |= letters.normal["A"][:7, :5]
    return {"off": square, "on": square | tick, "ring": ring, "dot": ring | (d < 3), "auto": auto}


ICONS = _boxes()
FLAGS = {name: {n: flag(*look.mark, n) for n in range(1, 9)} for name, look in LOOKS.items()}
