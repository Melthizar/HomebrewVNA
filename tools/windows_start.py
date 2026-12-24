"""What the ready-made Windows program (Homebrew VNA.exe) does when it is started. The programs themselves are the ones in pc/, unchanged.

    "Homebrew VNA.exe"              the bench, and its page in the browser
    "Homebrew VNA.exe" --pretend    the same with a made-up Pico
    "Homebrew VNA.exe" wifi         pc/wifi_setup.py; what comes behind it is handed on ("forget", "DE")
    "Homebrew VNA.exe" joints       pc/joints.py

Code written by Anthropic's Claude Opus.
"""
import sys
import traceback
import urllib.request
import webbrowser


def running(address):
    """Is it open already? Two at once would fight over the Pico."""
    try:
        with urllib.request.urlopen(address + "api/state", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def bench():
    pretend = "--pretend" in sys.argv
    port = next((a for a in sys.argv[1:] if a.isdigit()), "8862" if pretend else "8861")
    address = f"http://127.0.0.1:{port}/"
    if running(address):
        print("It is running already; here is its page.")
        webbrowser.open(address)
        return
    print("This window is the program. Its page opens in your browser.\nClose this window to stop it.\n")
    sys.argv += ["--open"]
    import bench_app
    bench_app.main()


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what not in ("wifi", "joints"):
        return bench()
    del sys.argv[1]
    if running("http://127.0.0.1:8861/"):
        print("Homebrew VNA is running and has the Pico. Close its window first, then start this again.")
    elif what == "wifi":
        import wifi_setup
        wifi_setup.main()
    else:
        import joints
        joints.main()


if __name__ == "__main__":
    stay = len(sys.argv) > 1 and sys.argv[1] in ("wifi", "joints")
    try:
        main()
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code)
    except Exception:
        traceback.print_exc()
        stay = True
    if stay:                                                     # else the window is gone before anybody has read it
        try:
            input("\nPress Enter to close this window. ")
        except EOFError:                                         # started by another program: nobody is there to press it
            pass
