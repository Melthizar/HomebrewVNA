#!/usr/bin/env python3
"""Tries the Pico's own program (pico/bench.py) on the PC, on a made-up chip: that it sets the clock, the tone, the converter and the pins as it should, listens with the tone
off, and leaves everything as it was, also when the converter stands still; and that the sums it makes itself are the ones the PC makes out of the bare looks. No radio, no Pico: what a real one does with it only a real one can tell.

    python tests/test_pico.py

Code written by Anthropic's Claude Opus.
"""
import importlib.util
import io
import pathlib
import sys
import sys
import time
import types

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pc"))
import reader
import tones

HERE = pathlib.Path(__file__).resolve().parents[1]
ADC, PADS = 0x4004C000, 0x4001C000


class Memory(dict):
    """The chip's switches: what was written, in order; the converter's queue is always empty."""
    def __init__(self):
        super().__init__()
        self.log = []

    def __getitem__(self, at):
        return self.get(at, 0x56 if PADS <= at < PADS + 0x100 else 0)

    def __setitem__(self, at, value):
        assert 0 <= value < 2 ** 32, (hex(at), value)
        self.log.append((at, value))
        super().__setitem__(at, value)


def made_up_chip():
    mem, state = Memory(), {"dma": 0, "stuck": False, "sm": [], "pins": {}}

    class Pin:
        IN, OUT = 0, 1

        def __init__(self, n, mode=None, value=None):
            state["pins"][n] = mode

    class StateMachine:
        def __init__(self, n, program, set_base=None):
            self.program = program

        def active(self, on):
            state["sm"].append(on)

    class DMA:
        def pack_ctrl(self, **_):
            return 1

        def config(self, count=0, trigger=False, write=None, **_):
            state["dma"] = 3
            state["count"] = count
            if state.get("fill"):
                state["fill"](write, count)                                          # the converter's looks come in

        def active(self, *off):
            if off:
                state["dma"] = 0
                return None
            if not state["stuck"]:
                state["dma"] -= 1
            return state["dma"] > 0

    class PIO:
        OUT_LOW = 0

        def __init__(self, n):
            pass

        def remove_program(self, program):
            pass
    machine = types.SimpleNamespace(Pin=Pin, mem32=mem, ADC=type("ADC", (), {"__init__": lambda s, p: None, "CORE_TEMP": 4, "read_u16": lambda s: 14000}), freq=lambda *f: state.setdefault("freq", []).append(f) or 125_000_000,
                                    unique_id=lambda: b"\x01\x02")

    def asm_pio(**_):
        def make(f):
            words = []
            names = {"wrap_target": lambda: None, "wrap": lambda: None, "pins": 0, "set": lambda pins, value: words.append(0xE000 | value)}
            exec(f.__code__, f.__globals__ | names)
            return [words]
        return make
    rp2 = types.SimpleNamespace(asm_pio=asm_pio, PIO=PIO, StateMachine=StateMachine, DMA=DMA)
    clock = types.SimpleNamespace(sleep_us=lambda n: None, ticks_us=lambda: int(time.perf_counter() * 1e6), ticks_add=lambda a, b: a + b, ticks_diff=lambda a, b: a - b, ticks_ms=lambda: 5000)
    return mem, state, {"machine": machine, "rp2": rp2, "micropython": types.SimpleNamespace(viper=lambda f: (lambda *a: state.setdefault("clock", []).append(a) or 1) if f.__name__ == "switch" else f), "time": clock}


