#!/usr/bin/env python3
"""Makes the file you drag onto a Pico: MicroPython with the measuring program already on its little drive.

    python -m pip install littlefs-python
    python tools/pico_file.py RPI_PICO_W-20260824-v1.29.0.uf2 firmware/homebrew-vna-pico-w.uf2

The first file is MicroPython as it comes from micropython.org/download; not one byte of it is changed. Behind it go the blocks of a drive that holds pico/bench.py, adder.py and main.py. Only the
parts of the drive that hold something go in: the rest of the chip is left as it is. A drive that was on that Pico before is gone afterwards, with everything on it.

Code written by Anthropic's Claude Opus.
"""
import pathlib
import struct
import sys

from littlefs import LittleFS

HERE = pathlib.Path(__file__).resolve().parent.parent
FILES = ("adder.py", "bench.py", "main.py")
SECTOR, PAGE, FLASH, RP2040 = 4096, 256, 0x10000000, 0xE48BFF56
# How much of the 2 MB is the drive: MICROPY_HW_FLASH_STORAGE_BYTES in MicroPython's ports/rp2/boards/<board>/mpconfigboard.cmake. It lies at the very end.
DRIVE = {"RPI_PICO_W": 868352, "RPI_PICO": 1441792}
CHIP = 2 * 1024 * 1024


def blocks(data):
    """A UF2 file taken apart: (address, its 256 bytes)."""
    if not data or len(data) % 512:
        raise SystemExit("that is not a whole UF2 file")
    for at in range(0, len(data), 512):
        one, two, flags, address, size, _, _, family = struct.unpack_from("<8I", data, at)
        if (one, two) != (0x0A324655, 0x9E5D5157) or size != PAGE or family != RP2040 or not flags & 0x2000:
            raise SystemExit("that is not MicroPython for a Pico or a Pico W")
        yield address, data[at + 32:at + 32 + PAGE]


def drive(size):
    """The little drive with the program on it, laid out the way MicroPython makes its own (extmod/vfs_lfsx.c)."""
    fs = LittleFS(block_size=SECTOR, block_count=size // SECTOR, read_size=32, prog_size=PAGE, cache_size=4 * PAGE, lookahead_size=32, block_cycles=100)
    for name in FILES:
        with fs.open(name, "wb") as f:
            f.write((HERE / "pico" / name).read_bytes().replace(b"\r\n", b"\n"))
    return bytes(fs.context.buffer)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    come_from, to = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    board = come_from.name.split("-")[0]
    if board not in DRIVE:
        raise SystemExit(f"{board}: only {' and '.join(DRIVE)} are known here")
    all_of_it = list(blocks(come_from.read_bytes()))
    start = FLASH + CHIP - DRIVE[board]
    if max(address for address, _ in all_of_it) >= start:
        raise SystemExit("MicroPython reaches into the drive: that is not the board it says")
    # The chip wipes 4 KB whenever the count of blocks comes to a new 16, whatever their addresses are (pico-bootrom-rp2040, virtual_disk.c). MicroPython ends in the middle of a 16; without filling
    # that up, the first blocks of the drive would be written over what was there before, and MicroPython would find a broken drive and make an empty one.
    while len(all_of_it) % (SECTOR // PAGE):
        all_of_it.append((all_of_it[-1][0] + PAGE, b"\xff" * PAGE))
    if any(address != FLASH + n * PAGE for n, (address, _) in enumerate(all_of_it)):
        raise SystemExit("MicroPython has gaps in it: that is not taught here yet")
    image = drive(DRIVE[board])
    for at in range(0, len(image), SECTOR):
        if image[at:at + SECTOR].strip(b"\xff"):                                     # whole sectors, so that the chip wipes each one before it writes
            all_of_it += [(start + at + n, image[at + n:at + n + PAGE]) for n in range(0, SECTOR, PAGE)]
    out = bytearray()
    for n, (address, data) in enumerate(all_of_it):
        out += struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, address, PAGE, n, len(all_of_it), RP2040) + data.ljust(476, b"\0") + struct.pack("<I", 0x0AB16F30)
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(out)
    print(f"{to.name}: {len(out) // 1024} KB, for {board}, the drive at {start:#x}")


if __name__ == "__main__":
    main()
