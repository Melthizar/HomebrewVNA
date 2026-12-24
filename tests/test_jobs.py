#!/usr/bin/env python3
"""Tries the bench's jobs with the made-up Pico over the page's own way: every job on things whose truth is known, the better sums of the table, and what must be refused.

    python tests/test_jobs.py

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
import cable
import detective
import ear
import fixit
import reader
import sums
import tones

PORT = 8873
bench_app.SPACING = 0.5e6


def ask(path, body=None):
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/{path}", None if body is None else json.dumps(body).encode()), timeout=20) as r:
        return json.loads(r.read())


def refused(path, body):
    try:
        ask(path, body)
    except urllib.error.HTTPError as e:
        assert e.code == 400
        return json.loads(e.read())["error"]
    raise AssertionError(f"{path} {body} was let through")


def quiet(seconds=40):
    end = time.monotonic() + seconds
    time.sleep(0.1)
    while time.monotonic() < end:
        s = ask("state")
        if s["pico"] and not s["doing"] and not s["job"]["running"]:
            assert not s["trouble"], s["trouble"]
            return s
        time.sleep(0.05)
    raise AssertionError("it never ended")


def run(job, plug, part="", **fill):
    ask("pretend", {"on_the_plug": plug})
    ask("job", {"do": "open", "job": job})
    for k, v in fill.items():
        ask("job", {"do": "fill", "name": k, "value": v})
    ask("job", {"do": "go", "with": part})
    a = quiet()["job"]["answer"]
    assert "nan" not in json.dumps(a).lower().replace("nano", ""), a
    return a


def words(a, *keys):
    return " | ".join(" ".join(str(v) for v in x.values()) if isinstance(x, dict) else " ".join(map(str, x)) for k in keys or ("say", "facts", "lines", "ways") for x in a.get(k) or [])


def try_jobs(b):
    # before it is set up: told so, except for the setting itself
    ask("job", {"do": "open", "job": "check"})
    assert "set it up" in refused("job", {"do": "go"})
    # set up, with a wrong part on the way
    ask("job", {"do": "open", "job": "setup"})
    assert ask("state")["job"]["answer"]["go"] == "open"
    run("setup", "open", "open")
    a = run("setup", "open", "short")
    assert "reads like the OPEN" in words(a, "say") and a["go"] == "short", a
    a = run("setup", "short", "short")
    assert a["go"] == "known"
    a = run("setup", "50", "known")
    assert a["go"] == "proof" and a["label"] == "STEP 4 OF 4"
    a = run("setup", "dipole", "proof")
    assert "DOES NOT FIT" in words(a, "say")
    a = run("setup", "100", "proof")
    assert a["headline"] == "SET AND PROVED" and len(b.proved) > 40 and max(p[1] for p in b.proved) < 0.05
    # the check: too long, right, nothing there
    a = run("check", "dipole", target=7.4)
    assert "SHORTEN" in words(a, "say") and 3 < float(words(a, "say").split()[1]) < 5.5 and 1.4 < a["swr"] < 2 and a["chart"]["rows"], a
    a = run("check", "dipole", target=6.8)
    assert "LENGTHEN" in words(a, "say"), a["say"]
    a = run("check", "dipole", target=7.1)
    assert a["word"] == "GOOD" and "LEAVE IT" in words(a, "say") and "may be off by" in words(a, "facts")
    a = run("check", "dipole", target=9.0)                                              # its dip is far off: found by looking wider
    assert "SHORTEN 2" in words(a, "say"), a["say"]
    a = run("check", "open", band="20 M")
    assert "NO MATCH" in words(a, "say") and "none" in words(a, "facts") and a["big"] == "over 99", a
    a = run("bands", "dipole")
    assert len(a["list"]) == 12 and next(r for r in a["list"] if r["name"] == "40 M")["squares"] >= 4 and "40 M" in words(a, "say")
    # live, and stopped
    ask("pretend", {"on_the_plug": "dipole"}), ask("job", {"do": "open", "job": "trim"}), ask("job", {"do": "fill", "name": "target", "value": 7.1}), ask("job", {"do": "go"})
    time.sleep(1)
    s = ask("state")
    assert s["job"]["running"] == "trim" and abs(s["job"]["answer"]["swr"] - 1.24) < 0.08 and "still measuring" in refused("job", {"do": "go"}) and "still measuring" in refused("set", {"what": "open"})
    ask("pretend", {"on_the_plug": "100"})
    time.sleep(1)
    assert abs(ask("state")["job"]["answer"]["swr"] - 2) < 0.1                            # it follows what changes on the plug
    ask("job", {"do": "stop"})
    assert not quiet()["job"]["answer"]["live"]
    # the very ends of the span, where no tone can be made right there: every job still answers; hiss on a high SWR is no jump, a loose contact is one
    ask("pretend", {"on_the_plug": "dipole"})
    for mhz in (1.0, 53.99, 54.0):
        for job in ("check", "hold", "fix"):
            assert run(job, "dipole", "free" if job == "hold" else "", target=mhz)["facts"] is not None and not ask("state")["trouble"], (mhz, job)
    ask("job", {"do": "open", "job": "trim"}), ask("job", {"do": "go"})
    time.sleep(1.5)
    assert not words(ask("state")["job"]["answer"], "say"), ask("state")["job"]["answer"]
    for k in range(8):
        ask("pretend", {"on_the_plug": ("open", "50")[k % 2]})
        time.sleep(0.25)
    assert "IT JUMPS" in words(ask("state")["job"]["answer"], "say")
    ask("job", {"do": "stop"}), quiet(), ask("pretend", {"on_the_plug": "100"}), ask("job", {"do": "fill", "name": "target", "value": 7.1})
    import jobs
    jobs.LONGEST_TRIM = 1
    ask("job", {"do": "go"})
    assert "BY ITSELF" in words(quiet()["job"]["answer"], "say")
    # another job opened while one runs: that one stops
    jobs.LONGEST_TRIM = 180
    ask("job", {"do": "go"})
    time.sleep(0.4)
    ask("job", {"do": "open", "job": "what"})
    quiet()
    # what is it
    for plug, want in (("ring", "RING OF ABOUT 2"), ("dipole", "IN TUNE AT 7.1"), ("100", "RESISTOR OF ABOUT 100"), ("loop", "COIL OF 2.6"), ("open", "NOTHING ON THE PLUG"), ("short", "A SHORT")):
        a = run("what", plug)
        assert want in a["headline"], (plug, a["headline"])
    # mended with the parts at hand
    for _ in range(3):                           # the ring sends nearly all back at 28.4: the made-up Pico's hiss (0.02) puts its 460 ohm anywhere from under 0 to 710, and under 0 there is no way to find
        a = run("fix", "ring", band="10 M")
        if a["ways"]:
            break
    assert a["ways"] and float(a["ways"][0]["then"]) < float(a["big"].replace("over ", "")), a
    assert "NOTHING TO MEND" in words(run("fix", "50", target=14.2), "say")
    # a hand round the cable: nothing changes, or much
    a = run("hold", "dipole", "free", target=7.1)
    assert "NOW HOLD" in a["headline"]
    assert "ONLY A CABLE" in run("hold", "dipole", "held")["headline"]
    load = b.device.load
    b.device.load = lambda f: load(f * 1.04) + 25j
    a = run("hold", "dipole", "held")
    assert "PART OF THE ANTENNA" in a["headline"] and "CHOKE" in words(a, "say"), a
    b.device.load = load
    # a loose contact shows in TRIM
    ask("job", {"do": "open", "job": "trim"}), ask("job", {"do": "go"})
    for k in range(10):
        ask("pretend", {"on_the_plug": "open" if k % 2 else "dipole"})
        time.sleep(0.25)
    ask("job", {"do": "stop"})
    assert "IT JUMPS" in words(quiet()["job"]["answer"], "say")
    # cables
    a = run("cable", "cable", type="RG-58", feet=25)
    assert "WHOLE" in words(a, "say") and abs(float(a["big"]) - 25) < 0.3 and a["word"] == "OPEN END"
    bare = b.device.load                                                                  # 3.5 feet of TV cable behind two clip leads, as the first real one was
    b.device.load = lambda f: complex(cable.behind(sums.impedance(cable.made_up(np.array([f]), [(75, 3.5, 0.82, 1)])[0]), f, 660e-9))
    a = run("cable", "cable", type="RG-6, TV", feet=None)
    assert "CLIP LEADS TAKEN OUT" in words(a, "say") and abs(float(a["big"]) - 3.5) < 0.3 and a["word"] == "OPEN END", a
    b.device.load = bare
    ask("job", {"do": "fill", "name": "type", "value": "RG-58"}), ask("job", {"do": "fill", "name": "feet", "value": 25})
    a = run("cable", "cut")
    speeds = lambda: [k["text"] for k in ask("state")["job"]["keys"] if "SPEED" in k["text"]]
    assert "BROKEN 14 FEET" in words(a, "say") and not speeds(), (a, speeds())                # a cut cable tells nothing of its speed
    a = run("cable", "cable", feet=20)
    assert "LONGER THAN SAID" in words(a, "say") and speeds() == ["KEEP SPEED 0.53"], speeds()
    assert "HOW LONG" in words(run("cable", "cable", feet=None), "say") and "NO CABLE" in run("cable", "dipole")["headline"] and "NOTHING COMES BACK" in run("cable", "50")["headline"]
    a = run("ohms", "cable", "open", feet=25)
    assert "ONE END" in a["word"]
    b.device.load, whole = (lambda f: complex(sums.impedance(cable.made_up(np.array([f]), [(50, 25, 0.66, 1)], 0.001)[0]))), b.device.load
    a = run("ohms", "cable", "shorted")
    assert abs(float(a["big"]) - 50) < 2 and a["word"] == "50 OHM CABLE" and "0.66 of light" in words(a, "facts"), a
    b.device.load = whole
    # listening
    ask("pretend", {"sky": [[0.89, 0.05], [9.58, 0.012]]})
    a = run("listen", "dipole")
    assert a["big"] == "2" and [r["name"] for r in a["list"][:2]] == ["0.890 MHz", "9.580 MHz"] and "LOUD ENOUGH" in words(a, "say"), a
    run("check", "dipole", band="40 M")
    f = b.last_plan[len(b.last_plan) // 2][0]                                             # a station right on one of its tones
    ask("pretend", {"sky": [[f / 1e6, 0.15]]})
    a = run("check", "dipole", band="40 M")
    assert "A STATION COMES IN" in words(a, "say"), a
    ask("pretend", {"sky": []})
    assert "STATION" not in words(run("check", "dipole", band="40 M"), "say") and run("listen", "open")["word"] == "QUIET"
    assert "newest program" in refused("newest", {})
    b.device.program = 4                                                                 # an older Pico: said so, nothing asked of it, and nothing put on it by itself
    b.jobs.put(b._ask_how_it_is)
    time.sleep(0.4)
    assert "CANNOT LISTEN" in run("listen", "open")["headline"] and run("check", "dipole", band="40 M")["word"]
    s = ask("state")
    assert s["newer"] and s["old_program"] and b.device.program == 4
    ask("newest", {})
    s = quiet()
    assert not s["newer"] and b.device.program == bench_app.OnTheCable.NEWEST
    b.device.program = 0                                                                 # no program on it at all: said so, and a press puts it on
    b.jobs.put(b._ask_how_it_is)
    time.sleep(0.4)
    s = ask("state")
    assert s["empty"] and s["newer"] and not s["pico"] and "NEW PROGRAM" in s["trouble"], s["trouble"]
    ask("newest", {})
    end = time.monotonic() + 10
    while not ask("state")["pico"] and time.monotonic() < end:
        time.sleep(0.05)
    s = quiet()
    assert s["pico"] and not s["empty"] and not s["newer"] and not s["trouble"], s["trouble"]
    # what must not go through; what is filled in stays over a new start
    for name, value in (("band", "x"), ("target", 99), ("target", "x"), ("type", "x"), ("feet", -3), ("feet", 5000), ("speed", 7), ("x", 1)):
        said = refused("job", {"do": "fill", "name": name, "value": value})
        assert "float" not in said and "convert" not in said, said
    assert "a frequency from" in refused("job", {"do": "fill", "name": "target", "value": None}) and "a frequency from" in refused("job", {"do": "fill", "name": "target", "value": ""})
    refused("job", {"do": "open", "job": "x"}), refused("job", {"do": "x"}), refused("job", {})
    ask("job", {"do": "fill", "name": "target", "value": 27.185})
    assert ask("state")["job"]["asks"][0]["value"] == "CB" and bench_app.Jobs(b, b.home).given["target"] == 27.185
    (b.home / "jobs.json").write_text('{"band": 7, "feet": "x"')
    assert bench_app.Jobs(b, b.home).given["band"] == "40 M"
    ask("job", {"do": "open", "job": "check"}), run("check", "dipole", band="40 M"), ask("job", {"do": "chart"})
    assert ask("state")["face"] == "bench" and len(ask("state")["live"]) > 30
    # a wrong order inside a job is told on the page; the Pico stays
    b.helper.free = []
    a = run("hold", "dipole", "held", band="40 M")
    assert "NO HAND" in a["headline"] and ask("state")["pico"]
    # the Pico is gone before a job begins: it does not hang for ever
    vitals = b.device.vitals
    b.device.vitals = lambda: (_ for _ in ()).throw(OSError("the cable was pulled"))
    b.jobs.put(b._ask_how_it_is)
    time.sleep(0.4)
    assert "no Pico" in refused("job", {"do": "go"})
    b.pico = "still thought to be there"
    b.jobs.put(lambda: time.sleep(0.5))
    ask("job", {"do": "go", "with": "free"})
    assert ask("state")["job"]["running"] == "hold"
    b.pico = ""
    time.sleep(1)
    assert not ask("state")["job"]["running"]
    b.device.vitals = vitals
    end = time.monotonic() + 10
    while not ask("state")["pico"] and time.monotonic() < end:
        time.sleep(0.1)
    # the Pico goes away in the middle of a job: told, and the next one works
    rows = b.device.rows
    b.device.rows = lambda *_: (_ for _ in ()).throw(OSError("the cable was pulled"))
    ask("job", {"do": "open", "job": "check"}), ask("job", {"do": "go"})
    time.sleep(0.5)
    b.device.rows = rows
    end = time.monotonic() + 10
    while (ask("state")["trouble"] or ask("state")["job"]["running"]) and time.monotonic() < end:
        time.sleep(0.1)
    assert run("check", "dipole", band="40 M")["word"]


def try_table(b):
    """One more known part, extra wire, the converter's ends, a proof that tells how far off a reading is."""
    sweep = lambda plug, **a: (ask("pretend", {"on_the_plug": plug}), ask("sweep", {"from": 2, "to": 40, "points": 41} | a), quiet())[-1]
    s = sweep("100", **{"to": 30, "careful": True, "proof": True})
    assert s["proof_said"] == "2.00" and b.proved
    low = [r for r in s["live"] if not r[7] <= r[3] <= r[8]]
    assert not low and max(r[8] - r[7] for r in s["live"]) < 0.4, s["live"][:3]
    s = sweep("open", **{"to": 30, "proof": True})
    assert s["proof_said"] == "nothing on it" and s["best"]["none"]
    b.device.plug = "220"
    assert "more" in refused("set", {"what": "more", "ohm": 50})                          # the same as the first known one
    ask("set", {"what": "more", "ohm": 220})
    s = quiet()
    assert s["more"] == [220] and "220 ohm" in s["notes"] and not b.proved
    s = sweep("100")
    assert abs(np.median([r[3] for r in s["live"]]) - 2) < 0.02
    again = bench_app.Bench(bench_app.Pretend(), b.home)                                 # kept, also on the Pico
    end = time.monotonic() + 10
    while not again.pico and time.monotonic() < end:
        time.sleep(0.05)
    assert list(again.more) == [220.0], again.more
    assert len(again.table) == len(b.table) and abs(again.table - b.table).max() < 1e-3, abs(again.table - b.table).max()
    assert json.loads(b.device.storage)["more"]
    again.nano.close()
    # 3 inches of wire more than at the setting: seen on a resistor, taken out, and gone from an antenna's reading
    load = b.device.load
    b.device.load = lambda f: (load(f) or 0) + 2j * np.pi * f * 60e-9
    s = sweep("50")
    worst = max(r[3] for r in s["live"])
    ask("wire", {"learn": True})
    s = ask("state")
    assert abs(s["wire"] - 3) < 0.4 and max(r[3] for r in s["live"]) < 1.1 < worst and "extra wire" in s["notes"], (s["wire"], worst)
    s = sweep("50")
    assert max(r[3] for r in s["live"]) < 1.1
    ask("wire", {"inches": 0})
    assert max(r[3] for r in ask("state")["live"]) > 1.1 and "61" not in refused("wire", {"inches": 99})
    b.device.load = load
    sweep("dipole")
    assert "measure a resistor" in refused("wire", {"learn": True})
    # a step done anew: what leaned on the old wires is gone
    ask("pretend", {"on_the_plug": "50"}), ask("set", {"what": "known", "ohm": 50})
    s = quiet()
    assert not s["more"] and not s["wire"]
    # the real Pico reads a tone differently by how it was made: the table and the readings keep the makes apart, so it does not show
    b.device.odd = 0.15
    for plug, step in (("open", "open"), ("short", "short"), ("50", "known")):
        ask("pretend", {"on_the_plug": plug}), ask("set", {"what": step, "ohm": 50}), quiet()
    assert set(b.makes.values()) == {2, 4, 8, 16, 32, 64} and "makes\":\"one" in b._as_text()
    for low, high, points in ((14.0, 26.0, 97), (17.9, 21.9, 80), (1, 40, 118)):
        s = sweep("100", **{"from": low, "to": high, "points": points})
        off = [abs(r[3] - 2) for r in s["live"]]
        assert max(off) < 0.2 and np.median(off) < 0.04 and len(off) > 30, (low, high, max(off), np.median(off))
    # a table from before: its own tones are used where they are near, and between them its own makes
    new = tones.every_tone
    grid = [t for f in np.arange(1e6, 54e6, 0.5e6) if (t := min(((abs(a - f), a, h) for a, h in zip(*(x[max(0, int(np.searchsorted(new()[0], f)) - 60):][:120] for x in new())) if tones.allowed(a) and tones.pace_for(tones.frequency(*h), 1024, 3)), default=None))]
    plan = [(tones.frequency(*h), *h, tones.pace_for(tones.frequency(*h), 1024, 3)) for _, _, h in grid]
    old = {}
    for plug, step in (("open", "open"), ("short", "short"), ("50", "known")):
        b.device.plug = plug
        old[step] = {f: m for f, m, _ in b.device.rows(plan, 1)}
    b.steps, b.set_at, b.more, b.proved = old, dict(b.set_at), {}, []
    b.made = {f: tones.old_make(f) for f in old["open"]}
    assert [b.made[t[0]] for t in plan] == [t[2] for t in plan] and "makes\":\"old" in b._as_text()
    b._work_out()
    s = sweep("100", **{"from": 2, "to": 40, "points": 60})
    assert np.median([abs(r[3] - 2) for r in s["live"]]) < 0.02 and max(abs(r[3] - 2) for r in s["live"]) < 0.25, max(abs(r[3] - 2) for r in s["live"])
    # SHORT done anew on it keeps its tones; OPEN done anew begins a new table, and the other two are asked for again
    ask("pretend", {"on_the_plug": "short"}), ask("set", {"what": "short"})
    s = quiet()
    assert s["ready"] and len(b.grid) == len(plan)
    ask("pretend", {"on_the_plug": "open"}), ask("set", {"what": "open"})
    s = quiet()
    assert not s["ready"] and list(s["set_at"]) == ["open"], s["set_at"]
    for plug, step in (("short", "short"), ("50", "known")):
        ask("pretend", {"on_the_plug": plug}), ask("set", {"what": step, "ohm": 50}), quiet()
    assert ask("state")["ready"] and set(b.makes.values()) == {2, 4, 8, 16, 32, 64}
    b.device.odd = 0.0
    # the converter's ends
    x = np.full((1024, 3), 2000, "<u2")
    assert reader.ends(x.tobytes()) == 0
    x[:200, 0] = 4095
    assert 0.09 < reader.ends(x.tobytes()) < 0.1
    b.device.at_the_end.update({3e6: 0.3, 4e6: 0.0})
    b.touched["open"] = [3e6]
    assert "1 tones" in b.notes()
    b.touched.clear()