def try_the_sums(bench, state):
    """The Pico's own sums against the PC's out of the very same looks; then the way the bench chooses between them."""
    rng = np.random.default_rng(4)
    now = {}

    def fill(write, count):
        write[:count] = type(write)("H", now["looks"][:count])
    state["fill"] = fill
    asked = []

    def bare(plan, times):                                                               # one look at each tone, kept, so that both ways see the same
        for f, pll, steps, ticks in plan:
            size = np.array([0.35 + 0.2j, -0.3 - 0.15j, 1.0]) * np.exp(1j * f / 7e6)
            at = (np.arange(1024)[:, None] * 3 + np.arange(3)) * ticks / tones.CONVERTER
            x = 1900 + 800 * np.real(size * np.exp(2j * np.pi * f * at)) + 90 * np.real(size * np.exp(6j * np.pi * f * at)) + 3 * rng.standard_normal((1024, 3))
            now[f] = x.round().clip(0, 4095).astype(int).ravel().tolist()
            yield f, *reader.number(np.array(now[f], dtype="<u2").tobytes(), f, ticks)

    def sums(orders, count, times=1):
        out, was = [], sys.stdout
        for o in orders:
            asked.append(len(o))
            now["looks"] = [v | 0x8000 * (k % 97 == 0) for k, v in enumerate(now[tones.frequency(o[0], o[1])])]          # a look may carry the converter's own mark in its top bit
            sys.stdout = io.StringIO()
            try:
                bench.summed([tuple(o)], count, times)
                out += [[int(n) for n in line.split()] for line in sys.stdout.getvalue().splitlines()]
            finally:
                sys.stdout = was
        assert all(abs(n) < 2 ** 31 for row in out for n in row)
        return out
    plan = tones.table_plan(1e6, 54e6, lambda f: 0.7e6)
    slow = list(bare(plan, 1))
    fast = list(reader.quick(sums, plan, at_the_end=(ends := {})))
    off, dbs = [abs(a[1] - b[1]) for a, b in zip(slow, fast)], [b[2] - a[2] for a, b in zip(slow, fast)]
    assert len(fast) == len(plan) and max(off) < 2e-3, max(off)
    assert abs(np.median(dbs)) < 2 and max(map(abs, dbs)) < 12 and max(np.abs(a[3] / b[3] - 1).max() for a, b in zip(slow, fast)) < 0.02, (np.median(dbs), max(map(abs, dbs)))
    assert set(ends) == {t[0] for t in plan} and max(ends.values()) == 0 and set(asked) == {4, 8}
    # the loudest looks there can be, all in step with the wave: no sum runs over 31 bits
    for count in (1024, 2048):
        for step in (0, 2 ** 29, -(2 ** 30), 123456789):
            wave = np.cos(2 * np.pi * step / 2 ** 32 * np.arange(count))
            bench.looks[:3 * count] = type(bench.looks)("H", np.repeat(np.where(wave >= 0, 4095, 0), 3).tolist())
            got = bench.add_up(count, step, [step])
            assert all(abs(n) < 2 ** 31 for n in got) and got[6] == 2 * count, (count, step, got)

    # which way the bench takes: not before it was seen to be right, never for careful looks, and back to the bare ones when it is not
    class Way(reader.Quick):
        def __init__(self, wrong=None):
            self.at_the_end, self.wrong, self.went = {}, wrong, []

        def bare(self, plan, times):
            self.went.append(("bare", len(plan), times))
            yield from ((f, m, over) for f, m, over, _ in bare(plan, times))

        def sums(self, orders, count, times=1):
            self.went.append(("sums", len(orders), times))
            if self.wrong == "fault":
                raise RuntimeError("Traceback\nAttributeError: no attribute 'summed'")
            return [[-n for n in r[:2]] + r[2:] if self.wrong == "sign" else r[:3] if self.wrong == "short" else r for r in sums(orders, count, times)]
    keep, sys.stdout = sys.stdout, io.StringIO()
    try:
        for wrong, program in ((None, 6), (None, 5), ("sign", 6), ("short", 6), ("fault", 6)):
            w = Way(wrong)
            w.program = program
            got = sorted(w.rows(plan[:30], 1))
            assert [r[0] for r in got] == [t[0] for t in plan[:30]] and all(abs(a[1] - b[1]) < 0.02 for a, b in zip(got, slow)), wrong
            assert w.fast is (None if program == 5 else wrong is None) and w.went[-1][0] == ("sums" if wrong is None and program == 6 else "bare"), (wrong, w.went)
            w.went.clear()
            list(w.rows(plan[:5], 4))
            assert w.went == [("bare", 5, 4)]
            w.fast = None                                                                # a new connection: one that stumbled over it is not asked again
            w.went.clear()
            list(w.rows(plan[:5], 1))
            assert ("sums" in [x[0] for x in w.went]) == (program == 6 and wrong not in ("short", "fault")), (wrong, w.went)
    finally:
        sys.stdout = keep
    state["fill"] = None


