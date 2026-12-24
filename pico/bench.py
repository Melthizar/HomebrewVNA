# The antenna bench on a Pico W (or a Pico 2): makes a tone on two pins, one up while the other is down, and looks at three pins while it does.
#
#   GP14 (board pin 19)  tone up    --- 1K --- balun screw 1        GP26 (31)  looks at screw 1
#   GP15 (20)            tone down  --- 1K --- balun screw 2        GP27 (32)  looks at screw 2
#   GP13 (17)            a copy of GP14, with nothing on it but     GP28 (34)  which looks at it: the measure for the other two
#
# The bare looks go to the PC (sums.py); or, much faster, it sums them up itself and only that goes (summed()). Between two measurements the tone pins are let go, so no current stands in the balun.
# Runs on MicroPython 1.29. Used by main.py (Wi-Fi) and by the PC over the USB cable.
#
# Code written by Anthropic's Claude Opus.
import array
import sys
import time

import machine
import rp2
from machine import Pin, mem32

try:
    import adder
except Exception:                                               # it does not run here, or is not on it: then only the bare looks are to be had
    adder = None

VERSION = 6                         # 3: tones by the clock's own settings and by odd steps too; 4: main.py beside it, for the Wi-Fi; 5: listening with the tone off (0 steps); 6: summed()
PICO_2 = "RP2350" in sys.implementation._machine            # the newer chip keeps the same things at other addresses
ADC = 0x400A0000 if PICO_2 else 0x4004C000                 # the converter: its switches, and further on its queue and its pace
PADS = 0x40038000 if PICO_2 else 0x4001C000                # how strong each pin pushes
DREQ_ADC = 48 if PICO_2 else 36                            # "a look is ready", for the DMA
MOST_LOOKS = 2048                   # for each of the three pins


@rp2.asm_pio(set_init=(rp2.PIO.OUT_LOW,) * 3)
def tone():                         # bits: GP13, GP14 up and GP15 down, then the other way round
    wrap_target()
    set(pins, 0b011)
    set(pins, 0b100)
    wrap()


@rp2.asm_pio(set_init=(rp2.PIO.OUT_LOW,) * 3)
def itself():                       # for the try without wires: GP26 and GP28 up, GP27 down
    wrap_target()
    set(pins, 0b101)
    set(pins, 0b010)
    wrap()


looks = array.array("H", bytes(2 * 3 * MOST_LOOKS))
for pin in (26, 27, 28):
    machine.ADC(Pin(pin))
dma = rp2.DMA()
from_adc = dma.pack_ctrl(size=1, inc_read=False, inc_write=True, treq_sel=DREQ_ADC)
home = machine.freq()


now = 0                             # the clock's setting that runs, as given to clock(); 0: the one from the start


@micropython.viper
def switch(ref: int, fb: int, a: int, b: int) -> int:
    """The chip's clock set by hand, in the order its data sheet asks for: over to the USB's steady 48 MHz,
    the clock maker stopped, set, locked, and back to it. MicroPython's own freq() cannot halve the crystal first. Pico and Pico W only."""
    clocks, on, off = ptr32(0x40008000), ptr32(0x4000A000), ptr32(0x4000B000)
    maker, maker_off = ptr32(0x40028000), ptr32(0x4002B000)
    resets, resets_on, resets_off = ptr32(0x4000C000), ptr32(0x4000E000), ptr32(0x4000F000)
    off[15] = 1
    while not (clocks[17] & 1):
        pass
    off[15] = 0xE0
    on[15] = 1 << 5
    on[15] = 1
    while not (clocks[17] & 2):
        pass
    resets_on[0] = 0x1000
    resets_off[0] = 0x1000
    while not (resets[2] & 0x1000):
        pass
    maker[0] = ref
    maker[2] = fb
    maker_off[1] = 0x21
    tries = 0
    while maker[0] >= 0:                                        # the lock shows in the topmost bit
        tries += 1
        if tries > 200000:
            return 0                                            # it stays on the USB's 48 MHz: everything goes on, only the tone is not made
    maker[3] = a << 16 | b << 12
    maker_off[1] = 8
    off[15] = 1
    while not (clocks[17] & 1):
        pass
    off[15] = 0xE0
    on[15] = 1
    while not (clocks[17] & 2):
        pass
    return 1


