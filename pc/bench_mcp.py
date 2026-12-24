"""Claude's tools to the antenna bench: an MCP server for Claude Code (stdio, one JSON request a line). Each tool is one or a few
requests to the running bench on this PC (bench_app.py, http://127.0.0.1:8861); nothing is kept or decided here.

    python pc/bench_mcp.py                                   (Claude Code starts it from .mcp.json as "bench")
    python pc/bench_mcp.py try bench_measure {\\"from\\":7}    one tool by hand, without Claude Code

Every key of the page has its tool. What needs hands (what hangs on the plug or between the wires) is the user's: the tools say so and never guess it.

Code written by Anthropic's Claude Opus.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

APP = f"http://127.0.0.1:{os.environ.get('ANTENNA_BENCH_PORT') or 8861}"
VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]          # the older kind of MCP, newest first
LONGEST = 280                                                                # seconds one tool may take
INSTRUCTIONS = ("The antenna bench on this PC: a Pico W measures SWR and impedance, 1 to 54 MHz, of whatever hangs on its plug or between its two wires. Start with bench_status. "
                "What is connected is changed only by the user's hands: ask the user to connect it, wait for the ok, then measure. Never have the Pico and a radio on one antenna at "
                "once: its tone can hurt the radio. With an antenna on, the tone goes out into the air, weakly: the smallest span that answers, few times, nothing left running.")

SPAN = {"from": {"type": "number", "description": "Lowest MHz (default 2; not under 1)."}, "to": {"type": "number", "description": "Highest MHz (default 30; not over 54)."},
        "points": {"type": "integer", "description": "How many frequencies (default 57, 2 to 401). About 25 a second. Only certain exact frequencies can be made, thinner towards the top and round 27.0 MHz, so a narrow span may give fewer."},
        "careful": {"type": "boolean", "description": "Look at each four times: slower, less wobble."}}
TOOLS = [
    {"name": "bench_status", "description": "Is the bench running, which Pico is on it and how it is, whether it is set (open, short, known resistor), what it is doing, the last reading in "
     "short, and the kept readings.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "bench_measure", "description": "Measure what is connected now, wait for it, and give SWR and impedance over the span, the best spot and the middle value. With `times`, that "
     "often, and how much each frequency wobbled between them. With `name`, the last one is kept.", "inputSchema": {"type": "object", "properties": {
         **SPAN, "times": {"type": "integer", "description": "How often (default 1, at most 20)."}, "name": {"type": "string", "description": "Keep it under this name."},
         "note": {"type": "string", "description": "Goes with the kept one: what was connected, and how."}}}},
    {"name": "bench_proof", "description": "Prove the bench with a resistor of known size, connected by the user: measures 2 to 30 MHz carefully and says how near it came. 100 ohm must read "
     "SWR 2.0.", "inputSchema": {"type": "object", "properties": {"ohm": {"type": "number", "description": "What was connected (default 100)."}}}},
    {"name": "bench_set", "description": "One step of the setting, over the whole 1 to 54 MHz, about a minute: `open` (nothing connected), `short` (the two ends touching) or `known` (a "
     "resistor of `ohm`). All three, in the same place, after every change of wires. `more`: a further known resistor of another size, up to three: the table gets truer. It REPLACES that step: only when the user says it is connected.",
     "inputSchema": {"type": "object", "properties": {"what": {"type": "string", "enum": ["open", "short", "known", "more"]}, "ohm": {"type": "number", "description": "For known and more: its size, 5 to 1000."}},
                     "required": ["what"]}},
    {"name": "bench_known_ohm", "description": "The known resistor of the setting was another size than was said: correct it, without measuring again.",
     "inputSchema": {"type": "object", "properties": {"ohm": {"type": "number"}}, "required": ["ohm"]}},
    {"name": "bench_nonstop", "description": "Measure a small span over and over, to be watched while trimming or moving something, until bench_stop.",
     "inputSchema": {"type": "object", "properties": SPAN}},
    {"name": "bench_target", "description": "The frequency the antenna is for: every reading over it is then judged there, with which way to cut. No `mhz`: none any more.",
     "inputSchema": {"type": "object", "properties": {"mhz": {"type": "number", "description": "1 to 54."}}}},
    {"name": "bench_stop", "description": "Stop measuring.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "bench_keep", "description": "Keep the reading that is on the page now.", "inputSchema": {"type": "object", "properties": {
        "name": {"type": "string"}, "note": {"type": "string", "description": "What was connected, and how."}}, "required": ["name"]}},
    {"name": "bench_kept", "description": "One kept reading, frequency by frequency, by its id from bench_status. With `show`, it is also laid over the live one on the page (false takes it "
     "off).", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "show": {"type": "boolean"}}, "required": ["id"]}},
    {"name": "bench_wire", "description": "Inches of wire more than at the setting between the plug and what is measured, taken out of every reading by a sum. `learn`: found from the reading of a plain resistor that "
     "is on the page now. 0: none.", "inputSchema": {"type": "object", "properties": {"inches": {"type": "number"}, "learn": {"type": "boolean"}}}},
    {"name": "bench_job", "description": "One of the bench's jobs on what is connected now, and its answer in words: `check` (one band: does it fit, what to cut), `bands` (all of them), `what` (tells what hangs on the plug), "
     "`fix` (what to add, out of common parts), `hold` (part free, then held: is the cable part of the antenna), `cable` (length, whole or broken; `type`, `feet` when its real length is known), `ohms` (a cable's; part open, "
     "then shorted, by its far end), `listen` (what comes in with the tone off).", "inputSchema": {"type": "object", "properties": {
         "job": {"type": "string", "enum": ["check", "bands", "what", "fix", "hold", "cable", "ohms", "listen"]}, "band": {"type": "string", "description": "160 M, 80 M, 60 M, 40 M, 30 M, 20 M, 17 M, 15 M, 12 M, CB, 10 M, 6 M."},
         "mhz": {"type": "number", "description": "Or a frequency of one's own."}, "type": {"type": "string", "description": "RG-58, RG-8X, RG-174, RG-213, LMR-100, LMR-195, LMR-240, LMR-400, 'RG-6, TV', not known."}, "feet": {"type": "number"},
         "part": {"type": "string", "enum": ["free", "held", "open", "shorted"]}}, "required": ["job"]}},
    {"name": "bench_face", "description": "Which face the bench shows on its page: `bench` (its own), `nano` (it works like a NanoVNA, taps and menus and all), `jobs` (one job at a time, one big answer).",
     "inputSchema": {"type": "object", "properties": {"face": {"type": "string", "enum": ["bench", "nano", "jobs"]}}, "required": ["face"]}},
    {"name": "bench_nano", "description": "One line to the NanoVNA look-alike, in the real one's own words, and its answer: `sweep 7000000 7300000 101`, `sweep center 14200000`, `trace 0 swr`, `marker 1 50`, `cal open`, `cal done`, `recall 0`, "
     "`transform on`, `bandwidth 100`, `pause`, `resume`, `data 0` (what is on the screen, real and imaginary part), `frequencies`, `help`. Or press its keys: `lever` or `tap`. It sweeps only while its face is up and somebody looks at the page.",
     "inputSchema": {"type": "object", "properties": {"line": {"type": "string"}, "lever": {"type": "string", "enum": ["left", "right", "press"]}, "tap": {"type": "array", "items": {"type": "integer"}, "description": "x, y on its screen: H4 480 x 320, H 320 x 240."},
                                                  "model": {"type": "string", "enum": ["H", "H4"]}, "power": {"type": "boolean", "description": "Pushes its switch."}}}},
]


def ask(path, body=None):
    """One request to the bench; its answer. A fault the bench names comes back as its words."""
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(APP + path, data, {"Content-Type": "application/json"}), timeout=20) as r:
            raw = r.read().decode()
            return json.loads(raw) if "json" in r.headers["Content-Type"] else raw
    except urllib.error.HTTPError as e:
        raise RuntimeError(json.loads(e.read() or b"{}").get("error") or f"the bench said {e.code}") from None
    except OSError as e:
        raise RuntimeError(f"the antenna bench is not running at {APP} ({e}): python pc/bench_app.py, with the Pico on the USB") from None


def wait(before, until):
    """Waits till a job begun after state `before` is done; the state then."""
    while time.monotonic() < until:
        time.sleep(0.25)
        s = ask("/api/state")
        if s["trouble"]:
            raise RuntimeError("the Pico: " + s["trouble"])
        if not s["doing"] and s["jobs_done"] > before:
            return s
    raise RuntimeError("it takes longer than a tool may wait; it goes on, see bench_status")


def idle():
    s = ask("/api/state")
    if not s["pico"]:
        raise RuntimeError("no Pico: " + (s["trouble"] or "the bench is still looking for it"))
    if s["doing"]:
        raise RuntimeError(f"it is busy ({s['doing']}); bench_stop ends that")
    return s


def middle(rows):
    return sorted(r[3] for r in rows)[len(rows) // 2]


def table(rows, wobble=None, most=60):
    """A reading in lines, at most `most` of them, evenly picked."""
    step = max(1, -(-len(rows) // most))
    head = "  MHz      SWR    ohm (R, X)" + ("      wobble" if wobble else "")
    return "\n".join([head] + [f"{r[0]:7.3f}  {r[3]:6.2f}   {r[4]:7.1f} {r[5]:+7.1f}" + (f"   {wobble[r[0]]:6.2f}" if wobble else "") for r in rows[::step]]
                     + ([f"(every {step}th of {len(rows)})"] if step > 1 else []))


def short(s):
    if not s["live"]:
        return "nothing since the last setting" if s["ready"] else "nothing measured yet"
    b = s["best"]
    return (f"{len(s['live'])} frequencies, {s['live'][0][0]:.2f} to {s['live'][-1][0]:.2f} MHz, at {s['live_at']}: lowest SWR {b['swr']:.2f} at {b['mhz']:.3f} MHz, middle value {middle(s['live']):.2f}"
            + (f", under 2 from {b['from']:.3f} to {b['to']:.3f} MHz" if b.get("under2") else ", nowhere under 2"))


def wanted(s):
    """What the last reading says for the wished frequency."""
    if not s["target"]:
        return ""
    j = s["judged"]
    if not j:
        return f"wished {s['target']:g} MHz: not measured there"
    way = f"; {j['hint']['do']} it by about {j['hint']['percent']} %, its best spot is {j['hint']['khz']} kHz {j['hint']['side']}" if j["hint"] else "; no dip in this span, look wider" if j["wider"] else "; it is right there" if j["swr"] < 2 else "; no good spot in this span"
    return f"wished {s['target']:g} MHz: SWR {j['swr']:.2f} ({j['word']}), {j['r']:.0f} {j['x']:+.0f}j ohm, return loss {j['loss_db']:.1f} dB{way}"


def sweep(a, low, high, points, times=1):
    """Measures `times` times; the last state and every run's rows."""
    runs, until = [], time.monotonic() + LONGEST
    for _ in range(times):
        before = idle()["jobs_done"]
        ask("/api/sweep", {"from": float(a.get("from", low)), "to": float(a.get("to", high)), "points": int(a.get("points", points)), "careful": bool(a.get("careful")), "proof": bool(a.get("proof"))})
        s = wait(before, until)
        if not s["live"]:
            raise RuntimeError("it was stopped, or gave nothing")
        runs.append(s["live"])
    return s, runs


