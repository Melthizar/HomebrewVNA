#!/usr/bin/env python3
"""Gives a Pico W the home Wi-Fi. The password is typed in; it is not shown, not written down on the PC, and goes only onto the Pico over the cable.

    python pc/wifi_setup.py        the Pico on USB, the bench's own program stopped
    python pc/wifi_setup.py forget the Pico forgets it
    python pc/wifi_setup.py DE     in another country than the USA: its two letters, for the channels that are allowed there

Code written by Anthropic's Claude Opus.
"""
import getpass
import json
import pathlib
import secrets
import sys

from pico_link import FILES, Pico, PicoError

HERE = pathlib.Path(__file__).resolve().parent
KEPT = HERE.parent / "data" / "bench" / "wifi"

SCAN = """
import network, json
network.country('COUNTRY')
net = network.WLAN(network.STA_IF)
net.active(True)
best = {}
for s in net.scan():
    name = s[0].decode()
    if name and s[3] > best.get(name, -999): best[name] = s[3]
print(json.dumps(sorted(best.items(), key=lambda x: -x[1])))
"""

JOIN = """
import network, time, json
with open('/wifi.json') as f: wifi = json.load(f)
network.country(wifi['country'])
net = network.WLAN(network.STA_IF)
net.active(True)
net.connect(wifi['name'], wifi['password'])
for _ in range(100):
    if net.isconnected() or net.status() < 0: break
    time.sleep_ms(200)
print(json.dumps([net.isconnected(), net.status(), net.ifconfig()[0]]))
"""


def main():
    country = next((a for a in sys.argv[1:] if len(a) == 2 and a.isascii() and a.isalpha()), "US").upper()
    try:
        with Pico() as pico:
            kind = pico.run("import sys\nprint(sys.implementation._machine)").strip()
            if "Pico W" not in kind and "Pico 2 W" not in kind:
                sys.exit(f"This is a {kind}: it has no Wi-Fi.")
            number = pico.run("import machine\nprint(machine.unique_id().hex())").strip()
            if sys.argv[1:] == ["forget"]:
                pico.run("import os\nif 'wifi.json' in os.listdir('/'): os.remove('/wifi.json')")
                (KEPT / f"{number}.json").unlink(missing_ok=True)
                sys.exit("The Pico has forgotten the Wi-Fi.")
            print("\nLooking for Wi-Fi networks from the Pico...\n")
            nets = json.loads(pico.run(SCAN.replace("COUNTRY", country), 30))
            for i, (name, loud) in enumerate(nets, 1):
                print(f"  {i:>2}  {name}   ({'strong' if loud > -60 else 'good' if loud > -72 else 'weak'})")
            print("\n(The Pico only sees 2.4 GHz networks.)")
            while True:
                said = input("\nType the NUMBER of your network and press Enter: ").strip()
                if said.isdigit() and 1 <= int(said) <= len(nets):
                    break
                print("That is not one of the numbers.")
            name = nets[int(said) - 1][0]
            for _ in range(3):
                password = getpass.getpass(f"Type the password for {name} and press Enter (nothing shows while you type): ")
                key = secrets.token_hex(16)
                pico.put("/wifi.json", json.dumps({"name": name, "password": password, "country": country, "key": key}).encode())
                del password
                print("Trying it...")
                joined, status, address = json.loads(pico.run(JOIN, 40))
                if joined:
                    break
                print("That did not work" + (": the password is not right." if status in (-3, 2) else ". Try again."))
            else:
                pico.run("import os\nos.remove('/wifi.json')")
                sys.exit("Not joined; nothing is kept on the Pico.")
            KEPT.mkdir(parents=True, exist_ok=True)
            (KEPT / f"{number}.json").write_text(json.dumps({"key": key, "address": address}), encoding="utf-8")
            for file in FILES:
                pico.put("/" + file, (HERE.parent / "pico" / file).read_bytes())
            print(f"\nDONE. The Pico is on {name}. From now on it joins by itself.")
            try:
                pico.serial.write(b"import machine\nmachine.reset()\n\x04")
            except OSError:
                pass
    except (PicoError, OSError) as e:
        # never the program that ran, only the last word of it: the password was in it
        sys.exit("The Pico could not be asked: " + (str(e).strip().splitlines() or ["?"])[-1][:120])


if __name__ == "__main__":
    main()
