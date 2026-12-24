# The file for the Pico

One file with everything in it: MicroPython 1.29.0 and the measuring program. No Python and no typing needed.

| Your board | File |
|---|---|
| Raspberry Pi **Pico W** or WH | [homebrew-vna-pico-w.uf2](homebrew-vna-pico-w.uf2) |
| Raspberry Pi **Pico** or H, without Wi-Fi | [homebrew-vna-pico.uf2](homebrew-vna-pico.uf2) |

**It wipes whatever was on that Pico before**, your own programs too.

1. Hold the BOOTSEL button on the Pico, plug it into the PC, let go. A small drive comes up, called RPI-RP2.
2. Drag the file onto that drive.
3. The drive goes away by itself. After about a quarter of a minute the Pico is ready.

Take care to pick the right one. Both boards make the very same little drive, and the wrong file goes on without a word.

I tried the Pico W one on a real Pico W. The one for the plain Pico I have only tried on a simulated chip: it starts, and the program is on it. If you use it, tell me.

**A Pico 2 or 2 W** has no file here yet. Put MicroPython on it from [micropython.org/download](https://micropython.org/download/), then press NEW PROGRAM on the page.

## Where it comes from

The first part is MicroPython just as micropython.org gives it out, not changed. Behind it comes a small drive with the three files from [pico/](../pico). You can make both files yourself:

```
python -m pip install littlefs-python
python tools/pico_file.py RPI_PICO_W-20260824-v1.29.0.uf2 firmware/homebrew-vna-pico-w.uf2
python tools/pico_file.py RPI_PICO-20260824-v1.29.0.uf2 firmware/homebrew-vna-pico.uf2
```

MicroPython and what is inside it belong to their makers. [LICENSES.txt](LICENSES.txt) has their terms, and MicroPython's source code is at [github.com/micropython/micropython](https://github.com/micropython/micropython/tree/v1.29.0).
