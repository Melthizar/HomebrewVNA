#!/usr/bin/env python3
"""Talks to a Pico with MicroPython over its USB cable: runs a program on it and brings back what it prints, or puts a file on it.

    python pc/pico_link.py run <file.py>        runs it from memory; nothing is stored on the Pico
    python pc/pico_link.py put <file.py> [name] stores it on the Pico (main.py starts by itself at power-on)
    python pc/pico_link.py ls

Used by other programs: `with Pico() as p: text = p.run(source, seconds)`. MicroPython's "raw" mode: the program goes over whole, its prints come back, then
its errors.

Code written by Anthropic's Claude Opus.
"""
import pathlib
import sys
import time

import serial
from serial.tools import list_ports

FILES = ("adder.py", "bench.py", "main.py")          # the measuring program, in the order it goes onto a Pico
PICO = 0x2E8A                       # Raspberry Pi's number on the USB


class PicoError(RuntimeError):
    """What went wrong on the Pico, in its own words."""


class Pico:
    def __init__(self, port=None):
        ports = [p.device for p in list_ports.comports() if p.vid == PICO]
        if not (port or ports):
            raise PicoError("no Pico with MicroPython on the USB")
        self.serial = serial.Serial(port or ports[0], 115200, timeout=0.2, write_timeout=5)

    def __enter__(self):
        self.serial.write(b"\r\x03\x03")             # stop whatever runs
        time.sleep(0.2)
        self.serial.reset_input_buffer()
        self.serial.write(b"\r\x01")                  # raw mode
        self._until(b"raw REPL; CTRL-B to exit\r\n>", 5)
        return self

    def __exit__(self, *_):
        try:
            self.serial.write(b"\r\x02")              # back to the ordinary prompt
        finally:
            self.serial.close()

    def _until(self, mark, seconds):
        got, end = bytearray(), time.monotonic() + seconds
        while not got.endswith(mark):
            if time.monotonic() > end:
                raise PicoError(f"no answer in {seconds} s; so far: {bytes(got[-300:])!r}")
            got += self.serial.read(max(1, self.serial.in_waiting)) if mark == b"\x04" else self.serial.read(1)
            if mark == b"\x04" and b"\x04" in got:
                cut = got.index(b"\x04") + 1
                self._rest = bytes(got[cut:])
                return bytes(got[:cut])
        return bytes(got)

    def run(self, source, seconds=30):
        """Runs a program on the Pico; gives back all it printed."""
        data = source.encode()
        for at in range(0, len(data), 256):
            self.serial.write(data[at:at + 256])
            time.sleep(0.01)
        self.serial.write(b"\x04")
        self._until(b"OK", 5)
        self._rest = b""
        out = self._until(b"\x04", seconds)[:-1]
        err = bytearray(self._rest)
        end = time.monotonic() + 5
        while not err.endswith(b"\x04>") and time.monotonic() < end:
            err += self.serial.read(max(1, self.serial.in_waiting))
        err = bytes(err).removesuffix(b"\x04>")
        if err:
            raise PicoError(err.decode(errors="replace").strip())
        return out.decode(errors="replace")

    def put(self, name, data):
        """Stores a file on the Pico and reads back its length."""
        self.run(f"f=open({name!r},'wb')")
        for at in range(0, len(data), 512):
            self.run(f"f.write({data[at:at + 512]!r})")
        return int(self.run(f"f.close()\nimport os\nprint(os.stat({name!r})[6])"))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with Pico() as pico:
        if sys.argv[1] == "ls":
            print(pico.run("import os,sys\nprint(sys.implementation._machine, sys.version)\nfor n in os.ilistdir(): print(n[0], n[3])"), end="")
            return
        source = pathlib.Path(sys.argv[2])
        if sys.argv[1] == "run":
            print(pico.run(source.read_text(encoding="utf-8"), 120), end="")
        elif sys.argv[1] == "put":
            name = sys.argv[3] if len(sys.argv) > 3 else source.name
            print(name, pico.put(name, source.read_bytes()), "bytes on the Pico of", source.stat().st_size)


if __name__ == "__main__":
    main()
