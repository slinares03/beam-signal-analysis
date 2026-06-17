# Sediment Beam Analysis

A desktop application for estimating **sediment settling velocity** from a video recording of light-beam disturbance. Built with Python, OpenCV, and Tkinter.

---

## What it does

1. Loads a video of a beam passing through a settling fluid (or uses a built-in synthetic demo).
2. Tracks per-frame brightness disturbance in a user-defined region of interest (ROI).
3. Detects the start and end of the disturbance using a smoothed signal and hysteresis thresholding.
4. Computes duration and estimates settling velocity (mm/s) from a known beam length.
5. Displays a live preview with frame scrubbing, playback, ROI editing, and a signal plot view.

Supports standard-rate video (24–60 FPS) and **high-frame-rate recordings (120 FPS, 240 FPS)**. All timing calculations use the actual video FPS, with an optional manual FPS override field for cameras that misreport metadata.

---

## Requirements

| Item | Version |
|---|---|
| Python | **3.10 – 3.12** recommended |
| Operating system | Windows 10/11 or macOS 12+ |
| Editor (optional) | VS Code with Python extension |

> **Python 3.13 note:** `opencv-python` and other packages may lag on Python 3.13. Use 3.10–3.12 for best compatibility.

> **Tkinter note:** Tkinter is included with standard Python installers from [python.org](https://www.python.org/downloads/). If you installed Python through a minimal Linux package manager, you may need to install `python3-tk` separately.

---

## Project structure

```
beam_signal_analysis.py   # Main application (GUI + analysis logic)
run_ui.py                 # Thin launcher (calls beam_signal_analysis.py --gui)
requirements.txt          # Python dependencies
check_setup.py            # Environment checker script
setup_windows.ps1         # Windows setup script (creates .venv)
setup_macos.sh            # macOS/Linux setup script (creates .venv)
run_windows.ps1           # Windows run script
run_macos.sh              # macOS/Linux run script
test_assets/              # Demo video and test images
sample_test.mp4           # Optional sample video (if included)
.vscode/launch.json       # VS Code launch configurations
```

---

## Windows setup

### 1. Install Python

Download from [https://www.python.org/downloads/](https://www.python.org/downloads/).

- Choose Python **3.10, 3.11, or 3.12**.
- During installation, **check "Add Python to PATH"**.

### 2. Open the project in VS Code (or a PowerShell terminal)

```
cd path\to\project
```

### 3. Run the setup script

```powershell
.\setup_windows.ps1
```

> **If scripts are blocked**, run this first in PowerShell:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

This creates `.venv` and installs all dependencies.

### 4. Launch the app

```powershell
.\run_windows.ps1
```

Or use the VS Code Run/Debug button (see [VS Code setup](#vs-code-setup)).

---

## Building a standalone Windows .exe

This produces a self-contained `BeamAnalysis.exe` that runs on any Windows 10/11 machine — no Python or additional installs required by the end user.

> **These commands must be run on Windows** (inside the project folder, with `.venv` already created by `setup_windows.ps1`).

### Step 1 — Install PyInstaller

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
```

### Step 2 — Build the exe

```powershell
.\.venv\Scripts\python.exe -m PyInstaller `
    --name "BeamAnalysis" `
    --windowed `
    --collect-all cv2 `
    --hidden-import=matplotlib.backends.backend_agg `
    --hidden-import=PIL._tkinter_finder `
    --add-data "test_assets;test_assets" `
    beam_signal_analysis.py
```

The build takes 1–3 minutes. When it finishes the output is:

```
dist\
  BeamAnalysis\
    BeamAnalysis.exe      ← launch this
    _internal\            ← bundled libraries (do not delete)
```

### Distributing to another Windows machine

Zip and share the entire `dist\BeamAnalysis\` folder. The `.exe` file alone will not run — the `_internal\` folder must travel with it.

### What each flag does

| Flag | Purpose |
|---|---|
| `--windowed` | Suppresses the black console window behind the GUI |
| `--collect-all cv2` | Bundles all OpenCV DLLs including its internally-bundled ffmpeg |
| `--hidden-import=matplotlib.backends.backend_agg` | Ensures the off-screen chart renderer is included |
| `--hidden-import=PIL._tkinter_finder` | Ensures Pillow's Tkinter integration is included |
| `--add-data "test_assets;test_assets"` | Bundles the demo video inside the exe package |

> **No system ffmpeg needed.** The `--collect-all cv2` flag includes OpenCV's own internal ffmpeg DLLs. End users do not need to install ffmpeg separately.

---

## macOS setup

### 1. Install Python (if not already installed)

```bash
# Check what you have
python3 --version
```

Download Python 3.10–3.12 from [https://www.python.org/downloads/](https://www.python.org/downloads/) if needed.

### 2. Open Terminal in the project folder

```bash
cd /path/to/project
```

### 3. Make the setup script executable and run it

```bash
chmod +x setup_macos.sh
./setup_macos.sh
```

This creates `.venv` and installs all dependencies.

### 4. Launch the app

```bash
./run_macos.sh
```

Or use the VS Code Run/Debug button (see [VS Code setup](#vs-code-setup)).

---

## Manual setup (Windows or macOS)

Use these commands if you prefer not to use the setup scripts.

**Windows (PowerShell):**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
pip install -r requirements.txt
python beam_signal_analysis.py --gui
```

**macOS / Linux (bash):**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python beam_signal_analysis.py --gui
```

---

## VS Code setup

1. Open the project folder in VS Code.
2. Press **Ctrl+Shift+P** (or **Cmd+Shift+P** on macOS) → **Python: Select Interpreter**.
3. Choose the `.venv` interpreter (it will show as `.venv/bin/python` or `.venv\Scripts\python.exe`).
4. Open the **Run and Debug** panel (Ctrl+Shift+D).
5. Select **"Run Beam Analysis GUI"** and press ▶.

> If VS Code does not detect `.venv` automatically, point it manually:
> - Windows: `.venv\Scripts\python.exe`
> - macOS: `.venv/bin/python`

---

## Check your setup

Run this script to verify your environment before launching the app:

```bash
python check_setup.py
```

It will report PASS/FAIL for each dependency and give instructions for fixing any issues.

---

## Workflow

1. Click **Browse Video...** to load a video file (MP4, MOV, AVI, MKV).
2. Or click **Use Demo Video** to run on a built-in synthetic signal.
3. The app runs analysis automatically on load.
4. Use **Preview Mode** to switch between Processed, Original, Side by Side, and Signal Plot views.
5. Drag or draw a new **ROI** (region of interest) directly on the video preview canvas.
6. Adjust **Analysis Settings** (blur kernel, threshold, beam length) and click **Update Analysis**.
7. Use **Export Signal Image** to save the signal trace chart.
8. Use **Export Current Frame** to save the current processed frame.

---

## Troubleshooting

### Python not found (Windows)

- Reinstall from [python.org](https://www.python.org/downloads/) with **"Add Python to PATH"** checked.
- Try `py --version` or `python --version` in PowerShell.

### PowerShell script execution blocked

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### Missing tkinter

- **Windows / macOS:** Reinstall Python from [python.org](https://www.python.org/downloads/). The official installer includes Tkinter.
- **Ubuntu/Debian Linux:**
  ```bash
  sudo apt-get install python3-tk
  ```

### ModuleNotFoundError: No module named 'cv2'

**Cause:** The app is running inside `.venv`, but OpenCV was installed in a different environment (e.g. Conda base or system Python). Packages from other environments are not visible inside `.venv`.

**Fix on macOS / Linux:**

```bash
./.venv/bin/python -m pip install -r requirements.txt
```

Or specifically for OpenCV:

```bash
./.venv/bin/python -m pip install opencv-python
```

**Fix on Windows:**

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Or specifically:

```powershell
.\.venv\Scripts\python.exe -m pip install opencv-python
```

> **Note:** `cv2` is the **import name**. `opencv-python` is the **pip package name**. Never `pip install cv2`.
> The active terminal environment (Conda, system Python, etc.) does not matter as long as the app is launched with `.venv/bin/python`.

Verify the fix:

```bash
./.venv/bin/python -c "import cv2; print(cv2.__version__)"
./.venv/bin/python check_setup.py
```

### Missing package / import error

```bash
./.venv/bin/python -m pip install -r requirements.txt
```

Or run `./.venv/bin/python check_setup.py` for a full diagnostic.

### OpenCV cannot read video

- Make sure the file is a supported format (MP4, MOV, AVI, MKV).
- On macOS, OpenCV may need FFMPEG. The `opencv-python` pip package includes it.
- Check the file path has no unusual characters.

### Demo video / sample_test.mp4 missing

The app includes a built-in **synthetic demo** that does not require any video file. Click **Use Demo Video** in the app. No file needed.

### Export permission error

- Make sure the destination folder exists and you have write access.
- Avoid writing to protected locations like `C:\Windows` or `/usr/bin`.

### High-FPS video performance

- The app **streams video frames one at a time** during analysis — it does not load the entire video into RAM. A 240 FPS, 30-second, 1080p video uses roughly 60–100 MB during analysis regardless of length or resolution.
- During playback, frames are read from disk on demand with a small cache, so scrubbing and playback stay responsive without loading the whole file.
- Playback display is capped at 60 FPS for smooth UI; analysis accuracy always uses the native video FPS.
- No RAM warnings or memory limits apply. Videos up to 30 seconds at 240 FPS and 1920×1080 are fully supported.

### Windows path with spaces

The app uses `pathlib.Path` internally. Long paths with spaces should work in Python 3.10+. If you see errors, try moving the project to a path without spaces.

### Matplotlib display issue

The app forces `matplotlib.use("Agg")` to render charts off-screen without a GUI event loop. If you see matplotlib-related errors, make sure you are running the app entry point (`beam_signal_analysis.py`) rather than importing it directly from a notebook.

---

## Dependencies

| Package | Purpose |
|---|---|
| `opencv-python` | Video decoding, frame processing, image annotation |
| `numpy` | Signal computation and array math |
| `Pillow` | Frame conversion for Tkinter display |
| `matplotlib` | Signal trace chart generation |
| `tkinter` | GUI framework (included with Python) |

Install with:

```bash
pip install -r requirements.txt
```
