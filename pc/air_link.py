"""The antenna bench's line to a Pico W over the home Wi-Fi: finds it, shows it the key, and asks (what it answers to: pico/main.py).

Used by bench_app.py. The keys and last addresses are kept in data/bench/wifi/<the Pico's number>.json, written by wifi_setup.py.

Code written by Anthropic's Claude Opus.
"""
import hashlib
import json
import select
import socket
import time

from door import home_address

PORT = 8863


class AirError(RuntimeError):
    """What went wrong on the way, or on the Pico."""


def look_round(seconds=1.5, port=PORT):
    """Every bench Pico that answers: {its number: (address, port)}. Called out on each network of this PC by itself: a call to "everybody" goes out on only one
    of them, and that may be one no Pico is on."""
    found, calls = {}, []
    try:
        own = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:                                                             # a PC that does not know its own name
        own = []
    for mine in {*own, home_address() or "127.0.0.1", "127.0.0.1"}:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((mine, 0))
            calls.append((s, "127.0.0.1" if mine == "127.0.0.1" else "255.255.255.255"))
        except OSError:
            s.close()
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not found:
            for s, to in calls:
                try:
                    s.sendto(b"antenna bench?", (to, port))
                except OSError:
                    pass
            until = time.monotonic() + 0.4
            while (left := until - time.monotonic()) > 0:
                for s in select.select([s for s, _ in calls], [], [], left)[0]:
                    try:
                        said, who = s.recvfrom(200)
                        told = json.loads(said)
                        found[str(told["id"])] = (who[0], int(told["port"]))
                    except (OSError, ValueError, KeyError, TypeError):
                        pass
    finally:
        for s, _ in calls:
            s.close()
    return found


class Air:
    """One Pico over the Wi-Fi."""
    def __init__(self, folder):
        self.folder, self.line, self.file = folder, None, None

    def known(self):
        """The Picos that were given the Wi-Fi: {number: {"key", "address"}}."""
        out = {}
        for p in sorted(self.folder.glob("*.json")):
            try:
                out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return out

    def open(self):
        known = self.known()
        if not known:
            raise AirError("no Pico on the USB; and none was given the Wi-Fi yet (wifi_setup.py)")
        tries = [(n, (k["address"], k.get("port", PORT))) for n, k in known.items() if k.get("address")]
        why = "no Pico on the USB, and none answers on the Wi-Fi"
        for round_ in (tries, None):
            for number, place in round_ if round_ is not None else [(n, p) for n, p in look_round().items() if n in known]:
                try:
                    self._shake(place, known[number]["key"])
                    if known[number].get("address") != place[0]:
                        known[number]["address"] = place[0]
                        (self.folder / f"{number}.json").write_text(json.dumps(known[number]), encoding="utf-8")
                    return
                except AirError as e:
                    why = str(e)
                    self.close()
                except OSError:
                    self.close()
        raise AirError(why)

    def _shake(self, place, key):
        self.line = socket.create_connection(place, timeout=3)
        self.line.settimeout(20)
        self.line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.file = self.line.makefile("rb")
        word = self.file.readline(200).strip().decode(errors="replace")
        self.line.sendall(hashlib.sha256((key + word).encode()).hexdigest().encode() + b"\n")
        self._good(self.file.readline(300))

    @staticmethod
    def _good(line):
        """A line of the Pico's; what it says went wrong, and a line that ended, are raised."""
        if not line:
            raise AirError("the Wi-Fi line to the Pico was lost")
        if line.startswith(b"!"):
            raise AirError(line[1:].decode(errors="replace").strip())
        return line

    def _all(self, size):
        data = self.file.read(size)
        if len(data) != size:
            raise AirError("the Wi-Fi line to the Pico was lost")
        return data

    def ask(self, **what):
        if self.line is None:
            self.open()
        self.line.sendall(json.dumps(what, separators=(",", ":")).encode() + b"\n")

    def vitals(self):
        self.ask(do="vitals")
        return json.loads(self._good(self.file.readline(4000)))

    def looks(self, tones, count, times=1):
        """The bare looks of every tone: yields (pll, steps, ticks, bytes)."""
        self.ask(do="tell", tones=[list(t) for t in tones], count=count, times=times)
        while (line := self._good(self.file.readline(300))) != b"end\n":
            pll, steps, ticks, size = map(int, line.split())
            yield pll, steps, ticks, self._all(size)

    def sums(self, orders, count, times=1):
        """The sums the Pico made itself, a list for every look: bench.py's add_up()."""
        self.ask(do="sum", tones=orders, count=count, times=times)
        out = []
        while (line := self._good(self.file.readline(2000))) != b"end\n":
            out.append(json.loads(line))
        return out

    def kept(self):
        self.ask(do="kept")
        return self._all(int(self._good(self.file.readline(300)))).decode()

    def keep(self, text):
        data = text.encode()
        self.ask(do="keep", size=len(data))
        self.line.sendall(data)
        self._good(self.file.readline(300))

    def close(self):
        for thing in (self.file, self.line):
            try:
                if thing:
                    thing.close()
            except OSError:
                pass
        self.line = self.file = None
