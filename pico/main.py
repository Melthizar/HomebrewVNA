# The antenna bench's Pico W by itself, on a battery at the antenna: joins the home Wi-Fi and does what the PC's bench asks (bench_app.py). Starts at power-on.
#
#   wifi.json (put there by wifi_setup.py): the network's name, its password, the country, and a key that only this Pico and the PC know.
#   Without that file it does nothing, and the USB cable works as before. Ctrl-C on the cable ends it.
#   The light: blinking while it looks for the Wi-Fi, on when it has it, off while it measures.
#
#   UDP 8863  "antenna bench?"  ->  {"id": ..., "port": 8863}                  so that the PC finds it whatever its address is
#   TCP 8863  it sends a random word; the PC answers sha256(key + word): only the PC that set it up may make it send tones. Then one request a line, JSON:
#     {"do": "vitals"}                                             -> a line, JSON
#     {"do": "tell", "tones": [[pll, steps, ticks], ...], "count": 1024, "times": 4}
#                                                                  -> for every look "pll steps ticks bytes" and the bare looks; "end"
#     {"do": "sum", "tones": [[pll, steps, ticks, turn, quiet, ...], ...], "count": 1024, "times": 1}
#                                                                  -> for every look a line, JSON: bench.py's add_up(); "end"
#     {"do": "kept"}                                               -> "size" and the table
#     {"do": "keep", "size": n} and n bytes                        -> "ok"
#   What goes wrong comes as a line that begins with "!".
#
#   The chip's watchdog runs while this does: a Pico that hangs starts again by itself after 8 seconds. goodbye() stops it for the USB cable.
#
# Code written by Anthropic's Claude Opus.
import json

PORT = 8863
TABLE = "/setting.json"


def proof(key, word):
    """What only one who has the key can answer to the word."""
    import binascii
    import hashlib
    return binascii.hexlify(hashlib.sha256((key + word).encode()).digest())


def quiet_look(bench, *what, copy=True):
    """One look with the chip deaf to its Wi-Fi: with a slow clock (60 MHz) it reads the Wi-Fi chip wrong and hangs in it, and the PC's answers come in at any
    moment. The chip's own speed is back before it listens again; what came in meanwhile waits in the Wi-Fi chip, some 10 ms."""
    try:
        from machine import disable_irq, enable_irq
    except ImportError:                                         # tried on a PC
        looks = bench.measure(*what)
        return bytes(looks) if copy else None
    was = disable_irq()
    try:
        looks = bench.measure(*what)
        bench.rest()
    finally:
        enable_irq(was)
    return bytes(looks) if copy else None


def send(line, data):
    """All of it, in pieces: one write may take only a part."""
    data = memoryview(data)
    at = 0
    while at < len(data):
        at += line.write(data[at:at + 2048]) or 0


def answer(line, ask, bench, alive):
    """One request from the PC."""
    do = ask.get("do")
    if do == "vitals":
        send(line, (json.dumps(bench.vitals()) + "\n").encode())
    elif do == "tell":
        try:
            for pll, steps, ticks in ask["tones"]:
                for _ in range(ask.get("times", 1)):
                    looks = quiet_look(bench, pll, steps, ticks, ask["count"])
                    alive()
                    send(line, b"%d %d %d %d\n" % (pll, steps, ticks, len(looks)))
                    send(line, looks)
        finally:
            bench.rest()
        send(line, b"end\n")
    elif do == "sum":
        out = []
        try:
            for tone in ask["tones"]:
                for _ in range(ask.get("times", 1)):
                    quiet_look(bench, tone[0], tone[1], tone[2], ask["count"], copy=False)
                    alive()
                    out.append(json.dumps(bench.add_up(ask["count"], tone[3], tone[4:])))
        finally:
            bench.rest()
        send(line, ("\n".join(out) + "\nend\n").encode())
    elif do == "kept":
        try:
            with open(TABLE, "rb") as f:
                text = f.read()
        except OSError:
            text = b""
        send(line, b"%d\n" % len(text))
        send(line, text)
    elif do == "keep":
        import os
        left = int(ask["size"])
        if not 0 < left < 200000:
            raise ValueError("no such size")
        with open(TABLE + ".new", "wb") as f:                   # beside the old one, then in its place: a lost line leaves the old one
            while left:
                part = line.read(min(left, 1024))
                if not part:
                    raise OSError("the line was lost")
                f.write(part)
                left -= len(part)
        os.rename(TABLE + ".new", TABLE)
        send(line, b"ok\n")
    else:
        raise ValueError("no such order")


