# Sediment Beam Analysis

A desktop app that analyzes video of a light beam passing through a settling fluid and estimates **sediment settling velocity**.

---

## Before You Start — Install Python

You need Python 3.10 or newer installed on your computer. You only do this once.

- **Windows:** Download from [python.org/downloads](https://www.python.org/downloads/) and run the installer.  
  **Important:** During installation, check the box that says **"Add Python to PATH"**.

- **macOS:** Download from [python.org/downloads](https://www.python.org/downloads/), or if you have Homebrew run:
  ```
  brew install python@3.11
  ```

---

## Starting the App

### Windows

**Option 1 — Double-click (easiest)**  
Double-click **`start.bat`** in the project folder.

**Option 2 — Terminal**  
Open Command Prompt in the project folder and run:
```
python start.py
```

---

### macOS

**Option 1 — Double-click (easiest)**  
Double-click **`start.command`** in the project folder.

> **First-time security warning:** macOS blocks files downloaded from the internet by default.  
> If you see *"start.command cannot be opened"*:
> 1. **Right-click** `start.command` → choose **Open**
> 2. Click **Open** again in the dialog that appears
>
> You only need to do this once. After that, double-clicking works normally and the warning won't appear again.

**Option 2 — Terminal**  
Open Terminal, `cd` into the project folder, and run:
```
python3 start.py
```

---

### What happens on first launch

The first time you start the app it will:
1. Set up a virtual environment (a self-contained Python workspace)
2. Download and install the required packages (~1 minute, internet required)
3. Open the app

**Every time after that it opens immediately** — setup only happens once.

---

## Using the App

1. **Load a video** — click **Browse Video...** and select an MP4, MOV, AVI, or MKV file.  
   Or click **Use Demo Video** to try it with a built-in example (no file needed).

2. **Analysis runs automatically** once the video is loaded.

3. **Switch views** using the **Preview Mode** buttons at the top:
   - **Processed** — video with beam overlay
   - **Original** — raw video
   - **Side by Side** — both views at once
   - **Signal Plot** — chart of the disturbance signal over time
   - **BW Log** — black/white composition log

4. **Adjust the ROI** (region of interest) — drag directly on the video preview to change which area is analyzed.

5. **Adjust Analysis Settings** on the left panel — changes automatically re-run the analysis.

6. **Export results** using the buttons in the bottom-right:
   - **Export Signal Image** — saves the signal chart as a PNG (you choose where)
   - **Export Current Frame** — saves the current video frame as a PNG
   - **Export BW Log** — saves the black/white log as a text file

---

## Troubleshooting

**"Python not found" or the app won't start**  
Reinstall Python from [python.org/downloads](https://www.python.org/downloads/).  
On Windows, make sure **"Add Python to PATH"** is checked during installation, then restart your computer.

**"Package install failed" or no internet during first launch**  
Connect to the internet and run the start file again.

**macOS: "start.command can't be opened" security warning**  
Right-click `start.command` → **Open** → click **Open** again in the dialog. You only need to do this once — after that, double-clicking works normally.

**The app opens a blank or broken window**  
Your Python may be too old. Install Python 3.11 from [python.org/downloads](https://www.python.org/downloads/) and run the start file again — it will automatically use the newer version.