def clock(pll):
    """The chip's clock: crystal / ref * fb / a / b, the four packed in one number (tones.py). Never over 133 MHz, the maker's top; no voltage is touched."""
    global now
    ref, fb, a, b = pll >> 16, pll >> 6 & 1023, pll >> 3 & 7, pll & 7
    if not (ref in (1, 2) and 1 <= b <= a and 750 <= 12 * fb / ref <= 1600 and 48 <= 12 * fb / ref / a / b <= 133.0001):
        raise ValueError("a clock that is not allowed")
    if pll == now:
        return
    if PICO_2:
        if ref != 1 or 12_000_000 * fb % (a * b):
            raise ValueError("a clock a Pico 2 is not taught yet")
        machine.freq(12_000_000 * fb // (a * b))
    elif not switch(ref, fb, a, b):
        machine.freq(home)
        now = 0
        raise OSError("the clock did not lock")
    now = pll


def shape(program, steps):
    """A wave of `steps` steps of the clock into the program; how many times slower it must run. An odd number is one step longer up than down."""
    if steps % 2 == 0:
        up, down, slower = 1, 1, steps // 2
    else:
        up, down, slower = steps // 2 + 1, steps // 2, 1
    words = program[0]
    first, second = 0xE000 | up - 1 << 8 | words[0] & 31, 0xE000 | down - 1 << 8 | words[1] & 31
    if words[0] != first or words[1] != second:
        try:
            rp2.PIO(0).remove_program(program)
        except ValueError:                                      # it was not in yet
            pass
        words[0], words[1] = first, second
    return slower


def let_go(base):
    for pin in range(base, base + 3):
        Pin(pin, Pin.IN)


def measure(pll, steps, ticks, count, without_wires=False):
    """One tone: `count` looks at each of GP26, GP27, GP28 in turns, into `looks`. The tone is the chip's clock / steps; one look every `ticks` of 48 MHz.
    0 steps: no tone, the pins that make it are let go; what is looked at then comes in from outside."""
    silent = steps == 0
    if not ((silent or 2 <= steps <= 65535 and (steps % 2 == 0 or steps <= 63)) and 96 <= ticks <= 65535 and 1 <= count <= MOST_LOOKS):
        raise ValueError("a tone or a pace that cannot be made")
    clock(pll)
    base = 26 if without_wires else 13
    if silent:
        sm = None
        let_go(13)
        pads = [mem32[PADS + 4 + 4 * pin] for pin in range(26, 29)]
        for n in range(3):                                      # the tone holds the wires at half the supply; without it their own weak pulls do, up here and down there
            mem32[PADS + 4 + 4 * (26 + n)] = pads[n] & ~12 | 8
            mem32[PADS + 4 + 4 * (13 + n)] = mem32[PADS + 4 + 4 * (13 + n)] & ~12 | 4
    else:
        program = itself if without_wires else tone
        slower = shape(program, steps)
        sm = rp2.StateMachine(0, program, set_base=Pin(base))
        mem32[0x50200000 + 0xC8] = slower << 16                 # whole steps only, no wobble
        for pin in range(base, base + 3):
            mem32[PADS + 4 + 4 * pin] = 1 << 6 | 3 << 4 | 1     # 12 mA and fast: the pin's own resistance as small as it goes
    try:
        if sm:
            sm.active(1)
        time.sleep_us(400)                                      # the balun and the antenna settle
        mem32[ADC] = 1                                          # on, beginning with GP26
        mem32[ADC + 0x10] = (ticks - 1) << 8 if ticks > 96 else 0
        mem32[ADC + 0x08] = 1 | 1 << 3 | 3 << 10 | 1 << 24      # the queue on, old faults wiped, each look handed on at once
        while mem32[ADC + 0x08] >> 16 & 15:
            mem32[ADC + 0x0C]
        dma.config(read=ADC + 0x0C, write=looks, count=3 * count, ctrl=from_adc, trigger=True)
        mem32[ADC] = 1 | 1 << 3 | 0b111 << 16                   # go, the three pins in turns
        end = time.ticks_add(time.ticks_us(), 2000 + 3 * count * ticks // 24)
        while dma.active():
            if time.ticks_diff(end, time.ticks_us()) < 0:
                dma.active(0)
                raise OSError("the converter stood still")
    finally:
        mem32[ADC] = 1
        if sm:
            sm.active(0)
            let_go(base)
        else:
            for n in range(3):
                mem32[PADS + 4 + 4 * (26 + n)] = pads[n]
                mem32[PADS + 4 + 4 * (13 + n)] = mem32[PADS + 4 + 4 * (13 + n)] & ~12
    return memoryview(looks)[:3 * count]


def add_up(count, step, quiet):
    """The looks taken last, summed up (adder.py)."""
    if adder is None:
        raise ValueError("no sums on this one")
    return adder.add_up(looks, count, step, quiet)


def summed(tones, count, times=1):
    """For the PC over the USB cable: every tone's sums as a line of numbers. tones: (clock, steps, ticks, turn, quiet places ...)."""
    try:
        for tone in tones:
            for _ in range(times):
                measure(tone[0], tone[1], tone[2], count)
                print(*add_up(count, tone[3], tone[4:]))
    finally:
        rest()


def rest():
    """Back to the clock the Wi-Fi and the USB know."""
    global now
    if now:                                                     # freq() does not know of our clock and would say it is home already
        machine.freq(home)
        now = 0


def station():
    """The Wi-Fi as a guest of a network; nothing on a Pico without one. Asking sys.modules does not tell: network is built in and never listed there."""
    try:
        import network
        return network.WLAN(network.STA_IF)
    except (ImportError, AttributeError):
        return None


def volts():
    """What it is fed with, or nothing when it cannot tell: with the Wi-Fi awake that pin belongs to the Wi-Fi."""
    net = station()
    if net and net.active():                                    # reading it now would pull the pin from under the Wi-Fi and hang it
        return None
    wifi = "Pico W" in sys.implementation._machine or "Pico 2 W" in sys.implementation._machine
    if wifi:
        Pin(25, Pin.OUT, value=1)                               # the Wi-Fi chip lets go of the pin
    pin = machine.ADC(Pin(29))
    time.sleep_us(300)
    seen = sum(pin.read_u16() for _ in range(8)) / 8
    return round(seen / 65535 * 3.3 * 3, 2)                     # a third of it lies on the pin


def wifi():
    """How loud the home Wi-Fi comes in, in dBm; nothing when it is not on it."""
    net = station()
    return net.status("rssi") if net and net.active() and net.isconnected() else None


def vitals():
    """How the Pico is: for the dashboard."""
    import gc
    import os
    rest()
    for _ in range(2):                                          # the first reading after another pin is still the other pin's
        warm = machine.ADC(machine.ADC.CORE_TEMP).read_u16() / 65535 * 3.3
    disk = os.statvfs("/")
    gc.collect()
    return {"kind": sys.implementation._machine, "python": sys.version.split("MicroPython ")[-1].split(" ")[0], "program": VERSION,
            "id": machine.unique_id().hex(), "c": round(27 - (warm - 0.706) / 0.001721, 1), "mhz": machine.freq() // 1_000_000, "volts": volts(), "wifi": wifi(),
            "memory_free": gc.mem_free(), "memory": gc.mem_free() + gc.mem_alloc(), "disk_free": disk[0] * disk[3], "disk": disk[0] * disk[2],
            "up_s": time.ticks_ms() // 1000}


def tell(tones, count, times=1, without_wires=False):
    """For the PC over the USB cable: every tone's looks as text."""
    import binascii
    try:
        for pll, steps, ticks in tones:
            for _ in range(times):
                data = binascii.b2a_base64(measure(pll, steps, ticks, count, without_wires)).decode()
                print(pll, steps, ticks, data, end="")
    finally:
        rest()
