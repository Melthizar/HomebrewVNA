#!/usr/bin/env python3
"""Tries the antenna bench from end to end with the made-up Pico: the setting, a sweep, the proof, keeping, comparing, and what it must refuse.

    python tests/test_bench.py

Code written by Anthropic's Claude Opus.
"""
import json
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
import bench_mcp
import sums
import tones

bench_app.SPACING = 1e6                                                    # a coarse setting, so that the test is quick
PORT = 8871


def ask(path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data, headers or {}), timeout=10) as r:
        raw = r.read()
    return json.loads(raw) if r.headers["Content-Type"] == "application/json" else raw.decode()


def refused(path, body=None, headers=None):
    try:
        ask(path, body, headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())["error"]
    raise AssertionError(f"{path} {body} was let through")


def till(right, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        s = ask("/api/state")
        if right(s):
            return s
        time.sleep(0.05)
    raise AssertionError(f"never came: {({k: s[k] for k in ('doing', 'trouble', 'pico', 'health')})}")


class Converter:
    """pico/bench.py's measure(), made up: three pins' looks that hold what Pretend says."""
    def __init__(self, device, program=bench_app.OnTheCable.PROGRAM):
        self.device, self.program = device, program

    def vitals(self):
        return self.device.vitals() | {"program": self.program, "volts": None, "wifi": -55}

    def rest(self):
        pass

    def measure(self, pll, steps, ticks, count):
        f = tones.frequency(pll, steps)
        m = next(self.device.rows([(f,)], 0))[1]
        at = (np.arange(count)[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER
        size = np.array([m / 2, -m / 2, 1.0])
        self.looks = (2048 + 900 * np.real(size * np.exp(2j * np.pi * f * at))).round().astype("<u2")
        return self.looks.tobytes()

    def add_up(self, count, step, quiet):
        """What pico/bench.py's add_up() gives (test_pico.py tries that one itself)."""
        y = (self.looks - self.looks.mean(axis=0)) * np.hanning(count)[:, None]
        waves = [np.exp(2j * np.pi * s / 2 ** 32 * np.arange(count)) for s in (step, *quiet)]
        s = [32767 / 128 * (y * w[:, None]).sum(axis=0) for w in waves]
        return [round(float(v)) for p in s[0] for v in (p.real, p.imag)] + [0] + [round(float(v)) for p in s[1:] for v in (p[2].real, p[2].imag)]


def try_the_air(folder, bench):
    import importlib.util
    import socket
    spec = importlib.util.spec_from_file_location("pico_main", pathlib.Path(__file__).resolve().parents[1] / "pico" / "main.py")
    pico = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pico)
    pico.TABLE = str(folder / "on-the-pico.json")
    number, door = "e661pretend00001", socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            try:
                line, _ = door.accept()
            except OSError:
                return
            with line, line.makefile("rwb", buffering=0) as file:
                try:
                    pico.talk(file, "the key", Converter(bench.device, program[0]), "a word")
                except OSError:
                    pass
    program = [bench_app.OnTheCable.PROGRAM]
    threading.Thread(target=serve, daemon=True).start()
    wifi = folder / "wifi"
    wifi.mkdir()
    place = {"address": "127.0.0.1", "port": door.getsockname()[1]}
    (wifi / f"{number}.json").write_text(json.dumps({"key": "wrong"} | place))
    air = bench_app.OverTheAir(wifi)
    try:
        air.vitals()
        raise AssertionError("a wrong key was let in")
    except RuntimeError as e:
        assert "right key" in str(e), e
    (wifi / f"{number}.json").write_text(json.dumps({"key": "the key"} | place))
    assert air.vitals()["wifi"] == -55 and air.kept() == ""
    air.keep(bench._as_text())
    assert air.kept() == bench._as_text()
    bench.device.plug = "100"
    plan = tones.plan([3e6, 7e6, 14e6, 27e6, 50e6], table=bench.makes)
    for (f, m, over), t in zip(air.rows(plan, 2), plan):
        g = sums.corrected(m, sums.between(bench.grid, bench.table, f))
        assert f == t[0] and abs(sums.swr(g) - 2) < 0.2, (f, sums.swr(g))         # a coarse table (SPACING above)
    assert len(air.wave(plan[0])) == 3
    try:
        list(air.air.looks([(1, 2)], 10))
        raise AssertionError("nonsense was answered")
    except RuntimeError as e:
        assert "ValueError" in str(e), e
    assert air.vitals()["id"] == number                                      # and the line still lives
    assert air.fast is None                                                  # that program cannot sum by itself: never asked to
    air.close()                                                              # it talks with one PC at a time
    program[0] = bench_app.OnTheCable.NEWEST                                 # the newer one sums by itself: tried against the bare looks on the first tones, then used
    assert air.vitals()["program"] == bench_app.OnTheCable.NEWEST
    many = tones.plan(np.linspace(2e6, 50e6, 40), table=bench.makes)
    rows = sorted(air.rows(many, 1))
    asked, air.air.looks = air.air.looks, lambda *a: (_ for _ in ()).throw(AssertionError("the bare looks were asked for again"))
    again = sorted(air.rows(many, 1))
    air.air.looks = asked
    assert air.fast is True and [r[0] for r in rows] == [r[0] for r in again] == [t[0] for t in many]
    assert max(abs(a[1] - b[1]) for a, b in zip(rows, again)) < 4e-3 and min(r[2] for r in again) > 40, [r[2] for r in again]
    program[0] = bench_app.OnTheCable.PROGRAM
    air.close()
    assert air.fast is None
    far = bench_app.Bench(bench_app.Nearest(wifi, air_only=True), folder / "home")
    end = time.monotonic() + 10
    while not far.pico and time.monotonic() < end:
        time.sleep(0.05)
    assert far.vitals["by"] == "Wi-Fi" and len(far.grid) == len(bench.grid)   # the table came over the air
    far.device.close()
    air.close()
    door.close()


def main():
    sums.try_out()
    for simple in (False, True):
        for f, pll, steps, ticks in tones.plan([7e6, 14.2e6, 27.2e6, 50e6], simple=simple):
            assert abs(tones.frequency(pll, steps) - f) < 0.001 and ticks >= 96 and 48e6 <= tones.clock(pll) <= 133e6 and (not simple or steps % 2 == 0 and pll >> 16 == 1)
    assert len(tones.plan(np.linspace(26.9e6, 27.5e6, 121))) > 10
    for f, *_ in tones.plan(np.concatenate([np.arange(1e6, 60e6, 0.1e6), [8.38e6, 13.385e6, 25.6e6, 5e6, 10e6, 37.9e6]])):
        assert not any(lo * 1e6 <= f <= hi * 1e6 for lo, hi in tones.KEPT_OUT) and f < 54e6, f
    with tempfile.TemporaryDirectory() as folder:
        home = pathlib.Path(folder)
        bench = bench_app.Bench(bench_app.Pretend(), home)
        server = ThreadingHTTPServer(("127.0.0.1", PORT), bench_app.handler(bench, PORT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        s = till(lambda s: s["pico"])
        assert s["pico"] == "Pretend Pico W" and s["vitals"]["volts"] == 4.85 and not s["ready"]
        assert ask(f"/api/state?seen={ask('/api/state')['n']}").keys() == {"n"}
        # refusals
        assert refused("/api/sweep", {"from": 2, "to": 30})[1].startswith("set it first")
        assert refused("/api/set", {"what": "nonsense"})[0] == 400 and refused("/api/set", {"what": "known", "ohm": 2})[0] == 400
        assert refused("/api/save", {"name": "x"})[0] == 400 and refused("/api/nothing", {})[0] == 400
        assert refused("/api/state", headers={"Origin": "http://elsewhere.example"})[0] == 403
        assert refused("/api/state", headers={"Host": "elsewhere.example"})[0] == 403
        for path in ("/../bench_app.py", "/..%2fbench_app.py", "/ui/../data/x.css"):
            assert refused(path)[0] == 404
        # a loose wire: open and short alike
        for step in ("open", "short"):
            ask("/api/set", {"what": step})
            till(lambda s, step=step: step in s["set_at"] and not s["doing"])
        assert "wire is loose" in ask("/api/state")["health"]
        ask("/api/pretend", {"on_the_plug": "short"})
        ask("/api/set", {"what": "short"})
        till(lambda s: not s["doing"] and not s["health"])
        # the resistor left off
        ask("/api/pretend", {"on_the_plug": "open"})
        ask("/api/set", {"what": "known", "ohm": 50})
        till(lambda s: s["ready"] and not s["doing"])
        assert "reads like OPEN" in ask("/api/state")["health"]
        ask("/api/pretend", {"on_the_plug": "50"})
        ask("/api/set", {"what": "known", "ohm": 50})
        s = till(lambda s: s["ready"] and not s["doing"] and not s["health"])
        assert not s["live"] and len(s["hear"]) > 25 and s["over"] == [1.0, 54.0]
        # the box wrong: told, and put right without measuring again
        ask("/api/ohm", {"ohm": 330})
        till(lambda s: s["table_on_pico"] and not s["doing"] and s["ohm"] == 330)
        assert "looks like about" in ask("/api/state")["health"] and refused("/api/ohm", {"ohm": 2})[0] == 400
        ask("/api/ohm", {"ohm": 50})
        assert not ask("/api/state")["health"]
        # the proof: 100 ohm must read SWR 2
        ask("/api/pretend", {"on_the_plug": "100"})
        ask("/api/sweep", {"from": 2, "to": 30, "points": 31, "careful": True, "proof": True})
        s = till(lambda s: s["live_at"] and not s["doing"])
        assert s["kind"] == "proof" and abs(s["proof"] - 2) < 0.03
        off = [abs(r[3] - 2) for r in s["live"]]
        assert len(s["live"]) > 25 and max(off) < 0.2 and sorted(off)[len(off) // 2] < 0.03, sorted(off)
        assert len(s["wave"]["pins"]) == 3 and s["speed"] > 0
        # an antenna: best where it was made to be
        ask("/api/pretend", {"on_the_plug": "dipole"})
        ask("/api/sweep", {"from": 5, "to": 9, "points": 41})
        s = till(lambda s: not s["doing"] and s["live"] and s["live"][-1][0] < 9.1 and s["best"]["swr"] < 2)
        assert abs(s["best"]["mhz"] - 7.1) < 0.15 and s["kind"] == "" and s["proof"], s["best"]
        ask("/api/target", {"mhz": 7.4})
        j = ask("/api/state")["judged"]
        assert j["hint"]["do"] == "SHORTEN" and 2 < j["hint"]["percent"] < 6, j
        ask("/api/target", {"mhz": 20})
        assert ask("/api/state")["judged"] is None and refused("/api/target", {"mhz": 200})[0] == 400
        ask("/api/target", {"mhz": None})
        ask("/api/save", {"name": "Dipole <b>7</b>", "note": "a try"})
        run = ask("/api/state")["runs"][0]
        assert run["name"] == "Dipole <b>7</b>" and ask(f"/api/s1p?id={run['id']}").splitlines()[1] == "# HZ S RI R 50"
        ask("/api/show", {"id": run["id"], "on": True})
        assert ask("/api/state")["shown"][0]["id"] == run["id"]
        ask("/api/rename", {"id": run["id"], "name": "Dipole, attic"})
        assert refused("/api/show", {"id": "../../x", "on": True})[0] == 400 and refused("/api/rename", {"id": "../../x", "name": "y"})[0] == 400
        # Claude's tools, on the same bench
        bench_mcp.APP = f"http://127.0.0.1:{PORT}"
        tool = lambda which, /, **a: bench_mcp.handle({"id": 1, "method": "tools/call", "params": {"name": which, "arguments": a}})["result"]
        words = lambda *a, **k: (lambda r: r["content"][0]["text"] if not r.get("isError") else (_ for _ in ()).throw(AssertionError(r)))(tool(*a, **k))
        ask("/api/pretend", {"on_the_plug": "100"})
        assert "RIGHT" in words("bench_proof") and "WRONG" in words("bench_proof", ohm=330)
        said = words("bench_measure", **{"from": 3, "to": 9, "points": 13, "times": 3, "name": "A hundred"})
        assert "3 times" in said and "kept as" in said, said
        kept = ask("/api/state")["runs"][0]
        assert "A hundred" in words("bench_status") and "A hundred" in words("bench_kept", id=kept["id"], show=False)
        assert "not measured" in words("bench_target", mhz=27) and "look wider" in words("bench_target", mhz=7) and "no wished" in words("bench_target")
        assert "over and over" in words("bench_nonstop") and tool("bench_measure")["isError"] and words("bench_stop") == "stopped"
        till(lambda s: not s["doing"])
        assert tool("bench_set", what="known")["isError"] and tool("nonsense")["isError"] and "50 ohm" in words("bench_known_ohm", ohm=50)
        assert len(bench_mcp.handle({"id": 2, "method": "tools/list"})["result"]["tools"]) == 14
        ask("/api/pretend", {"on_the_plug": "dipole"})
        said = words("bench_job", job="check", mhz=7.4)
        assert "SHORTEN" in said and "best spot" in said, said
        assert "40 M" in words("bench_job", job="bands") and "WHOLE" not in words("bench_job", job="cable", type="RG-58", feet=25) and tool("bench_job", job="x")["isError"] and tool("bench_job", job="check", band="x")["isError"]
        assert "2 inches" in words("bench_wire", inches=2) and "0 inches" in words("bench_wire", inches=0) and tool("bench_set", what="more")["isError"]
        assert "nano now" in words("bench_face", face="nano") and words("bench_nano", line="sweep").split()[-1].isdigit() and words("bench_nano", lever="press", tap=[5, 5], model="H4") == "done" and tool("bench_nano", tap=[1])["isError"]
        assert "bench now" in words("bench_face", face="bench") and tool("bench_face", face="x")["isError"]
        # over and over, then stopped
        ask("/api/sweep", {"from": 6, "to": 8, "points": 21, "again": True})
        time.sleep(1)
        assert ask("/api/state")["doing"] == "sweep"
        ask("/api/stop", {})
        till(lambda s: not s["doing"])
        # nonstop ends by itself
        bench_app.LONGEST_NONSTOP = 1
        ask("/api/sweep", {"from": 6, "to": 8, "points": 11, "again": True})
        till(lambda s: "by itself" in s["word"] and not s["doing"])
        # started afresh it knows its setting and its runs
        def up(device, home):
            b = bench_app.Bench(device, home)
            end = time.monotonic() + 10
            while not b.pico and time.monotonic() < end:
                time.sleep(0.05)
            return b
        again = up(bench_app.Pretend(), home)
        assert len(again.grid) == len(bench.grid) and sorted(r["name"] for r in again.runs.values()) == ["A hundred", "Dipole, attic"]
        assert again.device.storage == again._as_text()                     # a Pico without its table gets the PC's
        # the table comes back from the Pico alone, on a PC that never saw it; the newer one wins; another Pico has none; nonsense is not taken
        with tempfile.TemporaryDirectory() as far:
            far = pathlib.Path(far)
            alone = up(bench.device, far / "a")
            assert len(alone.grid) == len(bench.grid) and abs(alone.table - bench.table).max() < 1e-3 and alone.set_ohm == 50 and alone.state(-1)["table_on_pico"]
            assert (far / "a" / "settings" / "e661pretend00001.json").exists()
            newer = bench_app.Pretend()
            newer.storage = bench.device.storage.replace("\"ohm\":50.0", "\"ohm\":51.0").replace("\"known\":\"20", "\"known\":\"21", 1)
            assert up(newer, far / "a").set_ohm == 51
            assert not len(up(bench_app.Pretend("another0002"), far / "a").grid)
            broken = bench_app.Pretend("broken0003")
            broken.storage = "{\"steps\": 7}"
            assert not len(up(broken, far / "a").grid)
        # over the Wi-Fi: the Pico's own main.py, run here on a made-up converter; the right numbers, the table both ways, a wrong key, a lost line
        with tempfile.TemporaryDirectory() as far:
            try_the_air(pathlib.Path(far), bench)
        # a Pico that goes away is told, and found again
        gone = bench.device.vitals
        bench.device.vitals = lambda: (_ for _ in ()).throw(OSError("the cable was pulled"))
        bench.jobs.put(lambda: bench.device.vitals())
        till(lambda s: "cable was pulled" in s["trouble"] and not s["pico"])
        bench.device.vitals = gone
        till(lambda s: s["pico"] and not s["trouble"])
        server.shutdown()
    print("all right: setting, proof, sweep, keeping, refusing, Claude's tools, a pulled cable")


if __name__ == "__main__":
    main()
