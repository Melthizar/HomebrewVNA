@echo off
rem Starts Homebrew VNA and opens its page. The first time it makes a Python folder of its own (.venv) and gets numpy and pyserial.
rem   start.bat               with the Pico on the USB cable or the Wi-Fi
rem   start.bat --pretend     with a made-up Pico, no hardware needed
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Making things ready, this takes a minute the first time...
  py -3 -m venv .venv || python -m venv .venv || goto nopython
)
".venv\Scripts\python.exe" -c "import numpy, serial" 2>nul || ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto nonet
".venv\Scripts\python.exe" pc\bench_app.py --open %*
pause
exit /b

:nopython
echo Python was not found. Get it from python.org, version 3.10 or newer.
pause
exit /b 1

:nonet
echo numpy and pyserial could not be fetched. Is the internet there?
pause
exit /b 1
