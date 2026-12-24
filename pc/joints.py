#!/usr/bin/env python3
"""Checks what is soldered or clipped to the bench's Pico, before and after the balun: the two 1K and the wire .

    python pc/joints.py        the Pico on USB, the bench's own program stopped (one program at a time has the cable)

First only the Pico's own weak pulls (some 50 thousand ohm): nothing can be hurt by them, wherever a wire went. A listening pin must follow its own tone pin and
no other, and no pin may stick to ground or to 3.3 volts. Only when that is right does it send 3 thousandths of an ampere through each 1K, to see that it is
about 1K. With the balun on, its coil joins the two screws: then both listening pins follow both tone pins, and that is told as such.

Code written by Anthropic's Claude Opus.
"""
import json
import sys

from pico_link import Pico, PicoError

PAIRS = ((14, 26, "the 1K from GP14 to GP26"), (15, 27, "the 1K from GP15 to GP27"), (13, 28, "the wire from GP13 to GP28"))

ON_THE_PICO = """
from machine import Pin, ADC
import time, json
tones, ears = (14, 15, 13), (26, 27, 28)
hear = {e: ADC(e) for e in ears}
UP, DOWN = Pin.PULL_UP, Pin.PULL_DOWN
def weak(pull, but=None, other=None):
    for p in tones + ears:
        if p in ears: Pin(p, Pin.IN, None)
        else: Pin(p, Pin.IN, other if p == but else pull)
    time.sleep_ms(5)
def volts(e):
    return round(sum(hear[e].read_u16() for _ in range(32)) / 32 * 3.3 / 65535, 3)
def all_ears():
    return [volts(e) for e in ears]
out = {}
# every pin by itself: the weak pull up, then down, on that pin only
alone = {}
for p in tones + ears:
    said = []
    for pull in (UP, DOWN):
        for q in tones + ears: Pin(q, Pin.IN, None)
        pin = Pin(p, Pin.IN, pull)
        time.sleep_ms(5)
        said.append(pin.value() if p in tones else volts(p))
    alone[p] = said
out["alone"] = alone
# one tone pin up, the two others down; and the other way round
out["follow"] = {}
for t in tones:
    weak(DOWN, t, UP); a = all_ears()
    weak(UP, t, DOWN); b = all_ears()
    out["follow"][t] = [a, b]
for p in tones + ears: Pin(p, Pin.IN, None)
print(json.dumps(out))
"""

ONE_K = """
from machine import Pin, ADC
import time
hear = ADC(%d)
Pin(%d, Pin.OUT, value=0)
Pin(%d, Pin.OUT, value=1)
time.sleep_ms(2)
v = sum(hear.read_u16() for _ in range(64)) / 64 * 3.3 / 65535
for p in (%d, %d): Pin(p, Pin.IN, None)
print(v)
"""


def judge(told):
    """What the weak pulls found: words for each pair, and whether all is right."""
    said, right = [], True
    ears = [e for _, e, _ in PAIRS]
    for tone, ear, name in PAIRS:
        up, down = told["follow"][str(tone)]
        follows = {e: up[i] - down[i] > 1.5 for i, e in enumerate(ears)}
        low, high = told["alone"][str(ear)]
        if low < 0.4:
            said.append((False, f"{name}: touches ground"))
        elif high > 2.9:
            said.append((False, f"{name}: touches 3.3 volts"))
        elif not follows[ear]:
            said.append((False, f"{name}: no contact" + "".join(f", but GP{tone} reaches GP{e}" for e in ears if follows[e])))
        elif sum(follows.values()) > 1:
            said.append((False, f"{name}: joined, and also with " + " and ".join(f"GP{e}" for e in ears if follows[e] and e != ear)))
        else:
            said.append((True, f"{name}: joined, and to nothing else"))
        right = right and said[-1][0]
    return said, right


def main():
    try:
        with Pico() as pico:
            told = json.loads(pico.run(ON_THE_PICO, 10))
            said, right = judge(told)
            for ok, words in said:
                print("good " if ok else "WRONG", words)
            if "-v" in sys.argv or not right:
                print("      as measured:", json.dumps(told))
            if right:
                for tone, ear, name in PAIRS[:2]:
                    v = float(pico.run(ONE_K % (ear, ear, tone, tone, ear), 5))
                    # the ear holds itself at 0 through its own 40 ohm or so; what is left there tells the resistor, within a third or so
                    ohm = 3.3 * 40 / max(v, 0.001) - 80
                    size = "about 1K" if 600 < ohm < 1700 else f"NOT 1K, nearer {ohm:.0f} ohm"
                    print(f"      {name}: {size} ({v:.3f} V left, {ohm:.0f} ohm by that)")
    except (PicoError, OSError) as e:
        sys.exit(f"the Pico could not be asked: {e}")


if __name__ == "__main__":
    main()
