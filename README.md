# negpy-autoscan

Hands-free frame scanning for [NegPy](https://github.com/marcinz606/NegPy) on macOS.

You advance the film by hand. When the new frame is still, the script presses **Scan** in NegPy, waits for the RAW files, plays a chime and waits for the next frame. It does not modify NegPy.

## How it works

1. Reads the preview image that NegPy's Live View writes to the temp folder.
2. Waits until the picture has been still for 2 seconds, has some detail, and differs from the last frame scanned.
3. Sends the Scan key (F13 unless `--key` says otherwise) to NegPy, only if the Live View window is in front.
4. Waits for the new `.ARW` files (3 per frame for trichrome).

## Requirements

- macOS
- NegPy with camera scanning set up
- A tethered camera that writes `.ARW` files (written for a Sony A7R IV)
- For trichrome: a Scanlight or Lento Dock, connected and shown as ready in NegPy
- Python 3 with Pillow and NumPy

## Setup

```bash
python3 -m venv ~/autoscan
~/autoscan/bin/pip install pillow numpy
```

Allow your terminal under **System Settings → Privacy & Security → Accessibility**.

In NegPy's shortcuts, set Live View **Scan** to **F13**. The script presses F13 because it needs no modifier and no other app uses it. To use NegPy's default Space instead, run the script with `--key space`.

## Before each roll

1. Connect the camera (PC Remote, RAW, mode M, manual focus) and the light.
2. In NegPy, set the output folder and keep **Scan as Roll** selected.
3. Pick a capture preset. With a built-in preset, press **Meter** with clear film base in frame. With a calibrated preset, do not press Meter.
4. Open Live View and position frame 1.

## Usage

```bash
~/autoscan/bin/python negpy_autoscan.py FORMAT OUTPUT_FOLDER [--roll NAME]
```

```bash
~/autoscan/bin/python negpy_autoscan.py 67 ~/Pictures/negpy-scans --roll "Portra400-01"
```

`OUTPUT_FOLDER` is the folder shown in NegPy's **Output** panel.

If the roll name differs from NegPy's **Roll** field, the script copies it to the clipboard. Paste it into the field and press Return. Without `--roll`, the script asks for a name.

The script then waits until you have picked a preset, metered and positioned frame 1 (see **Before each roll**); NegPy will not scan without them. Press Return in the terminal, then click the Live View window. Nothing is scanned until it is in front. Press Ctrl+C in the terminal to stop.

## Cut strips

```bash
~/autoscan/bin/python negpy_autoscan.py 67 ~/Pictures/negpy-scans --roll "Gold-01" --strips 2,3,3,2
```

After the last frame of each strip the script waits. Load the next strip, position its first frame, press Return in the terminal, then click the Live View window. Nothing is scanned until it is in front. Without `--strips` the script treats the film as an uncut roll.

## Options

| Option | Default | Meaning |
|---|---|---|
| `FORMAT` | required | `645` (16 frames), `67` (10) or `135` (36). `6x4.5`, `6x7` and `35mm` also work. |
| `--roll NAME` | asks | Roll name |
| `--frames N` | from format | Frame count, e.g. 15 for some 645 backs or a short 135 roll |
| `--strips A,B,..` | off | Frames in each cut strip, e.g. `2,3,3,2`. Sets the total and pauses between strips. |
| `--shots N` | 3 | RAW files per frame: 4 with infrared, 1 for a single exposure |
| `--hold S` | 2.0 | Seconds the film must be still |
| `--still X` | 2.0 | Largest picture difference that counts as still |
| `--changed X` | 8.0 | Smallest difference that counts as a new frame |
| `--key K` | `f13` | Key sent for Scan: `f13`–`f19`, `space` or `s`. Bind the same key to Live View **Scan** in NegPy's shortcuts (Space and S work there by default). |
| `--verbose` | off | Print difference values for tuning |

`FORMAT` only sets the frame count. Framing, focus, exposure presets and flat field are set in NegPy.

## Retagging exports

NegPy copies the scanning camera's data (aperture, shutter, ISO, focal length) into the exported TIFFs. After exporting, run `negpy_retag.py` on the export folder to show the film camera instead:

```bash
python3 negpy_retag.py ~/path/to/exports --film gold200
python3 negpy_retag.py ~/path/to/exports --camera makina67 --iso 400
python3 negpy_retag.py --list
```

It deletes aperture, shutter, focal length, serial numbers and maker notes, then sets ISO to the film speed and Make, Model and lens to the film camera. Cameras, lenses and films are presets in `gear.json` next to the script. Each camera and lens has a `mount`; a camera names its `default_lens`, and `--lens KEY` picks any lens with the same mount (a lens that doesn't fit is refused). `--lens` with text that isn't a key is used as the lens name as-is. `default_camera` and `default_film` are used when `--camera` or `--film` is left out. `--make`, `--model`, `--lens-make` and `--iso` override a preset for one run, `--no-lens` leaves the lens tags alone, and `--recursive` includes subfolders. It needs [exiftool](https://exiftool.org). Run it on exported TIFFs only, never on the ARWs.

## Limits

- The detection logic has been tested with simulated preview frames only, not on macOS with a real camera. Try a few frames with `--verbose` first.
- It cannot tell a half-advanced frame from an aligned one. If you pause mid-advance, raise `--hold`, or use **R** (Retake) in Live View.
- Two nearly identical consecutive frames may be treated as one.
- Restarting the script starts its frame count at zero. Use `--frames` for the number left.
- It relies on NegPy internals (preview file name, settings database, window title), so a NegPy update can break it.

## License

MIT. See [LICENSE](LICENSE).
