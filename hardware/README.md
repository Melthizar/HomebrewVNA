# Hardware

The schematic as a KiCad 10 project. Open `homebrew-vna.kicad_pro`, change what you like, and send it back if you made it better.

No KiCad? The same drawing is in [homebrew-vna-schematic.pdf](homebrew-vna-schematic.pdf) and here:

![The schematic](homebrew-vna-schematic.png)

- **T1 and J2 are crossed out** because they are only needed for antennas: a 9:1 balun with an SMA socket goes on A and B. For parts and short cables it works without them.
- **Neither A nor B is ground.** Both carry the tone. If you put an SMA socket there, its outside must not touch the Pico's ground.
- `parts.csv` is the list of parts.
- There is no circuit board yet. It is all wired by hand so far.
