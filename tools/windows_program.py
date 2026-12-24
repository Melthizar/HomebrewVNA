#!/usr/bin/env python3
"""Makes the Windows program for people who have no Python: a folder with Homebrew VNA.exe in it, and that folder as a zip.

    python -m pip install -r requirements.txt pyinstaller
    python tools/windows_program.py            writes dist/Homebrew VNA/ and dist/homebrew-vna-windows.zip

It has to be made on Windows. Everything in the folder comes from this one and from the Python it is made with; nothing is fetched.

Code written by Anthropic's Claude Opus.
"""
import importlib.metadata
import pathlib
import shutil
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent.parent
DIST, NAME = HERE / "dist", "Homebrew VNA"
WITH_IT = ("numpy", "pyserial", "pyinstaller")                    # whose code ends up in the program

STARTERS = {
    "Try it without a Pico.bat": "--pretend",
    "Put the Pico on Wi-Fi.bat": "wifi",
    "Check the wiring.bat": "joints",
}
READ_ME = """HOMEBREW VNA FOR WINDOWS

1. Put this whole folder somewhere of your own, like Documents. Do not start it from inside the zip.
2. Double-click "Homebrew VNA.exe". A black window opens (that is the program), and its page opens in your browser.
   Windows may say it does not know this program, because it is not signed. Then: More info, Run anyway.
   Or make it yourself from the source code: tools/windows_program.py.
3. Plug the Pico in. No Pico? Double-click "Try it without a Pico.bat".

Close the black window to stop it. Your readings are in the folder "data", next to the program. To move to a newer version, copy "data" over.

A new Pico: hold its BOOTSEL button while you plug it in, and drag the .uf2 file from the folder "firmware" onto the drive that comes up.
That wipes whatever was on that Pico before.

How to build one, how to set it, what it can and can not do: the folder "docs", or the project's page.

Never have this and a radio on one antenna at the same time. With an antenna on it, it sends a weak tone.
"""


def licences():
    """The words of everybody whose work is in the program, as they ask for."""
    out = [f"Homebrew VNA itself:\n\n{(HERE / 'LICENSE').read_text(encoding='utf-8')}"]
    python = pathlib.Path(sys.base_prefix) / "LICENSE.txt"
    out.append(f"Python {sys.version.split()[0]}:\n\n{python.read_text(encoding='utf-8')}")
    for name in WITH_IT:
        d = importlib.metadata.distribution(name)
        texts = [f.locate().read_text(encoding="utf-8", errors="replace") for f in d.files or [] if any(w in f.name.upper() for w in ("LICENSE", "LICENCE", "COPYING")) and f.suffix.lower() in ("", ".txt", ".md", ".rst")]
        said = d.metadata.get("License-Expression") or d.metadata.get("License") or ""
        out.append(f"{name} {d.version} ({said}), {d.metadata.get('Home-page') or 'https://pypi.org/project/' + name}:\n\n" + "\n\n".join(texts))
    return ("\n\n" + "=" * 100 + "\n\n").join(out)


def main():
    work, there = HERE / "build", DIST / NAME
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--name", NAME, "--contents-directory", "pc", "--paths", str(HERE / "pc"),
                    "--add-data", f"{HERE / 'pc/web'};web", "--add-data", f"{HERE / 'pc/ui'};ui", "--exclude-module", "tkinter", "--exclude-module", "PIL",
                    "--hidden-import", "bench_app", "--hidden-import", "wifi_setup", "--hidden-import", "joints",
                    "--distpath", str(DIST), "--workpath", str(work), "--specpath", str(work), str(HERE / "tools" / "windows_start.py")], check=True)
    for folder in ("pico", "docs", "firmware", "examples"):
        shutil.copytree(HERE / folder, there / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for name, how in STARTERS.items():
        (there / name).write_text(f'@"%~dp0{NAME}.exe" {how}\r\n', encoding="ascii", newline="")
    (there / "READ ME FIRST.txt").write_text(READ_ME, encoding="utf-8", newline="\r\n")
    (there / "LICENSES.txt").write_text(licences(), encoding="utf-8", newline="\r\n")
    packed = DIST / "homebrew-vna-windows.zip"
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(there.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(DIST))
    print(f"{packed.name}: {packed.stat().st_size / 1e6:.1f} MB, {sum(p.stat().st_size for p in there.rglob('*') if p.is_file()) / 1e6:.0f} MB unpacked")


if __name__ == "__main__":
    main()
