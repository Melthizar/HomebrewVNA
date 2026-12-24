# Using it

The three keys on top of the page switch between its three faces. They all use the same Pico and the same table, so you set it once.

## BENCH

![The bench](pictures/bench.png)

- **SET IT**: open, short, resistor, proof. See [Setting it](calibrating.md).
- **MEASURE**: pick a band, or type a span from 1 to 54 MHz, and press START. NONSTOP measures over and over, for three minutes at most. CAREFUL looks at each frequency four times.
- **my frequency**: type where you want your antenna to work and press GO. The big number is then the SWR right there, and next to it which way to cut and by how much.
- **KEPT**: give a reading a name and keep it. SHOW lays it over the live one. The `.s1p` link saves it as a file that other antenna programs read.
- The SWR chart tells you every spot when you point at it. The Smith chart's middle is a perfect 50 ohms.

"May be off by" next to a number is worked out from the last proof and the hiss at that frequency.

## JOBS

![Pick a job](pictures/jobs.png)

One job, one big answer. Works well on a phone.

| Job | What it tells you |
|---|---|
| ANTENNA CHECK | does it fit this band, and what to cut |
| ALL BANDS | which bands it fits |
| TRIM | one frequency, live, while you cut or turn. **TALK** says the number out loud, **TONE** climbs as it gets better, so you do not have to look |
| WHAT IS THIS | what hangs on the plug: a dipole, a loop, a cable, a coil, a resistor, or nothing |
| FIX IT | a coil to wind or a capacitor to add, with the SWR it should give |
| HOLD THE CABLE | is your cable part of the antenna |
| CABLE | how long it is, whether it is whole, and where it is broken |
| CABLE OHMS | its ohms, and how fast it is |
| LISTEN | what comes in with our own tone off |
| SET IT UP | the three steps and the proof, one at a time |

![CABLE with a cut cable on it](pictures/cable.png)

That one is made up. This is a real one, 3 feet 7 inches of TV coax held on with two clip leads:

![CABLE with a real piece of TV coax](pictures/real-coax.png)

If a clip barely touches, the reading gets ragged. The program then looks a second time, and says so if it still is.

FIX IT works with coils you wind yourself, 22 pF capacitors, and a 9:1 balun. It is for listening and for a few watts, small ceramic capacitors do not stand a transmitter.
Other parts in your drawer? The list is on top of `pc/fixit.py`.

## NANOVNA

![The NANOVNA face](pictures/nanovna.png)

This works like a NanoVNA-H (small screen) or H4 (big screen). WHICH ONE switches between them. Tap on the screen, or use the lever keys, the arrow keys and Enter, or the mouse wheel.

What is there: four traces with their formats and scales, eight markers, all the menus, its own calibration and places to save it, the time views, the measuring helpers, and an "SD card" that is a folder on your PC.

What is different from a real one:

- **It is slower**, some 2 to 4 seconds for 101 points on a real Pico by my math.
- **1 to 54 MHz only.** You can type in anything a real one takes, but outside of that it shows what a real one shows with nothing connected.
- **The second plug has nothing on it.**
- Taking a file off the card puts it into a folder called `deleted`. Nothing is really gone.

It is a good way to learn a NanoVNA before you buy one: everything is where it is on the real one.

## On Wi-Fi

With a Pico W you can leave the PC inside and put the Pico out at the antenna.

1. Pico on the USB cable, the bench program stopped.
2. Double-click `Put the Pico on Wi-Fi.bat`, or with the source `python pc/wifi_setup.py`. Pick your network, type the password. It does not show while you type.
   In another country than the USA add its two letters, like `python pc/wifi_setup.py DE`.
3. Plug the Pico into any 5 volt charger. Start the program on the PC. With no Pico on the USB it looks for the one on the Wi-Fi.

The light on the Pico blinks while it looks for the Wi-Fi, stays on when it has it, and is off while a PC talks to it.

**Where your password goes:** onto the Pico, in a file called `wifi.json`, and nowhere else. It is not kept on the PC. Whoever has the Pico in hand can read it. `python pc/wifi_setup.py forget` takes it off again.
Only the PC that set it up can make the Pico send: the two share a key made up for that one Pico.

A power bank may switch itself off after half a minute, because the Pico takes so little. A plain charger does not.

## On your phone

1. On the PC, press **PHONE** on top of the page. It shows an address and a six-figure number.
2. The phone has to be on the same home network. Open the address in its browser and type the number.

The number is good for one phone, for three minutes, and for five tries. After that the phone knows the bench until you press FORGET ALL PHONES. The door is closed until you open it, and closes when the program ends.
Windows may ask once whether Homebrew VNA (or Python) may be reached from your network. It only works when you say yes, for private networks.

Do not do this on a network you share with strangers. The page is not encrypted, and whoever gets in can make the Pico send.

## With Claude

If you use Claude Code, it can run the bench for you: measure, compare, tell you what it sees. Put this into a file called `.mcp.json` in this folder:

```json
{ "mcpServers": { "bench": { "command": "python", "args": ["pc/bench_mcp.py"] } } }
```

What hangs on the plug is still your job. It asks you.

## Trying it without a Pico

`python pc/bench_app.py --pretend` runs everything with a made-up Pico. The strip on top puts things on its plug: nothing, a short, resistors, a dipole, a wire loop, a cable, a cable that is cut.
It keeps its own folder, `data/pretend-8862/`, apart from your real readings.