def measure(a):
    times = max(1, min(int(a.get("times") or 1), 20))
    s, runs = sweep(a, 2, 30, 57, times)
    wobble = None
    if times > 1:
        wobble = {r[0]: max(x[i][3] for x in runs) - min(x[i][3] for x in runs) for i, r in enumerate(runs[-1]) if all(len(x) == len(runs[-1]) for x in runs)}
    out = [x for x in (short(s), wanted(s), table(s["live"], wobble)) if x]
    if wobble:
        worst = max(wobble, key=wobble.get)
        out.append(f"{times} times: the SWR wobbled {sorted(wobble.values())[len(wobble) // 2]:.3f} in the middle, most {wobble[worst]:.2f} at {worst} MHz")
    if a.get("name"):
        ask("/api/save", {"name": a["name"], "note": a.get("note", "")})
        out.append(f"kept as {a['name']!r}")
    return "\n".join(out)


def status():
    s = ask("/api/state")
    v = s["vitals"]
    out = [f"Pico: {s['pico'] or 'none, ' + (s['trouble'] or 'looking for it')}" + (f" by {v.get('by', 'USB')}, number {v['id']}, {v['c']} C, " + (f"{v['volts']} V," if v.get("volts") else f"Wi-Fi {v.get('wifi')} dBm,") + f" MicroPython {v['python']}, awake {v['up_s'] // 60} min" if s["pico"] and v else ""),
           "MADE-UP Pico, for trying the page" if s["pretend"] else None,
           "Set: " + (", ".join(f"{k} {t}" for k, t in s["set_at"].items()) or "not yet") + (f"; the known resistor {s['ohm']:g} ohm" if "known" in s["set_at"] else "") + ("" if s["ready"] else "; NOT READY to measure") + ("; the table is on the Pico too" if s["table_on_pico"] else ""),
           "Wrong with the setting: " + s["health"] if s["health"] else None,
           f"Doing: {s['doing'] or 'nothing'}" + (f", {100 * s['part']:.0f} %" if s["doing"] else ""),
           "Last reading: " + short(s),
           wanted(s) or None,
           "Kept: " + ("" if s["runs"] else "none")]
    out += [f"  {r['id']} | {r['name']}" + (f" | lowest SWR {r['best']['swr']:.2f} at {r['best']['mhz']:.2f} MHz" if r["best"] else "") + (f" | {r['note']}" if r["note"] else "") + (" | shown" if r["shown"] else "")
            for r in s["runs"]]
    return "\n".join(x for x in out if x)


