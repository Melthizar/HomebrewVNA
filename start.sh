#!/bin/sh
# Starts Homebrew VNA and opens its page. The first time it makes a Python folder of its own (.venv) and gets numpy and pyserial.
#   sh start.sh               with the Pico on the USB cable or the Wi-Fi
#   sh start.sh --pretend     with a made-up Pico, no hardware needed
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || python3 -m venv .venv || exit 1
.venv/bin/python -c "import numpy, serial" 2>/dev/null || .venv/bin/python -m pip install -r requirements.txt || exit 1
exec .venv/bin/python pc/bench_app.py --open "$@"
