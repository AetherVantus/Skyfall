"""Build a single-file Skyfall.exe with PyInstaller (run on Windows).

    python scripts/build_exe.py            -> dist/Skyfall.exe          (lite: voice typing / typed requests)
    python scripts/build_exe.py --whisper  -> dist/Skyfall-Whisper.exe  (adds offline Whisper speech-to-text)

The exe gets PyInstaller's default "asInvoker" manifest: it never asks for admin rights.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--whisper", action="store_true")
    a = ap.parse_args()
    name = "Skyfall-Whisper" if a.whisper else "Skyfall"
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", name,
        # MouseInfo (GPL-3.0) is an optional PyAutoGUI extra that Skyfall never uses; keep it out of the exe.
        "--exclude-module=mouseinfo",
        "--collect-submodules=comtypes", "--collect-data=sounddevice", "--collect-binaries=sounddevice",
        "--exclude-module=faster_whisper" if not a.whisper else "--collect-all=faster_whisper",
    ]
    if a.whisper:
        args += ["--collect-all=ctranslate2", "--collect-binaries=onnxruntime", "--collect-all=av",
                 "--collect-data=tokenizers"]
    if sys.platform == "win32":
        # Generate the UI Automation COM wrapper now so it is bundled (the frozen exe can't generate it).
        subprocess.run([sys.executable, "-c", "import comtypes.client as c; c.GetModule('UIAutomationCore.dll')"],
                       check=True)
    # Licenses and notices travel inside the exe (Settings > Licenses shows them).
    subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_licenses.py")] + (["--whisper"] if a.whisper else []),
                   check=True, cwd=ROOT)
    sep = ";" if sys.platform == "win32" else ":"
    for f in ("LICENSE", "NOTICE.md", "THIRD_PARTY_LICENSES.txt"):
        args.append(f"--add-data={ROOT / f}{sep}.")
    args.append(str(ROOT / "run_skyfall.py"))
    subprocess.run(args, check=True, cwd=ROOT)
    print(f"Built {ROOT / 'dist' / (name + '.exe')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
