#!/usr/bin/env python3
"""Retag NegPy TIFF exports so they show the film camera, not the scanning camera.

Removes the digital camera's capture data (aperture, shutter, focal length,
serial numbers, maker notes), sets ISO to the film speed and Make/Model (and
optionally the lens) to the film camera. Cameras and films come from gear.json
next to this script. Run it on NegPy's export folder, never on the ARWs: NegPy
needs their Sony tags to decode them.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

GEAR_FILE = Path(__file__).with_name("gear.json")

CLEAR = [
    "FNumber", "ApertureValue", "MaxApertureValue",
    "ExposureTime", "ShutterSpeedValue",
    "FocalLength", "FocalLengthIn35mmFormat",
    "RecommendedExposureIndex", "StandardOutputSensitivity", "SensitivityType",
    "SerialNumber", "LensSerialNumber", "MakerNotes:all",
]


def load_gear(path):
    if not path.exists():
        return {"cameras": {}, "films": {}}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        sys.exit(f"{path}: {e}")


def list_gear(gear):
    default = gear.get("default_camera")
    lenses = gear.get("lenses", {})
    print("Cameras (lenses that fit; * = default):")
    for key, c in gear.get("cameras", {}).items():
        mark = "  (default camera)" if key == default else ""
        print(f"  {key:<10} {c.get('make', '')} {c.get('model', '')}{mark}")
        for lk, l in lenses.items():
            if l.get("mount") == c.get("mount"):
                star = "*" if lk == c.get("default_lens") else " "
                print(f"           {star} {lk:<10} {l.get('make', '')} {l.get('model', '')}")
    print("Films:")
    for key, iso in gear.get("films", {}).items():
        mark = "  (default film)" if key == gear.get("default_film") else ""
        print(f"  {key:<14} ISO {iso}{mark}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path, nargs="?", help="folder of exported TIFFs")
    ap.add_argument("--camera", help="camera key from gear.json (default: its default_camera)")
    ap.add_argument("--film", help="film key from gear.json, sets ISO (default: its default_film)")
    ap.add_argument("--iso", type=int, help="film speed; overrides --film")
    ap.add_argument("--make", help="override the camera make")
    ap.add_argument("--model", help="override the camera model")
    ap.add_argument("--lens", help="lens key from gear.json (must fit the camera), or a literal lens name")
    ap.add_argument("--lens-make", help="override the lens make")
    ap.add_argument("--no-lens", action="store_true", help="leave the lens tags unchanged")
    ap.add_argument("--recursive", action="store_true", help="include subfolders")
    ap.add_argument("--list", action="store_true", help="list cameras and films in gear.json")
    args = ap.parse_args()

    gear = load_gear(GEAR_FILE)
    if args.list:
        list_gear(gear)
        return

    if args.folder is None:
        ap.error("folder is required")
    if not args.folder.is_dir():
        sys.exit(f"not a folder: {args.folder}")
    if not shutil.which("exiftool"):
        sys.exit("exiftool not found on PATH")

    cameras = gear.get("cameras", {})
    cam_key = args.camera or gear.get("default_camera")
    if cam_key and cam_key not in cameras:
        sys.exit(f"unknown camera '{cam_key}'; known: {', '.join(cameras) or 'none'}")
    cam = cameras.get(cam_key, {})
    lenses = gear.get("lenses", {})
    lens_key = args.lens if args.lens in lenses else (None if args.lens else cam.get("default_lens"))
    lens = {}
    if lens_key:
        if lens_key not in lenses:
            sys.exit(f"camera '{cam_key}' has unknown default_lens '{lens_key}'")
        lens = lenses[lens_key]
        if cam and lens.get("mount") != cam.get("mount"):
            fits = [k for k, l in lenses.items() if l.get("mount") == cam.get("mount")]
            sys.exit(f"lens '{lens_key}' ({lens.get('mount')}) doesn't fit '{cam_key}' "
                     f"({cam.get('mount')}); lenses that fit: {', '.join(fits) or 'none'}")
    elif args.lens:
        lens = {"model": args.lens}  # not a known key: use as a literal lens name

    make = args.make or cam.get("make")
    model = args.model or cam.get("model")
    lens_model = lens.get("model")
    lens_make = args.lens_make if args.lens_make is not None else lens.get("make", "")
    if not make or not model:
        sys.exit("no camera make/model: pass --camera, or --make and --model")

    iso = args.iso
    film_key = args.film or gear.get("default_film")
    if iso is None and film_key:
        films = gear.get("films", {})
        if film_key not in films:
            sys.exit(f"unknown film '{film_key}'; known: {', '.join(films) or 'none'}")
        iso = films[film_key]
    if iso is None:
        sys.exit("no film speed: pass --film or --iso")

    cmd = ["exiftool", "-overwrite_original", "-ext", "tif", "-ext", "tiff"]
    if args.recursive:
        cmd.append("-r")
    cmd += [f"-{tag}=" for tag in CLEAR]
    cmd += [f"-ISO={iso}", f"-Make={make}", f"-Model={model}"]
    use_lens = lens_model and not args.no_lens
    if use_lens:
        cmd += ["-LensInfo=", f"-LensModel={lens_model}", f"-LensMake={lens_make}"]
    cmd.append(str(args.folder))

    shown = f" · {lens_model}" if use_lens else ""
    print(f"Retagging as {make} {model}{shown} · ISO {iso}", flush=True)
    sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