def try_new_program(folder):
    """The program onto a Pico over a made-up cable: what was on it is kept first; one that does not work goes off again, and the old one is back."""
    class Files:
        """A Pico as pico_link gives it: its files, and just what is asked of it here."""
        def __init__(self, files, works=True):
            self.files, self.works, self.serial = files, works, type("Line", (), {"write": lambda s, d: None})()

        def run(self, source, seconds=30):
            if "listdir" in source:
                return repr(list(self.files)) + "\n"
            if source.startswith("print(open("):
                return repr(self.files[source.split("'")[1]]) + "\n"
            if "os.remove" in source:
                del self.files[source.split("'")[1]]
                return ""
            if "vitals" in source:
                if not self.works:
                    raise RuntimeError("Traceback\nMemoryError: no room")
                return json.dumps({"program": bench_app.OnTheCable.NEWEST})
            return "a look\nanother\n"

        def put(self, name, data):
            self.files[name] = data
            return len(data)

        def __exit__(self, *_):
            pass
    ours = {n: (bench_app.ROOT / "pico" / n).read_bytes() for n in ("adder.py", "bench.py", "main.py")}
    for before in ({}, {"main.py": b"print('mine')", "other.txt": b"x"}, {"bench.py": b"VERSION = 4", "main.py": b"old"}):
        for works in (True, False):
            c = bench_app.OnTheCable(folder / f"saved-{len(before)}-{works}")
            c.pico = Files(dict(before), works)
            files = c.pico.files
            try:
                c.newest()
                assert works and files == before | ours
            except RuntimeError as e:
                assert not works and "old one is back" in str(e) and "no room" in str(e) and files == before, (e, list(files))
            kept = {p.name: p.read_bytes() for p in (c.saved.rglob("*") if c.saved.exists() else ()) if p.is_file()}
            assert kept == {n: d for n, d in before.items() if n in ours} and c.pico is None


def main():
    began = time.perf_counter()
    for part in (cable, detective, ear, fixit, sums):
        part.try_out()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try_new_program(pathlib.Path(folder))
        b = bench_app.Bench(bench_app.Pretend(), pathlib.Path(folder))
        server = ThreadingHTTPServer(("127.0.0.1", PORT), bench_app.handler(b, PORT))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        quiet()
        try_jobs(b)
        try_table(b)
        b.nano.close()
        server.shutdown()
    print(f"all right: all ten jobs, more known parts, extra wire, a reading's own doubt; {time.perf_counter() - began:.0f} s")


if __name__ == "__main__":
    main()
