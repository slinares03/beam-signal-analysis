# Sediment Beam Analysis

Sediment Beam Analysis is a Python desktop application and command-line tool for examining video of a light beam passing through a settling sample. It detects when the beam region becomes disturbed, measures the duration of that disturbance, and estimates a settling velocity from a user-supplied beam length.

The program also tracks changes in the black, white, and red composition of the same region of interest (ROI), including how bright the red area is. This provides visual-change alerts that can be reviewed in the application or exported as a text log.

## What the analysis does

For each video:

1. The program reads the video frame by frame and obtains its frame rate and dimensions.
2. It selects an ROI automatically near the center of the frame, or uses coordinates supplied by the user.
3. It converts the ROI to grayscale, applies a Gaussian blur, and compares its mean brightness with a baseline calculated from the first frames.
4. It smooths the resulting disturbance signal and detects an active interval using a relative threshold and hysteresis. The interval’s start and end frames are shown in the results and signal plot.
5. It calculates the disturbance duration from the video FPS and estimates velocity as:

   `beam length (mm) / disturbance duration (s)`

6. Independently of the beam signal, it classifies every ROI pixel as red, black, or white, and tracks the brightness of the red region. Consecutive frames whose composition drifts from the baseline by more than the allowed deviation are reported as visual-change events. This is described in detail under [Visual-change tracking](#visual-change-tracking-black-white-and-red).

The velocity is an estimate, not a calibrated physical measurement. It assumes that the supplied beam length corresponds to the distance represented by the detected disturbance interval. Results depend on video quality, camera position, ROI placement, FPS accuracy, thresholds, and the sample’s optical behavior.

## Visual-change tracking (black, white, and red)

This runs alongside the beam-signal analysis and answers a different question: has the *appearance* of the ROI changed? It is what produces the **Visual Change Alerts** count, the **BW Log** view, and the exported change log.

### The four measures

Every pixel in the ROI is classified into exactly one colour bucket, and each bucket is reported as a percentage of the ROI area:

| Measure | What it means | Controlled by |
| --- | --- | --- |
| `black` | Pixels darker than the black threshold, excluding red ones | **Black Threshold** (default 60) |
| `white` | Pixels brighter than the white threshold, excluding red ones | **White Threshold** (default 200) |
| `red` | Pixels where the red channel exceeds the stronger of blue and green by at least the red threshold | **Red Threshold** (default 40) |
| `red_lum` | Mean brightness of the red pixels, as a percentage of full scale | — |

A frame’s deviation score is the largest absolute change across all four measures relative to the baseline, and an event is reported when that score exceeds **Allowed Deviation (%)** (default 3.0). Because the score is a maximum of absolute changes, the measures can never cancel each other out.

The baseline is the median of the first few frames. Anything already present when the video starts becomes part of the baseline and is not itself flagged — only later departures from it are.

### Why red is measured separately, and why it wins

Red is tested first, and a red pixel is never also counted as black or white. This matters because red is dark in luminance terms: pure red `BGR(0,0,255)` converts to a grey value of only about **76**. A luminance-only black test with a cutoff of 60 would therefore count almost any red darker than about `BGR(0,0,200)` as “black”, inflating `black` on any red footage and reporting a red change as a black deviation.

The **Red Threshold** measures colour *dominance* rather than red intensity — the margin by which red beats the other two channels. That is what keeps greys and whites, where all three channels are high and roughly equal, out of the red count.

`red_lum` exists so that a red region which merely gets darker or brighter without changing size is still caught, and still attributed to red. It is ignored when either the current frame or the baseline contains too little red to compare, so red appearing from nothing does not register as a spurious brightness swing.

### What this does and does not detect

Using the bundled `test_assets/black_red_changes.mp4` with ROI `0,0,640,480`, the three staged events show how the measures divide the work:

| Change in the video | Δ`black` | Δ`red` | Δ`red_lum` | What raises the alert |
| --- | --- | --- | --- | --- |
| Red band grows in area | −30.0 | +30.0 | +0.1 | area, in both buckets at once |
| Red band dims, same area | 0.0 | 0.0 | −10.9 | red brightness alone |
| Dark red band added over black area | −40.0 | +40.0 | −6.1 | area, in both buckets at once |

The middle row is the case that requires `red_lum`: the red neither moved nor changed size, so both area percentages sit exactly on their baseline and only its brightness gives the change away.

Because these are *area* percentages, a region that moves across the ROI without changing size or colour produces no deviation in any measure. Movement of that kind is the beam signal’s job, not this check’s.

### Tuning

- Raise **Red Threshold** to ignore weakly reddish tints; lower it to catch subtle ones. Set above a region’s actual dominance margin, that region stops counting as red and falls back to the black/white luminance buckets — with the bundled test video, raising it from 40 to 151 drops one of the three events, because its dark red is then treated as black.
- **Black Threshold** and **White Threshold** only ever apply to non-red pixels, so a red region cannot inflate `black` no matter how dark it is. They matter for red only when the red is too weak to pass **Red Threshold**.
- Raise **Allowed Deviation (%)** to suppress noise-level flicker; lower it to catch smaller composition shifts.

The colour thresholds are GUI settings. Command-line runs use the defaults listed above.

### Change-log format

The **BW Log** view and **Export BW Log** produce one line per run of frames that share the same rounded values:

```text
Black/white/red ROI change log
Allowed deviation: > 3.00%

frames=0 to 29 time=0.00s to 0.97s black=69.6% white=0.0% red=30.4% red_lum=26.9% bw_dev=0.0% baseline
frames=90 to 119 time=3.00s to 3.97s black=69.6% white=0.0% red=30.4% red_lum=16.0% bw_dev=10.9% DISTURBANCE
```

`bw_dev` is the deviation score for those frames, and the trailing field is `baseline` or `DISTURBANCE` depending on whether it exceeded the allowed deviation. In the second line above, `black` and `red` are both unchanged from the baseline — the alert comes entirely from `red_lum`, the red region having darkened.

## Desktop application

The GUI supports MP4, MOV, AVI, and MKV input when the installed OpenCV/FFmpeg backends can decode them. It provides:

- Video selection and a generated synthetic demo video
- Processed, original, side-by-side, signal-plot, and black/white/red-log views
- ROI editing by dragging on the preview or entering `x1,y1,x2,y2`
- Playback, scrubbing, speed selection, and jumps to the beam signal, key movement, or detected visual change
- Automatic re-analysis after analysis settings change
- Colour-tracking settings: **Black Threshold**, **White Threshold**, **Red Threshold**, and **Allowed Deviation (%)**
- Results including ROI, baseline intensity, threshold, FPS, event frames, duration, estimated velocity, and visual-change alerts with their baseline black/white/red composition
- A per-frame readout of `black`, `white`, `red`, `red_lum`, and the deviation score beneath the preview
- Export of the signal plot as PNG, the current processed frame as PNG/JPEG, and the black/white/red change log as TXT

## Requirements

- Python 3.10 or newer
- Tk 8.6 or newer (required by the GUI)
- Python packages listed in `requirements.txt`: OpenCV, NumPy, Pillow, and Matplotlib
- FFmpeg/ffprobe available on the system if OpenCV cannot decode a video

## Installation and starting

The launcher creates `.venv` and installs the Python dependencies on first run. Internet access is required for that first setup.

### Windows

Double-click `start.bat`, or run:

```text
python start.py
```

Python must be on PATH; select “Add Python to PATH” when installing it.

### macOS

Double-click `start.command`, or run:

```bash
python3 start.py
```

If macOS blocks `start.command`, right-click it, choose **Open**, and confirm once. The launcher prefers a Python installation with Tk 8.6 because some macOS system Python installations provide Tk 8.5, which can render the interface incorrectly.

### Manual setup

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python beam_signal_analysis.py --gui
```

On Windows, the equivalent interpreter is `.venv\\Scripts\\python.exe`. The platform-specific `setup_macos.sh` and `setup_windows.ps1` scripts automate this setup.

## Command-line use

Running `beam_signal_analysis.py` with no arguments opens the GUI. To run the basic signal analysis without the GUI:

```bash
python beam_signal_analysis.py --video path/to/video.mp4
```

The command prints the detected ROI, baseline, threshold, start/end frames, duration, and estimated velocity. It also writes `beam_signal_trace.png` in the current working directory.

Available options:

```text
--video PATH                 Input video (default: test_assets/molecule.mp4)
--demo                       Analyze generated synthetic demo frames
--roi x1,y1,x2,y2            Explicit ROI coordinates
--beam-length-mm VALUE       Beam length used for velocity (default: 10.0)
--blur-kernel INTEGER        Gaussian blur kernel (default: 5)
--threshold-multiplier VALUE Detection threshold multiplier (default: 0.18)
--gui                        Explicitly launch the GUI
```

For example:

```bash
python beam_signal_analysis.py \
  --video test_assets/molecule.mp4 \
  --roi 220,130,420,230 \
  --beam-length-mm 10
```

The `--demo` option generates frames in memory; it does not create a video file. The GUI’s **Use Demo Video** button uses the same synthetic demonstration.

## Project files

- `beam_signal_analysis.py` — analysis engine, GUI, exports, and CLI
- `start.py` — cross-platform first-run setup and launcher
- `start.bat`, `start.command` — double-click launchers
- `setup_macos.sh`, `setup_windows.ps1` — explicit environment setup scripts
- `run_ui.py`, `run_macos.sh`, `run_windows.ps1` — alternate UI launchers
- `app_entry.py`, `BeamSignalAnalysis.spec`, `build_macos_app.sh` — macOS app-bundle build support
- `check_setup.py` — dependency and environment diagnostics
- `test_assets/` — included demo/test video and image assets

## Troubleshooting

- **Python not found:** install Python 3.10+ and ensure it is available on PATH.
- **Blank or broken macOS window:** use Python with Tk 8.6+, such as the python.org or Homebrew installation; rerun `start.py`.
- **Package installation failed:** connect to the internet and run the launcher again, or install with `pip install -r requirements.txt`.
- **Video cannot be opened:** verify the file path and install FFmpeg so `ffmpeg` and `ffprobe` are available; OpenCV is used first and FFmpeg is the fallback decoder.
- **No disturbance found:** check that the ROI covers the beam, the video contains a visible disturbance, and adjust the blur kernel or threshold multiplier.
- **A red change is not being flagged:** confirm the ROI actually covers the region that changes, then lower **Red Threshold** so weaker reds still register, or lower **Allowed Deviation (%)** if the change is smaller than the current gate. Remember that a region moving without changing area or colour produces no composition change.
- **A red change is being reported as a `black` change:** the red is too weak to pass **Red Threshold**, so it is being classified by brightness instead of colour. Lower **Red Threshold** until the region registers under `red`.
- **A change present from the first frame is never flagged:** it has been absorbed into the baseline, which is taken from the opening frames. Trim the video so it starts before the change.
