# One tone's looks summed up on the Pico itself: some ten numbers go to the PC in place of 6 KB, which makes a sweep several times as fast. bench.py calls it; the PC (reader.py)
# tries it against the bare looks before it trusts it. A file of its own: on a chip or a MicroPython where it does not run, all the rest still does.
#
# Code written by Anthropic's Claude Opus.
import array
import math

sine = array.array("i", (round(32767 * math.sin(math.pi * k / 2048)) for k in range(4096)))     # one turn of it, fine enough that its own steps lie under the hiss
hann = array.array("i", [0])                                    # the window for so many looks; made when it is first wanted
io = array.array("i", bytes(4 * 16))                            # what goes into the sums and what comes out


@micropython.viper
def dot(look: ptr16, hann: ptr32, sine: ptr32, io: ptr32):
    """The three pins' looks times the slow wave the tone shows up as. io: 0 how many looks a pin, 1 how far that wave turns from one round of looks to the next (a whole turn is
    2 ** 32); back: 2 how many of the two wires' looks lay at the converter's very ends, 4 to 9 each pin's sum with the cosine and with the sine, 10 the copy's middle."""
    n = io[0]
    step = io[1]
    m0 = 0
    m1 = 0
    m2 = 0
    ends = 0
    k = 0
    last = 3 * n
    while k < last:
        x = look[k] & 4095
        y = look[k + 1] & 4095
        z = look[k + 2] & 4095
        m0 += x
        m1 += y
        m2 += z
        if x <= 1:
            ends += 1
        if x >= 4094:
            ends += 1
        if y <= 1:
            ends += 1
        if y >= 4094:
            ends += 1
        k += 3
    m0 = m0 // n
    m1 = m1 // n
    m2 = m2 // n
    a0 = 0
    b0 = 0
    a1 = 0
    b1 = 0
    a2 = 0
    b2 = 0
    turn = 0
    i = 0
    k = 0
    while i < n:                                                # 15 bits of window and wave, 12 of a look; 7 taken off, so that 2048 of them stay under 31
        at = (turn >> 20) & 4095
        w = hann[i]
        s = (w * sine[at]) >> 15
        c = (w * sine[(at + 1024) & 4095]) >> 15
        x = look[k] & 4095
        x -= m0
        a0 += (x * c) >> 7
        b0 += (x * s) >> 7
        x = look[k + 1] & 4095
        x -= m1
        a1 += (x * c) >> 7
        b1 += (x * s) >> 7
        x = look[k + 2] & 4095
        x -= m2
        a2 += (x * c) >> 7
        b2 += (x * s) >> 7
        turn += step
        i += 1
        k += 3
    io[2] = ends
    io[4] = a0
    io[5] = b0
    io[6] = a1
    io[7] = b1
    io[8] = a2
    io[9] = b2
    io[10] = m2


@micropython.viper
def line(look: ptr16, hann: ptr32, sine: ptr32, io: ptr32):
    """The same for the copy alone, at another place where no tone is: the hiss there. io as for dot(); back: 11 and 12."""
    n = io[0]
    step = io[1]
    m = io[10]
    a = 0
    b = 0
    turn = 0
    i = 0
    k = 2
    while i < n:
        at = (turn >> 20) & 4095
        w = hann[i]
        x = look[k] & 4095
        x -= m
        s = (w * sine[at]) >> 15
        c = (w * sine[(at + 1024) & 4095]) >> 15
        a += (x * c) >> 7
        b += (x * s) >> 7
        turn += step
        i += 1
        k += 3
    io[11] = a
    io[12] = b


def add_up(looks, count, step, quiet):
    """The looks summed up: [the six sums, how many at the ends, two numbers for each quiet place]."""
    global hann
    if len(hann) != count:
        hann = array.array("i", (round(16383.5 * (1 - math.cos(2 * math.pi * i / (count - 1)))) for i in range(count)))
    io[0], io[1] = count, step
    dot(looks, hann, sine, io)
    out = [io[k] for k in range(4, 10)] + [io[2]]
    for step in quiet:
        io[1] = step
        line(looks, hann, sine, io)
        out += [io[11], io[12]]
    return out
