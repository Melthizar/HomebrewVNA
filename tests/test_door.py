#!/usr/bin/env python3
"""Tries the phone's door: closed it is closed; only the right number lets a phone in, only its own key keeps it in; nobody else gets anything. On this PC only: nothing is
opened to the network here.

    python tests/test_door.py

Code written by Anthropic's Claude Opus.
"""
import http.client
import json
import pathlib
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pc"))
import bench_app
import door

PC = 8874
door.PORT = 8875


def ask(port, path, body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("POST" if body is not None else "GET", path, None if body is None else json.dumps(body), headers)
    r = c.getresponse()
    data = r.read()
    return r.status, data, r


def main():
    for at, home in (("192.168.0.7", True), ("10.1.2.3", True), ("172.20.1.1", True), ("172.40.1.1", False), ("100.100.1.1", False), ("8.8.8.8", False), ("127.0.0.1", False), ("::1", False), ("x", False)):
        assert door.private(at) == home, at
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = pathlib.Path(folder)
        b = bench_app.Bench(bench_app.Pretend(), home)
        b.door = door.Door(lambda gate: bench_app.handler(b, door.PORT, gate), home, b.changed, address=lambda: "127.0.0.1", lets=lambda a: a == "127.0.0.1")
        server = ThreadingHTTPServer(("127.0.0.1", PC), bench_app.handler(b, PC))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        pc = lambda do: ask(PC, "/api/phone", {"do": do})[0]
        state = lambda: json.loads(ask(PC, "/api/state")[1])["phone"]
        end = time.monotonic() + 10
        while not b.pico and time.monotonic() < end:
            time.sleep(0.05)
        # closed: nothing listens
        assert not state()["open"]
        try:
            ask(door.PORT, "/")
            raise AssertionError("a closed door answered")
        except ConnectionRefusedError:
            pass
        assert pc("open") == 200 and pc("x") == 400
        s = state()
        assert s["open"] and s["at"] == "127.0.0.1:8875" and len(s["number"]) == 6 and s["number"].isdigit()
        # without a key: the page that asks, and nothing else
        code, page, _ = ask(door.PORT, "/")
        assert code == 200 and b"six figures" in page and b"bench.js" not in page
        for path in ("/api/state", "/bench.js", "/index.html", "/api/nano/screen", "/api/s1p?id=x", "/ui/theme.css"):
            assert ask(door.PORT, path)[0] == 403, path
        for path, body in (("/api/sweep", {"from": 2, "to": 3}), ("/api/phone", {"do": "open"}), ("/api/nano/power", {})):
            assert ask(door.PORT, path, body)[0] == 403, path
        assert ask(door.PORT, "/", Host="elsewhere.example")[0] == 403 and ask(door.PORT, "/api/number", {"number": s["number"]}, Origin="http://elsewhere.example")[0] == 403
        # five wrong ones, and even the right one is worth nothing
        for k in range(5):
            assert ask(door.PORT, "/api/number", {"number": "x" if k else f"{(int(s['number']) + 1) % 10 ** 6:06}"})[0] == 403
        assert ask(door.PORT, "/api/number", {"number": s["number"]})[0] == 403 and "thrown away" in state()["word"] and not state()["number"]
        for nonsense in ([], "x", {"number": None}, {"number": {"a": 1}}):
            assert ask(door.PORT, "/api/number", nonsense)[0] == 403
        # a new number, too late
        pc("open")
        n = state()["number"]
        b.door.until = time.monotonic() - 1
        assert ask(door.PORT, "/api/number", {"number": n})[0] == 403 and not state()["number"]
        door.GOOD_FOR = 0.3                                                       # by itself it goes off the page, and says so
        pc("open")
        n_was = b.n
        time.sleep(0.6)
        assert not state()["number"] and "ran out" in state()["word"] and b.n > n_was
        door.GOOD_FOR = 180
        # the right one, in time: a key, for one phone only
        pc("open")
        n = state()["number"]
        code, _, r = ask(door.PORT, "/api/number", {"number": n}, **{"User-Agent": "a phone"})
        cookie = r.headers["Set-Cookie"]
        assert code == 200 and "HttpOnly" in cookie and "SameSite=Strict" in cookie
        assert ask(door.PORT, "/api/number", {"number": n})[0] == 403 and state()["phones"] == 1
        key = cookie.split(";")[0]
        assert key.split("=")[1] not in (home / "phones.json").read_text() and "a phone" in (home / "phones.json").read_text()
        # with it: everything the page can do, but not the door
        code, page, _ = ask(door.PORT, "/", Cookie=key)
        assert code == 200 and b"bench.js" in page
        for path in ("/bench.js", "/ui/theme.css", "/api/state", "/api/nano/colours", "/api/nano/screen?seen=-1"):
            assert ask(door.PORT, path, Cookie=key)[0] == 200, path
        assert ask(door.PORT, "/api/face", {"face": "jobs"}, Cookie=key)[0] == 200 and b.face == "jobs"
        assert ask(door.PORT, "/api/phone", {"do": "forget"}, Cookie=key)[0] == 403
        pc("open")
        assert state()["number"] and not json.loads(ask(door.PORT, "/api/state", Cookie=key)[1])["phone"]["number"]        # a phone does not see the next one's
        assert ask(door.PORT, "/api/face", {"face": "nano"}, Cookie=key, Origin="http://elsewhere.example")[0] == 403 and b.face == "jobs"
        assert ask(door.PORT, "/api/state", Cookie=key, Host="elsewhere.example")[0] == 403 and ask(door.PORT, "/api/state", Cookie=key[:-1] + ("0" if key[-1] != "0" else "1"))[0] == 403
        assert ask(PC, "/api/state", Cookie=key, Host="127.0.0.1:8875")[0] == 403
        # from elsewhere than the home network: nothing, key or not
        b.door.lets = door.private
        assert ask(door.PORT, "/", Cookie=key)[0] == 403 and ask(door.PORT, "/")[0] == 403
        b.door.lets = lambda a: a == "127.0.0.1"
        # it is known again after a new start; forgotten, it is not
        assert len(door.Door(None, home, None).phones) == 1
        assert pc("forget") == 200 and ask(door.PORT, "/api/state", Cookie=key)[0] == 403 and state()["phones"] == 0
        assert pc("close") == 200
        time.sleep(0.8)
        try:
            ask(door.PORT, "/", Cookie=key)
            raise AssertionError("a closed door answered")
        except (ConnectionRefusedError, TimeoutError):
            pass
        assert pc("open") == 200 and pc("close") == 200
        b.door.address = lambda: None
        assert pc("open") == 400
        (home / "phones.json").write_text("[1, {}]")
        assert door.Door(None, home, None).phones == []
        b.nano.close()
        server.shutdown()
    print("all right: closed, asked, five wrong ones, too late, one phone a number, its key, no door for others, forgotten, closed")


if __name__ == "__main__":
    main()