def main():
    mem, state, parts = made_up_chip()
    was = {k: sys.modules.get(k) for k in parts}
    machine_was = getattr(sys.implementation, "_machine", None)
    sys.modules.update(parts)
    sys.implementation._machine = "Raspberry Pi Pico W with RP2040"
    try:
        spec = importlib.util.spec_from_loader("pico_bench", loader=None)
        bench = importlib.util.module_from_spec(spec)
        bench.micropython = parts["micropython"]                                         # built in there, not imported
        adder = importlib.util.module_from_spec(importlib.util.spec_from_loader("adder", loader=None))
        adder.micropython, adder.ptr16, adder.ptr32 = parts["micropython"], int, int          # words of its own, for the parameters
        exec(compile((HERE / "pico" / "adder.py").read_text(encoding="utf-8"), "adder.py", "exec"), adder.__dict__)
        sys.modules["adder"] = adder
        exec(compile((HERE / "pico" / "bench.py").read_text(encoding="utf-8"), "bench.py", "exec"), bench.__dict__)
        assert bench.VERSION == 6
        pll = 1 << 16 | 125 << 6 | 6 << 3 | 2
        # a tone: the clock set once, the tone on and off again, its pins let go, the converter off at the end
        got = bench.measure(pll, 16, 101, 1024)
        assert len(got) == 3 * 1024 and state["count"] == 3 * 1024 and state["clock"] == [(1, 125, 6, 2)] and state["sm"] == [1, 0]
        assert all(state["pins"][n] == 0 for n in (13, 14, 15)) and mem[ADC] == 1
        assert (ADC + 0x10, 100 << 8) in mem.log and [v for a, v in mem.log if a == ADC][-2] == 1 | 1 << 3 | 0b111 << 16
        strong = {a: v for a, v in mem.log if PADS + 4 + 4 * 13 <= a <= PADS + 4 + 4 * 15}
        assert set(strong.values()) == {1 << 6 | 3 << 4 | 1} and len(strong) == 3
        bench.measure(pll, 16, 101, 64)
        assert state["clock"] == [(1, 125, 6, 2)]                                         # the same clock is not set twice
        bench.measure(pll, 3, 101, 64)                                                    # an odd wave: one step longer up than down
        assert [(w >> 8 & 31) for w in bench.tone[0]] == [1, 0]
        # listening: no tone at all, the wires at half the supply by weak pulls, and all of it taken back afterwards
        mem.log.clear()
        state["sm"].clear()
        for n in (26, 27, 28):
            dict.__setitem__(mem, PADS + 4 + 4 * n, 0x80)
        assert len(bench.measure(pll, 0, 107, 512)) == 3 * 512 and state["sm"] == []
        first = {}
        for a, v in mem.log:
            first.setdefault(a, []).append(v)
        for n in range(3):
            up, down = first[PADS + 4 + 4 * (26 + n)], first[PADS + 4 + 4 * (13 + n)]
            assert up == [0x88, 0x80] and down[0] & 12 == 4 and down[-1] & 12 == 0, (n, up, down)          # up there, down here; then as before
        assert not any(a == 0x50200000 + 0xC8 for a, _ in mem.log)                        # the maker of tones was not touched
        # what cannot be is refused; a converter that stands still ends in words, with everything off
        for bad in ((pll, 1, 101, 64), (pll, 65, 101, 64), (pll, 16, 90, 64), (pll, 16, 101, 0), (pll, 16, 101, 4000), (0, 16, 101, 64), (1 << 16 | 200 << 6 | 1 << 3 | 1, 16, 101, 64)):
            try:
                bench.measure(*bad)
            except ValueError:
                continue
            raise AssertionError(bad)
        state["stuck"] = True
        for steps in (16, 0):
            try:
                bench.measure(pll, steps, 101, 64)
                raise AssertionError("a dead converter was not noticed")
            except OSError as e:
                assert "stood still" in str(e)
        assert mem[ADC] == 1 and state["sm"][-1] == 0 and mem[PADS + 4 + 4 * 26] == 0x80
        state["stuck"] = False
        # what goes over the cable: a line for each look
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            bench.tell([(pll, 16, 101), (pll, 0, 107)], 64, 2)
            lines = sys.stdout.getvalue().splitlines()
        finally:
            sys.stdout = out
        try_the_sums(bench, state)
        bench.adder = None                                                               # a chip on which they do not run: said so, all else goes on
        try:
            bench.add_up(64, 1, [])
            raise AssertionError("sums out of nothing")
        except ValueError as e:
            assert "no sums" in str(e)
        assert len(bench.measure(pll, 16, 101, 64)) == 3 * 64
        bench.rest()
        assert len(lines) == 4 and lines[-1].startswith(f"{pll} 0 107 ") and bench.now == 0
    finally:
        sys.modules.pop("adder", None)
        for k, v in was.items():
            sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v)
        if machine_was is None:
            del sys.implementation._machine
    print("all right: the Pico's program on a made-up chip: a tone, an odd wave, listening, refusals, a dead converter, its own sums")


if __name__ == "__main__":
    main()
