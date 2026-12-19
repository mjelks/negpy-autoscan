#!/usr/bin/env python3
"""Press Scan in NegPy whenever a new frame has been moved into place and is still.

Setup:  pip3 install pillow numpy   (a venv is fine)
        System Settings > Privacy & Security > Accessibility: allow your terminal.
Use:    open NegPy's Live View, position frame 1, then
          python3 negpy_autoscan.py 6x7 ~/path/to/your/scan/output/folder --roll "2026-12 Portra"
        (leave out --roll and it asks you for the name)
        Cut film: add --strips 2,3,3,2 and it pauses while you load each strip.
        and click back onto the Live View window. Ctrl+C in the terminal stops it.
"""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

# Frames per roll. 6x4.5 is 15 or 16 depending on the camera: override with --frames.
FORMATS = {"645": 16, "67": 10, "135": 36}
ALIASES = {"6x4.5": "645", "6x7": "67", "35mm": "135"}

PREVIEW = Path(tempfile.gettempdir()) / "negpy_scanlight_live.jpg"  # written by NegPy's live view

# macOS key codes for the keys the script can send. F13-F19 need no modifier, type no
# character and no app uses them, so they make a unique Scan shortcut in NegPy.
KEY_CODES = {"space": 49, "s": 1, "f13": 105, "f14": 107, "f15": 113, "f16": 106,
             "f17": 64, "f18": 79, "f19": 80}

PRESS_KEY = '''
tell application "System Events"
    set p to first process whose frontmost is true
    if (count of windows of p) is 0 then return "no"
    if name of front window of p does not contain "Live View" then return "no"
    key code {code}
    return "yes"
end tell
'''


def press_scan(key):
    """Send the Scan key, but only if NegPy's Live View is the front window."""
    script = PRESS_KEY.format(code=KEY_CODES[key])
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Could not send the key (check Accessibility permission): {r.stderr.strip()}")
    return r.stdout.strip() == "yes"


SETTINGS_DB = Path(os.environ.get("NEGPY_USER_DIR") or Path.home() / "Documents/NegPy") / "settings.db"


def negpy_roll():
    """The name in NegPy's Roll field, as last saved; None if it cannot be read."""
    try:
        db = sqlite3.connect(f"{SETTINGS_DB.as_uri()}?mode=ro", uri=True)
        try:
            row = db.execute("SELECT value_json FROM global_settings WHERE key = 'scan_output_settings'").fetchone()
        finally:
            db.close()
        return json.loads(row[0])["roll_name"] if row else None
    except (sqlite3.Error, ValueError, KeyError, TypeError):
        return None


def set_roll(wanted):
    """Ask for the roll name, then wait until NegPy's Roll field holds it."""
    current = negpy_roll()
    name = wanted
    if name is None:
        name = input(f"Roll name [{current or 'keep what NegPy shows'}]: ").strip() or current
    if name is None:
        return None
    name = name.strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        sys.exit("A roll name cannot be empty or contain slashes.")
    if current is None:
        input(f"Cannot read NegPy's settings. Type '{name}' in the Roll field, press Return there, then Return here.")
    elif current != name:
        subprocess.run(["pbcopy"], input=name, text=True)
        print(f"Paste '{name}' into NegPy's Roll field (it is on your clipboard) and press Return. Waiting...")
        while negpy_roll() != name:
            time.sleep(0.5)
    print(f"Roll: {name}")
    return name


def raw_files(folder):
    return {p for p in folder.rglob("*") if p.suffix.lower() == ".arw"}


def read_preview():
    """(mtime, small grayscale thumbnail with overall brightness removed), or None."""
    try:
        mtime = PREVIEW.stat().st_mtime_ns
        with Image.open(PREVIEW) as im:
            a = np.asarray(im.convert("L").resize((160, 107)), dtype=np.float32)
    except OSError:
        return None
    return mtime, a - a.mean()


