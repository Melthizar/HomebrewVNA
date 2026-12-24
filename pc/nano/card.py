"""The unit's SD card: a folder. What it writes there other programs can read (.s1p and .s2p for antenna programs, .bmp and .tif for any picture viewer), and it reads its own back.

Code written by Anthropic's Claude Opus.
"""
import json
import struct

import numpy as np

from . import cal, plot
from .screen import COLOURS

HEAD = "!File created by Homebrew VNA\r\n# Hz S RI R 50\r\n"


# ---- the readings
def snp(u, both):
    rows = zip(u.f, u.s11, u.s21)
    if both:
        return HEAD + "".join(f"{f:.0f} {a.real: f} {a.imag: f} {b.real: f} {b.imag: f} 0 0 0 0\r\n" for f, a, b in rows)
    return HEAD + "".join(f"{f:.0f} {a.real: f} {a.imag: f}\r\n" for f, a, _ in rows)


def load_snp(u, path, both):
    """Shown in place of a sweep; the sweeping stops. Only what a unit like this writes: hertz, real and imaginary part."""
    f, s11, s21 = [], [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.split("!")[0].strip()
        if line.startswith("#"):
            if [w.lower() for w in line[1:].split()][:3] != ["hz", "s", "ri"]:
                raise ValueError("another kind of file: " + line)
            continue
        n = [float(w) for w in line.split()]
        if len(n) < 3:
            continue
        if not np.isfinite(n).all():
            raise ValueError("numbers that are none")
        f.append(n[0])
        s11.append(complex(n[1], n[2]))
        s21.append(complex(n[3], n[4]) if both and len(n) >= 5 else 0j)
    if not 2 <= len(f) <= u.look.most or sorted(f) != f or not 600 <= f[0] <= f[-1] <= 2.7e9:
        raise ValueError(f"{len(f)} points")
    u.p.update(f0=int(f[0]), f1=int(f[-1]), points=len(f), middle=False, edelay=[0.0, 0.0])
    u.pause(True)
    u.span_changed()
    u.s11, u.s21, u.loaded = np.array(s11), np.array(s21), True


# ---- pictures of the screen
def bmp(dots):
    """16 bits a dot, five for red, six for green, five for blue, from the bottom row up."""
    c = plot.in_colour(dots).astype(np.uint16)
    data = ((c[..., 0] >> 3 << 11) | (c[..., 1] >> 2 << 5) | c[..., 2] >> 3)[::-1].astype("<u2").tobytes()
    h, w = dots.shape
    head = struct.pack("<IiiHHIIiiII", 108, w, h, 1, 16, 3, len(data), 3780, 3780, 0, 0) + struct.pack("<IIII", 0xF800, 0x07E0, 0x001F, 0) + b"BGRs" + bytes(48)
    return b"BM" + struct.pack("<IHHI", 14 + len(head) + len(data), 0, 0, 14 + len(head)) + head + data


def tif(dots):
    """24 bits a dot, not packed."""
    data = plot.in_colour(dots).tobytes()
    h, w = dots.shape
    tags = [(0x100, 3, 1, w), (0x101, 3, 1, h), (0x102, 3, 3, 8 + 2 + 12 * 9 + 4), (0x103, 3, 1, 1), (0x106, 3, 1, 2), (0x111, 4, 1, 8 + 2 + 12 * 9 + 4 + 6), (0x115, 3, 1, 3), (0x116, 3, 1, h), (0x117, 4, 1, len(data))]
    return b"II*\0" + struct.pack("<IH", 8, len(tags)) + b"".join(struct.pack("<HHII", *t) for t in tags) + bytes(4) + struct.pack("<HHH", 8, 8, 8) + data


def nearest(rgb):
    """Colours back to the screen's own numbers."""
    own = np.array(list(COLOURS.values()), int)
    flat, back = np.unique(rgb.reshape(-1, 3).astype(int), axis=0, return_inverse=True)
    return np.abs(flat[:, None] - own[None]).sum(axis=2).argmin(axis=1).astype(np.uint8)[back.ravel()].reshape(rgb.shape[:2])


def picture(u, path):
    """A picture this unit made, of its own size; nothing else."""
    raw, w, h = path.read_bytes(), u.look.wide, u.look.high
    if len(raw) < 2 * w * h:                     # not even room for the dots
        raise ValueError("not a picture of this unit")
    if raw[:2] == b"BM":
        at, wide, high, bits = struct.unpack_from("<I", raw, 10)[0], *struct.unpack_from("<ii", raw, 18), struct.unpack_from("<H", raw, 28)[0]
        if (wide, high, bits) != (w, h, 16) or len(raw) < at + 2 * w * h:
            raise ValueError("not a picture of this unit")
        v = np.frombuffer(raw, "<u2", w * h, at).reshape(h, w)[::-1].astype(int)
        return nearest(np.stack([(v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31], axis=2))
    if raw[:4] == b"II*\0" and len(raw) == len(tif(np.zeros((h, w), np.uint8))) and struct.unpack_from("<I", raw, 18)[0] == w:
        return nearest(np.frombuffer(raw, np.uint8, 3 * w * h, len(raw) - 3 * w * h).reshape(h, w, 3))
    raise ValueError("not a picture of this unit")


# ---- any of them
def write(u, path, ending):
    if ending in ("s1p", "s2p"):
        path.write_text(snp(u, ending == "s2p"), encoding="ascii", newline="")
    elif ending in ("bmp", "tif"):
        box, u.box = u.box, None
        path.write_bytes((bmp if ending == "bmp" else tif)(plot.picture(u)))
        u.box = box
    elif ending == "cal":
        path.write_text(json.dumps({"unit": u.look.name, "p": u.p, "cal": u.cal.kept()}), encoding="utf-8")
    else:                                        # the real one writes its program out here; ours tells what it is instead
        path.write_text(f"Homebrew VNA {plot.VERSION}, works like a NanoVNA-{u.look.name}. There is no firmware to dump: it is a program on the PC.\r\n", encoding="ascii", newline="")


def load(u, path, ending):
    if ending in ("s1p", "s2p"):
        load_snp(u, path, ending == "s2p")
    elif ending in ("bmp", "tif"):
        u.files.shown = picture(u, path)
    elif ending == "cal":
        kept = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(kept, dict) or kept.get("unit") != u.look.name:
            raise ValueError("of another unit")
        cal.back(kept["cal"] if isinstance(kept.get("cal"), dict) else {}, u.bench.raw)       # raises before anything is taken over
        u._load(kept, None)


class Browser:
    """The list of the card's files of one kind, ten to a column."""
    def __init__(self):
        self.folder, self.ending, self.files, self.page, self.deleting, self.now, self.shown = None, "", [], 0, False, 0, None

    def open(self, folder, ending):
        self.folder, self.ending, self.page, self.deleting = folder, ending, 0, False
        self.read()

    def read(self):
        self.files = sorted((p for p in self.folder.iterdir() if p.is_file() and p.suffix.lower() == "." + self.ending), key=lambda p: p.name.lower())
        self.page = min(self.page, max(0, (len(self.files) - 1) // 10))

    def pages(self, look):
        return max(1, -(-len(self.files) // self.on_page(look)))

    @staticmethod
    def on_page(look):
        return look.wide // 160 * 10

    def page_files(self, look):
        n = self.on_page(look)
        return self.files[self.page * n:(self.page + 1) * n]

    def press(self, u, n):
        """One of the list's keys."""
        if n in (0, 1):
            self.page = (self.page + (1 if n else -1)) % self.pages(u.look)
        elif n == 2:
            u.mode = "plot"
        elif n == 3:
            self.deleting = not self.deleting
        else:
            at = self.page * self.on_page(u.look) + n - 4
            if at >= len(self.files):
                return
            if self.deleting:                    # never really gone: put aside beside the card
                aside = self.folder.parent / "deleted"
                aside.mkdir(exist_ok=True)
                try:
                    self.files[at].replace(aside / self.files[at].name)
                except OSError as e:
                    print("not deleted:", e, flush=True)
                self.deleting = False
                u.chosen = -1
                self.read()
                return
            self.now = at
            u.open_file(self.files[at], self.ending)

    def turn(self, u, way):
        """Beside a picture that is shown: the one before (0), the next (1), or away with it."""
        if way is None or not self.files:
            u.mode = "plot"
            return
        self.now = (self.now + (1 if way else -1)) % len(self.files)
        u.open_file(self.files[self.now], self.ending)