def job(a):
    """Runs one job to its end; its answer as lines."""
    idle()
    ask("/api/job", {"do": "open", "job": a["job"]})
    for key, name in (("band", "band"), ("mhz", "target"), ("type", "type"), ("feet", "feet")):
        if a.get(key) is not None:
            ask("/api/job", {"do": "fill", "name": name, "value": a[key]})
    before = idle()["jobs_done"]
    ask("/api/job", {"do": "go", "with": a.get("part", "")})
    s = wait(before, time.monotonic() + LONGEST)
    x = s["job"]["answer"] or {}
    out = [" ".join(str(v) for v in (x.get("label"), x.get("headline"), x.get("big"), x.get("unit"), x.get("word")) if v)]
    out += [f"{y['text']}: {y['small']}" for y in x.get("say") or []] + [f"{k}: {v}" for k, v in x.get("facts") or []] + [f"- {y['text']} [{y['sure']}]" for y in x.get("lines") or []]
    out += [f"- {y['title']}, to SWR {y['then']}: {' '.join(y['how'])}" for y in x.get("ways") or []] + [f"  {y['name']}  {y.get('text', '')}  {y.get('small', '')}".rstrip() for y in x.get("list") or []]
    return "\n".join(out)


def call_tool(name, a):
    if name == "bench_status":
        return status()
    if name == "bench_measure":
        return measure(a)
    if name == "bench_proof":
        ohm = float(a.get("ohm") or 100)
        s, _ = sweep({"careful": True, "proof": ohm == 100}, 2, 30, 57)
        want, got = max(ohm / 50, 50 / ohm), middle(s["live"])
        far = [r for r in s["live"] if abs(r[3] / want - 1) > 0.05]
        size = sorted(r[4] for r in s["live"])[len(s["live"]) // 2]
        return (f"{ohm:g} ohm must read SWR {want:.2f}; it reads {got:.2f} in the middle ({size:.0f} ohm): {'RIGHT' if abs(got / want - 1) < 0.05 else 'WRONG'}. More than 5 % off at {len(far)} of {len(s['live'])}: "
                + (", ".join(f"{r[0]:.2f} MHz {r[3]:.2f}" for r in far[:20]) or "none"))
    if name == "bench_set":
        before = idle()["jobs_done"]
        if a["what"] in ("known", "more") and not a.get("ohm"):
            raise ValueError("how many ohm is the known resistor?")
        ask("/api/set", {"what": a["what"], "ohm": a.get("ohm") or 50})
        s = wait(before, time.monotonic() + LONGEST)
        return f"{a['what']} read at {s['set_at'].get(a['what'])}. " + (s["health"] or ("Set: ready to measure" if s["ready"] else "Still to do: " + ", ".join(x for x in ("open", "short", "known") if x not in s["set_at"])))
    if name == "bench_known_ohm":
        before = idle()["jobs_done"]
        ask("/api/ohm", {"ohm": a["ohm"]})
        s = wait(before, time.monotonic() + 60)
        return f"the known resistor is {s['ohm']:g} ohm now. {s['health']}".strip()
    if name == "bench_nonstop":
        idle()
        ask("/api/sweep", {"from": float(a.get("from", 2)), "to": float(a.get("to", 30)), "points": int(a.get("points", 41)), "careful": bool(a.get("careful")), "again": True})
        return "measuring over and over on the page; bench_stop ends it"
    if name == "bench_target":
        ask("/api/target", {"mhz": a.get("mhz")})
        return wanted(ask("/api/state")) or "no wished frequency now"
    if name == "bench_stop":
        ask("/api/stop", {})
        return "stopped"
    if name == "bench_keep":
        ask("/api/save", {"name": a["name"], "note": a.get("note", "")})
        return f"kept as {a['name']!r}"
    if name == "bench_kept":
        if "show" in a:
            ask("/api/show", {"id": a["id"], "on": bool(a["show"])})
        run = ask("/api/run?id=" + urllib.request.quote(a["id"], safe=""))
        return f"{run['name']}, {run['at']}" + (f", {run['note']}" if run["note"] else "") + "\n" + table(run["rows"])
    if name == "bench_wire":
        ask("/api/wire", {"learn": True} if a.get("learn") else {"inches": a["inches"]})
        return f"{ask('/api/state')['wire']:g} inches of extra wire are taken out now"
    if name == "bench_job":
        return job(a)
    if name == "bench_face":
        ask("/api/face", {"face": a["face"]})
        return f"the page shows {a['face']} now"
    if name == "bench_nano":
        said = []
        if a.get("model"):
            ask("/api/nano/model", {"model": a["model"]})
        if a.get("power"):
            ask("/api/nano/power", {})
        if a.get("tap"):
            for how in ("down", "up"):
                ask("/api/nano/touch", {"x": a["tap"][0], "y": a["tap"][1], "how": how})
        if a.get("lever"):
            ask("/api/nano/lever", {"way": a["lever"]})
        if a.get("line"):
            said.append(ask("/api/nano/command", {"line": a["line"]})["said"])
        return "\n".join(x for x in said if x) or "done"
    raise KeyError(f"there is no tool {name!r} (tools/list says which there are)")


def handle(msg):
    """One request; its answer, or None for a notification."""
    mid, method, p = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        v = p.get("protocolVersion")
        result = {"protocolVersion": v if v in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "antenna-bench", "version": "1.0.0"}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = {"content": [{"type": "text", "text": call_tool(p.get("name", ""), p.get("arguments") or {})}]}
        except Exception as e:  # noqa: BLE001 - a tool's fault is its answer, never the end of the MCP
            result = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method!r}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["try"]:
        print(call_tool(sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}))
        return
    for raw in sys.stdin:
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        out = handle(msg) if isinstance(msg, dict) else None
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