def diff(a, b):
    return float(np.abs(a - b).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("format", help="645 (6x4.5), 67 (6x7) or 135")
    ap.add_argument("folder", type=Path, help="NegPy's scan output folder")
    ap.add_argument("--roll", help="roll name (asked for if left out)")
    ap.add_argument("--frames", type=int, help="override the frame count")
    ap.add_argument("--strips", help="frames in each cut strip, e.g. 2,3,3,2 (leave out for an uncut roll)")
    ap.add_argument("--shots", type=int, default=3, help="RAWs per frame (4 with infrared)")
    ap.add_argument("--hold", type=float, default=2.0, help="seconds the film must be still")
    ap.add_argument("--still", type=float, default=2.0, help="max difference that counts as still")
    ap.add_argument("--changed", type=float, default=8.0, help="min difference that counts as a new frame")
    ap.add_argument("--key", default="f13", choices=KEY_CODES,
                    help="key to send for Scan; bind the same key to Live View Scan in NegPy")
    ap.add_argument("--verbose",action="store_true", help="print difference values for tuning")
    args = ap.parse_args()

    fmt = ALIASES.get(args.format.lower(), args.format.lower())
    if fmt not in FORMATS:
        ap.error("format must be 645, 67 or 135")
    pauses = set()  # frame counts after which a new strip has to be loaded
    if args.strips:
        try:
            strips = [int(n) for n in args.strips.split(",")]
        except ValueError:
            strips = []
        if not strips or min(strips) < 1:
            ap.error("--strips takes frame counts separated by commas, e.g. 2,3,3,2")
        if args.frames:
            ap.error("use --strips or --frames, not both")
        total = sum(strips)
        pauses = {sum(strips[:i]) for i in range(1, len(strips))}
    else:
        total = args.frames or FORMATS[fmt]
    folder = args.folder.expanduser()
    if not folder.is_dir():
        ap.error(f"no such folder: {folder}")

    roll = set_roll(args.roll)

    done = 0
    last_scanned = None
    prev = None
    still_since = None
    print(f"{fmt}: {total} frames.")
    input("In NegPy: pick a capture preset, press Meter (unless the preset is calibrated), open Live View\n"
          "and position frame 1. Then press Return here. ")
    print("Click the Live View window. The script scans only while it is in front.")

    while done < total:
        time.sleep(0.2)
        cur = read_preview()
        if cur is None or (prev is not None and cur[0] == prev[0]):
            if cur is None or time.time() - cur[0] / 1e9 > 2:
                still_since = None  # live view closed or paused: never fire on a stale picture
            continue
        mtime, img = cur
        moved = prev is None or diff(img, prev[1]) > args.still
        prev = cur
        if time.time() - mtime / 1e9 > 2 or moved:
            still_since = None
            continue
        still_since = still_since or time.monotonic()
        if time.monotonic() - still_since < args.hold:
            continue

        change = None if last_scanned is None else diff(img, last_scanned)
        if args.verbose:
            print(f"  still; change since last scan: {change}; detail: {img.std():.1f}")
        if img.std() < 6 or (change is not None and change < args.changed):
            continue  # blank gate, or the same frame still sitting there

        if roll and negpy_roll() not in (roll, None):
            sys.exit("The Roll field in NegPy changed. Restart the script.")
        before = raw_files(folder)
        if not press_scan(args.key):
            still_since = None
            continue
        print(f"Scanning frame {done + 1}/{total}...")
        deadline = time.monotonic() + 90
        while len([p for p in raw_files(folder) - before if not roll or p.name.startswith(f"{roll}_Frame")]) < args.shots:
            if time.monotonic() > deadline:
                # Never press again blindly: the Scan key during a capture means Stop.
                sys.exit("The RAW files did not arrive. Check NegPy and the folder, then restart.")
            time.sleep(0.5)
        done += 1
        last_scanned = img
        prev = still_since = None
        subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"])
        if done in pauses:
            input("  Strip done. Load the next strip, position its first frame, then press Return here. ")
            last_scanned = None
            print("Click the Live View window.")
        elif done < total:
            print("  done. Advance the film.")

    print("Roll finished.")
    subprocess.run(["say", "Roll finished"])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