def talk(line, key, bench, word, alive=lambda: None, wait=lambda: True):
    """With one PC till it goes. `line`: the connection, as a file; alive(): feeds the watchdog; wait(): till something comes in, False when nothing did for long."""
    send(line, (word + "\n").encode())
    if line.readline(100).strip() != proof(key, word):
        send(line, b"! not the right key\n")
        return
    send(line, b"ok\n")
    while wait():
        asked = line.readline(20000)
        if not asked:
            return
        try:
            answer(line, json.loads(asked), bench, alive)
            alive()
        except (ValueError, KeyError, TypeError) as e:          # a request that makes no sense; a lost line (OSError) ends the talk
            send(line, ("! %s: %s\n" % (type(e).__name__, e)).encode())


def join(wifi, light, alive):
    """On the home Wi-Fi, however long it takes. The country says which channels are allowed."""
    import network
    import time
    network.country(wifi.get("country", "US"))
    net = network.WLAN(network.STA_IF)
    net.active(True)
    while not net.isconnected():
        net.connect(wifi["name"], wifi["password"])
        time.sleep(1)                                           # till then status() still tells how the last try ended, and this one would be given up at once
        for _ in range(60):
            if net.isconnected() or net.status() < 0:
                break
            light.toggle()
            alive()
            time.sleep_ms(250)
        if not net.isconnected():
            net.disconnect()                                    # while it still holds the place of a Pico that went without a goodbye(), it says "wrong password"
            alive()
            time.sleep(2)
    net.config(pm=0xA11140)                                     # its power saving off: it answers at once. After the join: set before it, two joins of two failed
    light.on()
    return net


def main():
    try:
        with open("/wifi.json") as f:
            wifi = json.load(f)
    except (OSError, ValueError):
        return
    import binascii
    import os
    import select
    import socket
    import time

    import bench
    from machine import WDT, Pin, unique_id
    alive = WDT(timeout=8300).feed
    light = Pin("LED", Pin.OUT)
    me = (json.dumps({"id": binascii.hexlify(unique_id()).decode(), "port": PORT})).encode()
    while True:
        net = join(wifi, light, alive)
        door, finder = socket.socket(), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            door.bind(("0.0.0.0", PORT))
            door.listen(1)
            finder.bind(("0.0.0.0", PORT))
            both = select.poll()
            both.register(door, select.POLLIN)
            both.register(finder, select.POLLIN)
            while net.isconnected():
                alive()
                for ready, _ in both.poll(2000):
                    if ready is finder:
                        said, who = finder.recvfrom(64)
                        if said == b"antenna bench?":
                            finder.sendto(me, who)
                        continue
                    line, who = door.accept()
                    line.settimeout(6)                          # for a word that has begun; less than the watchdog's patience
                    ears = select.poll()
                    ears.register(line, select.POLLIN)

                    def wait():                                 # the PC asks every few seconds; one that went away does not hold it
                        for _ in range(30):
                            alive()
                            if ears.poll(1000):
                                return True
                        return False
                    light.off()
                    try:
                        talk(line, wifi["key"], bench, binascii.hexlify(os.urandom(16)).decode(), alive, wait)
                    except OSError:
                        pass
                    finally:
                        line.close()
                        light.on()
        except OSError:
            time.sleep(2)
        finally:
            door.close()
            finder.close()


def goodbye():
    """Off the Wi-Fi with a word to the router. Without it the router holds the old place and turns the Pico away for a minute or so after the next start; with it
    the Pico is back in 7 seconds. The watchdog is stopped too, or it would start the Pico again under the cable's hands."""
    from machine import mem32
    mem32[0x40058000 + 0x3000] = 1 << 30                        # WATCHDOG CTRL, ENABLE, by the chip's "clear these bits" address
    try:
        import network
        net = network.WLAN(network.STA_IF)
        if net.active():
            net.disconnect()
            net.active(False)
    except (ImportError, OSError):
        pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:                                   # the USB cable takes over
        goodbye()
        raise
