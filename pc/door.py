"""The way for a phone to the bench: a door of its own on the home network, closed unless it is opened on the PC's page.

Opened, it shows an address and a number of six figures, good for three minutes and five tries. The phone goes to the address and types the number once; from then on it carries a
key of its own (a cookie no script can read), and the door knows it again. Whoever has no such key gets the page that asks for the number, and nothing else. It listens on one address, the one
the PC has at home, never on all of them, and lets in only what comes from the same kind of private address. Closed is closed: nothing listens then.

What a phone may do is what the page can do: it can make the Pico send. So: only one's own.

Code written by Anthropic's Claude Opus.
"""
import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from http.server import ThreadingHTTPServer

PORT = 8867
GOOD_FOR, TRIES = 180, 5                         # seconds a number is good; wrong ones before it is thrown away
ASK = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="darkreader-lock"><title>Homebrew VNA</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#08090a;color:#e8ebef;font:16px/24px "Segoe UI",Roboto,sans-serif}form{display:grid;gap:16px;width:min(320px,calc(100vw - 32px))}
h1{margin:0;font-size:20px;letter-spacing:.14em;color:#58b0ff}p{margin:0;color:#9aa3ae}input{height:64px;border:1px solid #2b2e34;border-radius:8px;background:#0c0d0f;color:#fff;font:600 32px "Bahnschrift",Roboto,sans-serif;letter-spacing:.3em;text-align:center;width:100%}
button{height:52px;border:1px solid #45484e;border-radius:8px;background:#202226;color:#5cff7a;font:700 16px "Segoe UI",Roboto,sans-serif;letter-spacing:.08em}#no{color:#ff9a62;min-height:24px}</style></head><body>
<form id="f"><h1>HOMEBREW VNA</h1><p>Type the six figures the bench's page on the PC shows.</p><input id="n" inputmode="numeric" autocomplete="off" maxlength="6" aria-label="the six figures"><button>LET ME IN</button><p id="no"></p></form>
<script>document.getElementById("f").onsubmit=async e=>{e.preventDefault();const r=await fetch("/api/number",{method:"POST",body:JSON.stringify({number:document.getElementById("n").value})});if(r.ok)location.reload();else document.getElementById("no").textContent=(await r.json()).error};</script></body></html>"""


def home_address():
    """The PC's own address on the home network: the one it would send from. Nothing is sent. None when that is no private one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))          # an address that belongs to nobody: only asked which way it would go
            at = s.getsockname()[0]
        except OSError:
            return None
    return at if private(at) else None


def private(at):
    """An address of a home network: not the whole world's, not this very PC's, not a tunnel's (100.64 and up)."""
    try:
        a = ipaddress.ip_address(at)
    except ValueError:
        return False
    return a.version == 4 and any(a in ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12"))


class Door:
    def __init__(self, page, home, changed, address=home_address, lets=private):
        """page(gate) -> the request handler for a gate; changed(): something here is different, the page wants to know. address and lets are for the tests."""
        self.page, self.path, self.changed, self.address, self.lets = page, home / "phones.json", changed, address, lets
        self.server, self.at, self.number, self.until, self.wrong, self.word = None, "", "", 0.0, 0, ""
        self.lock = threading.RLock()
        try:
            self.phones = [p for p in json.loads(self.path.read_text(encoding="utf-8")) if len(p["key"]) == 64]
        except (OSError, ValueError, KeyError, TypeError):
            self.phones = []

    # ---- on the PC
    def do(self, what):
        with self.lock:
            if what == "open":
                self._open()
                self.number, self.until, self.wrong, self.word = f"{secrets.randbelow(10 ** 6):06}", time.monotonic() + GOOD_FOR, 0, ""
                late = threading.Timer(GOOD_FOR, self._ran_out, (self.number,))
                late.daemon = True
                late.start()
            elif what == "close":
                self._close()
            elif what == "forget":
                self.phones = []
                self._keep()
            else:
                raise ValueError("open, close or forget")
        self.changed()

    def _ran_out(self, number):
        """The number that was shown is worth nothing any more: off the page."""
        with self.lock:
            if self.number != number:
                return
            self.number, self.word = "", "The number ran out."
        self.changed()

    def _open(self):
        if self.server:
            return
        at = self.address()
        if not at:
            raise ValueError("this PC has no address on a home network now")
        try:
            self.server = ThreadingHTTPServer((at, PORT), self.page(self))
        except OSError as e:
            raise ValueError(f"the door cannot be opened at {at}: {e.strerror or e}") from e
        self.server.daemon_threads = True
        self.at = f"{at}:{PORT}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _close(self):
        if self.server:
            server, self.server = self.server, None
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()
        self.at = self.number = ""

    def _keep(self):
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(self.phones), encoding="utf-8")
        fresh.replace(self.path)

    def state(self):
        with self.lock:
            left = self.until - time.monotonic()
            return {"open": bool(self.server), "at": self.at, "number": self.number if self.number and left > 0 else "", "phones": len(self.phones), "word": self.word}

    # ---- at the door
    def knows(self, request):
        """May this request in? From a private address, to this very door, with the key of a phone that was let in."""
        if not self.lets(request.client_address[0]) or request.headers.get("Host", "") != self.at or request.headers.get("Origin") not in (None, f"http://{self.at}"):
            return False
        for part in request.headers.get("Cookie", "").split(";"):
            name, _, key = part.strip().partition("=")
            if name == "bench":
                hashed = hashlib.sha256(key.encode()).hexdigest()
                with self.lock:
                    return any([hmac.compare_digest(hashed, p["key"]) for p in self.phones])
        return False

    def may_ask(self, request):
        """One without a key may see the page that asks for the number, from the home network only."""
        return self.lets(request.client_address[0]) and request.headers.get("Host", "") == self.at and request.headers.get("Origin") in (None, f"http://{self.at}")

    def try_number(self, number, who):
        """The right number -> a key for that phone. A wrong one raises ValueError, five of them end the number."""
        with self.lock:
            if not self.number or time.monotonic() > self.until:
                raise ValueError("no number is good now: press PHONE on the PC for a new one")
            if not hmac.compare_digest(str(number).encode(), self.number.encode()):
                self.wrong += 1
                if self.wrong >= TRIES:
                    self.number, self.word = "", "Five wrong numbers: that one is thrown away."
                    self.changed()
                raise ValueError("that is not it")
            self.number = ""                     # good for one phone
            key = secrets.token_hex(32)
            self.phones = self.phones[-7:] + [{"key": hashlib.sha256(key.encode()).hexdigest(), "at": time.strftime("%Y-%m-%d %H:%M"), "who": who[:80]}]
            self._keep()
            self.word = "A phone was let in."
        self.changed()
        return key
