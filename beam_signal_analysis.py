from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image, ImageTk
else:
    np = None
    Image = None
    ImageTk = None

# Runtime dependencies are loaded lazily so the CLI and initial GUI bootstrap
# stay responsive before analysis work begins.
cv2 = None
tk = None
filedialog = None
messagebox = None
ttk = None
_RUNTIME_IMPORT_ERROR = None


def _ensure_runtime_dependencies() -> None:
    """Import OpenCV, NumPy, Tkinter, and Pillow — auto-installs packages if missing."""
    global cv2, np, Image, ImageTk, tk, filedialog, messagebox, ttk, _RUNTIME_IMPORT_ERROR
    if cv2 is not None and np is not None and tk is not None:
        return

    if _RUNTIME_IMPORT_ERROR is not None:
        raise RuntimeError(
            "Required packages could not be imported.\n"
            "Run start.bat (Windows) or start.command (macOS) to set up automatically,\n"
            "or run:  pip install -r requirements.txt"
        ) from _RUNTIME_IMPORT_ERROR

    def _do_import():
        import cv2 as _cv2
        import numpy as _np
        import tkinter as _tk
        from tkinter import filedialog as _fd, messagebox as _mb, ttk as _ttk
        from PIL import Image as _Im, ImageTk as _ITk
        return _cv2, _np, _tk, _fd, _mb, _ttk, _Im, _ITk

    try:
        _cv2, _np, _tk, _fd, _mb, _ttk, _Im, _ITk = _do_import()
    except Exception as exc:
        # Packages missing — try to auto-install from requirements.txt then retry.
        _req = Path(__file__).with_name("requirements.txt")
        try:
            print("Required packages not found — installing automatically...")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", "-r", str(_req)],
                timeout=300,
            )
            print("Packages installed — continuing.")
            _cv2, _np, _tk, _fd, _mb, _ttk, _Im, _ITk = _do_import()
        except Exception:
            _RUNTIME_IMPORT_ERROR = exc
            raise RuntimeError(
                "Required packages could not be imported or installed.\n"
                "Run start.bat (Windows) or start.command (macOS) to set up automatically,\n"
                "or run:  pip install -r requirements.txt"
            ) from exc

    cv2 = _cv2
    np = _np
    tk = _tk
    filedialog = _fd
    messagebox = _mb
    ttk = _ttk
    Image = _Im
    ImageTk = _ITk


# Re-exec with a Tk 8.6+ interpreter before loading any heavy dependencies.
# Runs only when launched as __main__ with system Tk 8.5 (macOS), which renders
# blank windows on dark mode.  The env-var guard prevents infinite re-exec loops.
if __name__ == "__main__" and not os.environ.get("_BEAM_TK_OK"):
    import tkinter as _tk_pre
    if float(_tk_pre.TkVersion) < 8.6:
        _candidates = [
            "/opt/anaconda3/bin/python3.11",
            "/opt/anaconda3/bin/python3.10",
            "/opt/anaconda3/bin/python3.9",
            "/opt/anaconda3/bin/python3",
            os.path.expanduser("~/anaconda3/bin/python3.11"),
            os.path.expanduser("~/anaconda3/bin/python3.10"),
            os.path.expanduser("~/anaconda3/bin/python3"),
            os.path.expanduser("~/opt/anaconda3/bin/python3.11"),
            os.path.expanduser("~/opt/anaconda3/bin/python3"),
            "/opt/homebrew/bin/python3.11",
            "/opt/homebrew/bin/python3.10",
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3.11",
            "/usr/local/bin/python3.10",
            "/usr/local/bin/python3",
        ]
        for _py in _candidates:
            if not os.path.isfile(_py):
                continue
            try:
                _r = subprocess.run(
                    [_py, "-c", "import tkinter; print(tkinter.TkVersion)"],
                    capture_output=True, text=True, timeout=5,
                )
                if _r.returncode == 0 and float(_r.stdout.strip()) >= 8.6:
                    raise SystemExit(subprocess.call(
                        [_py] + sys.argv,
                        env={**os.environ, "_BEAM_TK_OK": "1"},
                    ))
            except SystemExit:
                raise
            except Exception:
                continue
    del _tk_pre

DEFAULT_VIDEO = Path("test_assets") / "molecule.mp4"
SYNTHETIC_DEMO_VIDEO = Path("demo_beam_video.mp4")


def _preview_render_target(mode: str) -> str:
    if mode == "Signal Plot":
        return "signal"
    if mode == "BW Log":
        return "bw"
    return "video"


def generate_demo_frames(fps: int = 30, total_frames: int = 120,
                        width: int = 640, height: int = 360) -> list:
    """Create in-memory synthetic frames that mimic a beam disturbance."""
    _ensure_runtime_dependencies()
    beam_x1, beam_x2 = 220, 420
    beam_y1, beam_y2 = 130, 230
    frames = []

    for frame_idx in range(total_frames):
        frame = np.full((height, width, 3), 220, dtype=np.uint8)

        cv2.rectangle(frame, (beam_x1, beam_y1), (beam_x2, beam_y2), (255, 255, 255), thickness=-1)

        if 20 <= frame_idx <= 70:
            block_x = 240 + int((frame_idx - 20) * 4)
            block_y = 110
            block_w = 80
            block_h = 90
            cv2.rectangle(frame, (block_x, block_y), (block_x + block_w, block_y + block_h), (20, 20, 20), thickness=-1)

        noise = np.random.randint(0, 12, size=(height, width, 3), dtype=np.uint8)
        frame = cv2.add(frame, noise)
        cv2.putText(frame, "Synthetic beam disturbance", (18, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        frames.append(frame)

    return frames


def estimate_roi(frame: Any, roi: tuple = None) -> tuple:
    """Return the default ROI around the beam when none is supplied."""
    if roi is not None:
        return roi
    h, w = frame.shape[:2]
    return (int(w * 0.30), int(h * 0.30), int(w * 0.45), int(h * 0.45))


def extract_signal_from_frames(frames: list, roi: tuple = None, blur_kernel: int = 5,
                               threshold_multiplier: float = 0.18) -> tuple:
    """Compute a frame-by-frame disturbance metric from an in-memory frame list."""
    _ensure_runtime_dependencies()
    if not frames:
        raise ValueError("No frames were provided for analysis.")

    gray_frames = [cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) for frame in frames]
    x1, y1, x2, y2 = estimate_roi(gray_frames[0], roi)
    x2 = min(x2, gray_frames[0].shape[1])
    y2 = min(y2, gray_frames[0].shape[0])

    # Baseline from early frames and smoothing to reduce noise.
    baseline = np.median([np.mean(f[y1:y2, x1:x2]) for f in gray_frames[:10]])
    metrics = []
    for frame_gray in gray_frames:
        roi_gray = frame_gray[y1:y2, x1:x2]
        roi_blur = cv2.GaussianBlur(roi_gray, (blur_kernel, blur_kernel), 0)
        # Stronger disruption => larger brightness drop relative to baseline.
        metric = (baseline - np.mean(roi_blur)) / max(baseline, 1.0)
        metrics.append(metric)

    metrics = np.asarray(metrics, dtype=np.float32)
    smooth = np.convolve(metrics, np.ones(5) / 5.0, mode="same")

    # Threshold relative to the signal peak for start/end detection.
    threshold = threshold_multiplier * np.max(smooth)

    # Hysteresis: turn ON at threshold, turn OFF only below 70 % of threshold.
    # This prevents flickering when the signal briefly dips near the boundary.
    lower = threshold * 0.70
    active = np.zeros(len(smooth), dtype=bool)
    in_dist = False
    for i, val in enumerate(smooth):
        if not in_dist and val >= threshold:
            in_dist = True
        elif in_dist and val < lower:
            in_dist = False
        active[i] = in_dist

    if not np.any(active):
        raise RuntimeError("No active beam disturbance found in the signal.")

    start_idx = int(np.argmax(active))
    end_idx = int(len(active) - 1 - np.argmax(active[::-1]))

    return smooth, start_idx, end_idx, baseline, threshold, (x1, y1, x2, y2)


# Column layout of the bw_metrics array.  Named because the deviation score is
# NOT the last-but-one column any more; indexing it by hand invites mistakes.
BW_BLACK, BW_WHITE, BW_RED, BW_RED_LUM, BW_DEV = 0, 1, 2, 3, 4
BW_COLUMNS = 5

# A red region must cover at least this share of the ROI before its brightness
# is considered meaningful.  Below it there is no red to compare, so brightness
# deviation is suppressed (coverage changes are caught by BW_RED instead).
RED_LUM_MIN_COVERAGE_PCT = 0.5


def red_mask(bgr_crop: Any, red_threshold: int = 40) -> Any:
    """Boolean mask of pixels in a BGR crop where red visibly dominates.

    A pixel counts as red when its red channel exceeds the strongest of the
    other two channels by at least ``red_threshold``.  Working on the channel
    margin rather than raw red intensity keeps greys and whites (where all
    three channels are high and roughly equal) out of the count."""
    crop = bgr_crop.astype(np.int16)
    other = np.maximum(crop[:, :, 0], crop[:, :, 1])   # max(blue, green)
    return (crop[:, :, 2] - other) >= red_threshold    # red dominance margin


def red_percentage(bgr_crop: Any, red_threshold: int = 40) -> float:
    """Percentage of pixels in a BGR crop where red visibly dominates."""
    mask = red_mask(bgr_crop, red_threshold)
    return float(np.count_nonzero(mask) * 100.0 / max(mask.size, 1))


def measure_bw_red(bgr_crop: Any, black_threshold: int = 60,
                   white_threshold: int = 200, red_threshold: int = 40) -> tuple:
    """Measure one ROI crop -> (black_pct, white_pct, red_pct, red_lum_pct).

    The three colour classes are mutually exclusive: a red-dominant pixel is
    counted as red and never as black or white.  This matters because red is
    dark in luminance terms -- pure red BGR(0,0,255) is only ~76 grey -- so a
    luminance-only black test would count almost any red as black and report a
    red change as a "black" deviation.

    ``red_lum_pct`` is the mean brightness of the red pixels expressed as a
    percentage of full scale (0-100), so a red region that merely gets darker
    or brighter without changing area is still visible as a red change.  It is
    0.0 when no red is present."""
    gray = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2GRAY)
    total = max(gray.size, 1)

    is_red = red_mask(bgr_crop, red_threshold)
    is_black = (gray <= black_threshold) & ~is_red
    is_white = (gray >= white_threshold) & ~is_red

    red_count = int(np.count_nonzero(is_red))
    red_lum_pct = (float(gray[is_red].mean()) * 100.0 / 255.0
                   if red_count else 0.0)

    return (float(np.count_nonzero(is_black) * 100.0 / total),
            float(np.count_nonzero(is_white) * 100.0 / total),
            float(red_count * 100.0 / total),
            red_lum_pct)


def _bw_red_deltas(metrics: Any, base_n: int) -> tuple:
    """Baseline the metric columns and fill in the deviation score.

    Returns (baseline_dict, deltas) where deltas has one column per tracked
    channel.  Red brightness only contributes where both the frame and the
    baseline actually contain red, so appearing/vanishing red does not show up
    as a spurious brightness swing."""
    base = np.median(metrics[:base_n, :BW_RED_LUM + 1], axis=0)
    d_black = metrics[:, BW_BLACK] - base[BW_BLACK]
    d_white = metrics[:, BW_WHITE] - base[BW_WHITE]
    d_red = metrics[:, BW_RED] - base[BW_RED]

    d_red_lum = metrics[:, BW_RED_LUM] - base[BW_RED_LUM]
    has_red = ((metrics[:, BW_RED] >= RED_LUM_MIN_COVERAGE_PCT)
               & (base[BW_RED] >= RED_LUM_MIN_COVERAGE_PCT))
    d_red_lum = np.where(has_red, d_red_lum, 0.0)

    deltas = (d_black, d_white, d_red, d_red_lum)
    score = np.abs(d_black)
    for d in deltas[1:]:
        score = np.maximum(score, np.abs(d))
    metrics[:, BW_DEV] = score

    baseline = {
        "black_pct": float(base[BW_BLACK]),
        "white_pct": float(base[BW_WHITE]),
        "red_pct": float(base[BW_RED]),
        "red_lum_pct": float(base[BW_RED_LUM]),
    }
    return baseline, deltas, score


def analyze_bw_composition(frames: list, roi: tuple, black_threshold: int = 60,
                           white_threshold: int = 200, allowed_deviation_pct: float = 3.0,
                           baseline_frames: int = 3, red_threshold: int = 40) -> dict:
    """Measure black/white/red percentages inside the ROI and flag real visual changes."""
    _ensure_runtime_dependencies()
    if not frames:
        return {
            "bw_metrics": np.empty((0, BW_COLUMNS), dtype=np.float32),
            "bw_events": [],
            "bw_baseline": {"black_pct": 0.0, "white_pct": 0.0, "red_pct": 0.0,
                            "red_lum_pct": 0.0},
            "bw_allowed_deviation_pct": max(float(allowed_deviation_pct), 0.0),
        }

    h, w = frames[0].shape[:2]
    x1, y1, x2, y2 = estimate_roi(frames[0], roi)
    x1 = max(0, min(int(x1), w - 1))
    x2 = max(x1 + 1, min(int(x2), w))
    y1 = max(0, min(int(y1), h - 1))
    y2 = max(y1 + 1, min(int(y2), h))
    black_threshold = max(0, min(int(black_threshold), 255))
    white_threshold = max(0, min(int(white_threshold), 255))
    if white_threshold <= black_threshold:
        white_threshold = min(255, black_threshold + 1)
    red_threshold = max(0, min(int(red_threshold), 255))

    rows = [measure_bw_red(frame[y1:y2, x1:x2], black_threshold,
                           white_threshold, red_threshold) + (0.0,)
            for frame in frames]

    metrics = np.asarray(rows, dtype=np.float32)
    base_n = max(1, min(int(baseline_frames), len(metrics)))
    bw_baseline, deltas, delta_score = _bw_red_deltas(metrics, base_n)
    delta_black, delta_white, delta_red, delta_red_lum = deltas

    allowed_deviation_pct = max(float(allowed_deviation_pct), 0.0)
    active = delta_score > allowed_deviation_pct
    events = []
    idx = 0
    while idx < len(active):
        if not active[idx]:
            idx += 1
            continue
        start = idx
        while idx + 1 < len(active) and active[idx + 1]:
            idx += 1
        end = idx
        window = delta_score[start:end + 1]
        peak = start + int(np.argmax(window))
        events.append({
            "start_frame": int(start),
            "end_frame": int(end),
            "peak_frame": int(peak),
            "jump_frame": int(start),
            "black_pct": float(metrics[peak, BW_BLACK]),
            "white_pct": float(metrics[peak, BW_WHITE]),
            "red_pct": float(metrics[peak, BW_RED]),
            "red_lum_pct": float(metrics[peak, BW_RED_LUM]),
            "delta_black_pct": float(delta_black[peak]),
            "delta_white_pct": float(delta_white[peak]),
            "delta_red_pct": float(delta_red[peak]),
            "delta_red_lum_pct": float(delta_red_lum[peak]),
            "max_deviation_pct": float(delta_score[peak]),
        })
        idx += 1

    return {
        "bw_metrics": metrics,
        "bw_events": events,
        "bw_baseline": bw_baseline,
        "bw_allowed_deviation_pct": allowed_deviation_pct,
    }


def format_bw_event_details(events: list, fps: float, max_events: int = 4) -> str:
    """Return compact alert details for the results panel."""
    if not events:
        return "No ROI black/white/red changes detected."
    lines = []
    for n, event in enumerate(events[:max_events], start=1):
        t = event["jump_frame"] / fps if fps > 0 else 0.0
        lines.append(
            f"#{n} f{event['start_frame']}-{event['end_frame']} "
            f"t={t:.2f}s B {event['black_pct']:.1f}% "
            f"W {event['white_pct']:.1f}% "
            f"R {event.get('red_pct', 0.0):.1f}% "
            f"RL {event.get('red_lum_pct', 0.0):.1f}% "
            f"dev {event['max_deviation_pct']:.1f}%"
        )
    if len(events) > max_events:
        lines.append(f"+{len(events) - max_events} more")
    return " | ".join(lines)


def frame_time_seconds(frame_idx: int, fps: float) -> float:
    return frame_idx / fps if fps and fps > 0 else 0.0


def video_duration_seconds(frame_count: int, fps: float) -> float:
    return frame_count / fps if fps and fps > 0 else 0.0


def build_bw_change_log(metrics: Any, allowed_deviation_pct: float = 0.0,
                        fps: float = 30.0) -> str:
    """Create a grouped text log of all ROI black/white/red composition changes."""
    if metrics is None or len(metrics) == 0:
        return "No black/white/red ROI metrics are available. Run analysis first."

    lines = [
        "Black/white/red ROI change log",
        f"Allowed deviation: > {allowed_deviation_pct:.2f}%",
        "",
    ]
    def _display_key(row):
        """Rounded display values — consecutive frames sharing these are grouped."""
        dev = float(row[BW_DEV])
        return (f"{float(row[BW_BLACK]):.1f}", f"{float(row[BW_WHITE]):.1f}",
                f"{float(row[BW_RED]):.1f}", f"{float(row[BW_RED_LUM]):.1f}",
                f"{dev:.1f}",
                "DISTURBANCE" if dev > allowed_deviation_pct else "baseline")

    def _append_line(s, e, key):
        black, white, red, red_lum, dev, status = key
        frame_text = f"frame={s}" if s == e else f"frames={s} to {e}"
        if s == e:
            time_text = f"time={frame_time_seconds(s, fps):.2f}s"
        else:
            time_text = (
                f"time={frame_time_seconds(s, fps):.2f}s "
                f"to {frame_time_seconds(e, fps):.2f}s"
            )
        lines.append(
            f"{frame_text} {time_text} black={black}% white={white}% red={red}% "
            f"red_lum={red_lum}% bw_dev={dev}% {status}"
        )

    start = 0
    prev = _display_key(metrics[0])
    for idx in range(1, len(metrics)):
        key = _display_key(metrics[idx])
        if key != prev:
            _append_line(start, idx - 1, prev)
            start = idx
            prev = key

    _append_line(start, len(metrics) - 1, prev)
    return "\n".join(lines)


def open_video_capture(video_path: Path):
    """Open a video with backend fallback to support real user input files."""
    _ensure_runtime_dependencies()
    candidates = [cv2.CAP_FFMPEG, cv2.CAP_AVFOUNDATION, cv2.CAP_GSTREAMER, cv2.CAP_ANY]
    for backend in candidates:
        try:
            cap = cv2.VideoCapture(str(video_path), backend)
            if cap.isOpened():
                return cap
        except Exception:
            continue

    raise FileNotFoundError(f"Could not open video: {video_path}")


def _fps_from_rate(rate: str) -> float:
    if not rate or rate == "0/0":
        return 30.0
    if "/" not in rate:
        return float(rate)
    num, den = rate.split("/", 1)
    den_f = float(den)
    return float(num) / den_f if den_f else 30.0


def probe_video_metadata_ffprobe(video_path: Path) -> dict:
    """Read metadata with ffprobe when OpenCV video metadata is unavailable."""
    _ensure_runtime_dependencies()
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration,nb_frames",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    if result.returncode != 0:
        raise FileNotFoundError(f"Could not probe video: {video_path}")
    values = [line.strip() for line in result.stdout.splitlines()]
    if len(values) < 5:
        raise RuntimeError(f"Incomplete video metadata for: {video_path}")
    width = int(float(values[0]))
    height = int(float(values[1]))
    fps = _fps_from_rate(values[2])
    duration_s = 0.0 if values[3] == "N/A" else float(values[3])
    frame_count = (
        int(round(duration_s * fps))
        if values[4] == "N/A"
        else int(float(values[4]))
    )
    estimated_mb = width * height * 3 * frame_count / 1_000_000
    return {"fps": fps, "frame_count": frame_count, "width": width,
            "height": height, "duration_s": duration_s, "estimated_mb": estimated_mb}


def load_video_frames_ffmpeg(video_path: Path) -> tuple:
    """Decode frames with ffmpeg when the installed OpenCV backend cannot read MP4."""
    _ensure_runtime_dependencies()
    meta = probe_video_metadata_ffprobe(video_path)
    width = int(meta["width"])
    height = int(meta["height"])
    frame_size = width * height * 3
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frames = []
    try:
        while True:
            raw = proc.stdout.read(frame_size)
            if not raw:
                break
            if len(raw) != frame_size:
                raise RuntimeError("Incomplete frame read from ffmpeg.")
            frames.append(
                np.frombuffer(raw, dtype=np.uint8)
                .reshape((height, width, 3))
                .copy()
            )
        _, stderr = proc.communicate(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode != 0:
        msg = stderr.decode("utf-8", errors="replace") if stderr else ""
        raise RuntimeError(f"ffmpeg could not decode video: {msg}")
    return frames, float(meta["fps"]), len(frames)


def extract_signal(video_path: Path, roi: tuple = None, blur_kernel: int = 5,
                   threshold_multiplier: float = 0.18) -> tuple:
    """Load a video file and compute the disturbance metric frame by frame."""
    _ensure_runtime_dependencies()
    frames, fps, _ = load_video_frames(video_path)
    signal, start_idx, end_idx, baseline, threshold, beam_roi = extract_signal_from_frames(
        frames, roi=roi, blur_kernel=blur_kernel, threshold_multiplier=threshold_multiplier
    )
    return signal, start_idx, end_idx, baseline, threshold, beam_roi, fps


def load_video_frames(video_path: Path) -> tuple:
    """Return frames, fps, and frame count for a real video path."""
    _ensure_runtime_dependencies()
    if video_path.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}:
        try:
            return load_video_frames_ffmpeg(video_path)
        except Exception:
            pass
    try:
        cap = open_video_capture(video_path)
    except FileNotFoundError:
        return load_video_frames_ffmpeg(video_path)
    frames = []
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    return frames, fps, len(frames)


def probe_video_metadata(video_path: Path) -> dict:
    """Read video metadata without decoding frames — fast pre-flight check."""
    _ensure_runtime_dependencies()
    if video_path.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}:
        try:
            return probe_video_metadata_ffprobe(video_path)
        except Exception:
            pass
    try:
        cap = open_video_capture(video_path)
    except FileNotFoundError:
        return probe_video_metadata_ffprobe(video_path)
    fps         = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width       = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)  or 0)
    height      = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()
    duration_s   = frame_count / fps if fps > 0 else 0.0
    estimated_mb = width * height * 3 * frame_count / 1_000_000
    return {"fps": fps, "frame_count": frame_count, "width": width,
            "height": height, "duration_s": duration_s, "estimated_mb": estimated_mb}


def compute_velocity(start_idx: int, end_idx: int, fps: int, beam_length_mm: float = 10.0) -> dict:
    """Convert the disturbance interval to time and estimate a settling velocity."""
    duration_s = (end_idx - start_idx + 1) / fps
    velocity = beam_length_mm / duration_s if duration_s > 0 else math.inf
    return {
        "start_frame": start_idx,
        "end_frame": end_idx,
        "duration_frames": end_idx - start_idx + 1,
        "duration_seconds": duration_s,
        "velocity_mm_per_s": velocity,
    }


def plot_signal(signal: Any, threshold: float, output_path: Path,
                fps: float = 30.0, start_idx: int = None, end_idx: int = None,
                bw_events: list = None) -> None:
    """Save a chart of the disturbance signal. Uses Figure directly (thread-safe, no GUI event loop)."""
    _ensure_runtime_dependencies()
    mpl_cache_dir = Path(__file__).with_name(".matplotlib-cache")
    mpl_cache_dir.mkdir(exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(mpl_cache_dir))

    import matplotlib
    matplotlib.use("Agg")  # non-interactive backend; must be set before Figure import
    from matplotlib.figure import Figure as MplFigure

    n = len(signal)
    fig = MplFigure(figsize=(10, 4))
    ax = fig.add_subplot(111)
    x = np.arange(n)

    # BW event windows (purple) — redrawn when Allowed Deviation changes
    if bw_events:
        first = True
        for ev in bw_events:
            s = max(0, int(ev.get("start_frame", 0)))
            e = min(n - 1, int(ev.get("end_frame", 0)))
            if s <= e:
                ax.axvspan(s, e + 1, alpha=0.15, color="tab:purple",
                           label="BW event" if first else "_nolegend_")
                first = False

    # Shaded disturbance window (fringe signal threshold crossing)
    if start_idx is not None and end_idx is not None and 0 <= start_idx < end_idx <= n:
        ax.axvspan(start_idx, end_idx, alpha=0.13, color="tab:orange",
                   label="Disturbance window")

    ax.plot(x, signal, linewidth=2, color="tab:blue", label="Fringe metric")
    ax.axhline(threshold, color="tab:red", linestyle="--", linewidth=1.5, label="Threshold")

    # Dotted vertical markers at onset / offset change points
    if start_idx is not None and 0 <= start_idx < n:
        ax.axvline(start_idx, color="tab:green", linewidth=1.5, linestyle=":", alpha=0.9)
    if end_idx is not None and 0 <= end_idx < n:
        ax.axvline(end_idx, color="tab:red", linewidth=1.5, linestyle=":", alpha=0.9)

    if n:
        # Build tick set anchored to key event frames
        tick_set = {0, n - 1}
        if start_idx is not None:
            tick_set.add(max(0, min(int(start_idx), n - 1)))
        if end_idx is not None:
            tick_set.add(max(0, min(int(end_idx), n - 1)))
        # Signal peak inside the disturbance window
        if start_idx is not None and end_idx is not None:
            s = max(0, int(start_idx))
            e = min(n - 1, int(end_idx))
            if s < e:
                tick_set.add(int(np.argmax(signal[s:e + 1])) + s)
        # Pad to ~8 ticks with evenly-spaced frames
        for t in np.linspace(0, n - 1, 8, dtype=int):
            tick_set.add(int(t))

        ticks = sorted(tick_set)
        ax.set_xticks(ticks)
        ax.set_xticklabels([
            f"f{idx}\n{frame_time_seconds(int(idx), fps):.2f}s"
            for idx in ticks
        ], fontsize=7)

    ax.set_xlabel("Frame  ·  Time (s)", fontsize=9)
    ax.set_ylabel("Normalized disturbance", fontsize=9)
    ax.set_title("Beam disturbance signal — frame / time axis", fontsize=10)
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)


def annotate_preview_frame(frame: Any, frame_idx: int, signal: Any,
                            threshold: float, start_idx: int, end_idx: int,
                            beam_roi: tuple, bw_metrics=None,
                            allowed_deviation_pct: float = 0.0) -> Any:
    """Overlay ROI box and status bar.  Text is rendered in a dark translucent bar
    at the very bottom of the frame — safely outside the ROI analysis area and
    never included in the brightness metric calculation."""
    _ensure_runtime_dependencies()
    annotated = frame.copy()
    h, w = annotated.shape[:2]
    x1, y1, x2, y2 = beam_roi
    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 255), 2)

    if bw_metrics is not None and len(bw_metrics) > frame_idx:
        bw_dev = float(bw_metrics[frame_idx][BW_DEV])
        state = "visual change" if bw_dev > allowed_deviation_pct else "baseline"
    else:
        state = "beam signal" if start_idx <= frame_idx <= end_idx else "baseline"
    dot_color  = (60, 200, 60) if state == "baseline" else (60, 60, 220)
    metric_val = float(signal[frame_idx]) if len(signal) > frame_idx else 0.0

    # Semi-transparent dark bar at the bottom. Scale it with source resolution
    # so it remains readable after high-resolution video is resized in the UI.
    scale = max(1.0, min(w / 640.0, h / 360.0))
    font_scale = 0.45 * scale
    thickness = max(1, int(round(1.5 * scale)))
    pad_x = int(10 * scale)
    pad_bottom = int(10 * scale)
    bar_h = int(38 * scale)
    bar_y = max(0, h - bar_h)
    bar_region = annotated[bar_y:h, :]
    dark_region = np.full_like(bar_region, (15, 15, 15))
    cv2.addWeighted(dark_region, 0.72, bar_region, 0.28, 0, bar_region)

    label = (f"Frame {frame_idx}  |  {state.upper()}"
             f"  |  metric {metric_val:.4f}  |  thr {threshold:.4f}")
    cv2.putText(annotated, label, (pad_x, h - pad_bottom),
                cv2.FONT_HERSHEY_SIMPLEX, font_scale,
                (235, 235, 235), thickness, cv2.LINE_AA)
    dot_r = max(5, int(6 * scale))
    cv2.circle(annotated, (w - pad_x - dot_r, h - bar_h // 2),
               dot_r, dot_color, -1)
    return annotated


def run_analysis(video_path: Path, blur_kernel: int = 5, beam_length_mm: float = 10.0,
                 threshold_multiplier: float = 0.18, roi: tuple = None,
                 use_demo: bool = False, save_plot: bool = True,
                 black_threshold: int = 60, white_threshold: int = 200,
                 allowed_deviation_pct: float = 3.0,
                 red_threshold: int = 40) -> dict:
    """Run the analysis and return the signal, timing, and preview data."""
    _ensure_runtime_dependencies()

    if use_demo:
        frames = generate_demo_frames()
        signal, start_idx, end_idx, baseline, threshold, beam_roi = extract_signal_from_frames(
            frames, roi=roi, blur_kernel=blur_kernel, threshold_multiplier=threshold_multiplier
        )
        fps = 30.0
        bw_result = analyze_bw_composition(
            frames, beam_roi,
            black_threshold=black_threshold, white_threshold=white_threshold,
            allowed_deviation_pct=allowed_deviation_pct,
            red_threshold=red_threshold,
        )
    else:
        if not os.path.isfile(video_path):
            raise FileNotFoundError(f"Video not found: {video_path}")
        # Stream through video once — no full-frame buffer kept in RAM
        r = _analyze_video_one_pass(
            video_path, roi=roi, blur_kernel=blur_kernel,
            threshold_multiplier=threshold_multiplier,
            black_threshold=black_threshold, white_threshold=white_threshold,
            allowed_deviation_pct=allowed_deviation_pct,
            red_threshold=red_threshold,
        )
        fps       = r["fps"]
        signal    = r["signal"]
        start_idx = r["start_idx"]
        end_idx   = r["end_idx"]
        baseline  = r["baseline"]
        threshold = r["threshold"]
        beam_roi  = r["beam_roi"]
        bw_result = {k: r[k] for k in (
            "bw_metrics", "bw_events", "bw_baseline", "bw_allowed_deviation_pct"
        )}
        # On-demand reader: reads frames from disk only when the preview panel asks
        frames = VideoFrameReader(
            video_path, r["frame_count"], fps, r["width"], r["height"]
        )

    stats = compute_velocity(start_idx, end_idx, fps=fps, beam_length_mm=beam_length_mm)
    signal_plot_path = Path("beam_signal_trace.png")
    if save_plot:
        plot_signal(signal, threshold, signal_plot_path, fps=fps,
                    start_idx=start_idx, end_idx=end_idx,
                    bw_events=bw_result.get("bw_events"))

    summary = [
        "Beam disturbance analysis",
        "-" * 32,
        f"Video: {video_path}",
        f"ROI used: {beam_roi}",
        f"Baseline intensity: {baseline:.2f}",
        f"Threshold: {threshold:.4f}",
        f"Start frame: {start_idx}",
        f"End frame: {end_idx}",
        f"Duration: {stats['duration_frames']} frames ({stats['duration_seconds']:.3f} s)",
        f"Estimated settling velocity: {stats['velocity_mm_per_s']:.3f} mm/s",
        f"Visual change alerts: {len(bw_result['bw_events'])}",
    ]
    if save_plot:
        summary.append("Signal plot saved to: beam_signal_trace.png")
    return {
        "summary": "\n".join(summary),
        "frames": frames,
        "signal": signal,
        "start_idx": start_idx,
        "end_idx": end_idx,
        "threshold": threshold,
        "beam_roi": beam_roi,
        "fps": fps,
        "baseline": baseline,
        "signal_image_path": str(signal_plot_path) if save_plot and signal_plot_path.exists() else None,
        **bw_result,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Streaming frame I/O — reads one frame at a time so RAM stays near-constant
# regardless of video length, resolution, or frame-rate.
# ─────────────────────────────────────────────────────────────────────────────

def _iter_video_frames(video_path: Path):
    """Yield BGR frames one at a time; mirrors the backend priority of load_video_frames."""
    ext = video_path.suffix.lower()
    if ext in {".mp4", ".mov", ".avi", ".mkv"}:
        try:
            meta       = probe_video_metadata_ffprobe(video_path)
            w, h       = int(meta["width"]), int(meta["height"])
            frame_size = w * h * 3
            cmd        = ["ffmpeg", "-v", "error", "-i", str(video_path),
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                while True:
                    raw = proc.stdout.read(frame_size)
                    if not raw or len(raw) < frame_size:
                        break
                    yield np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)).copy()
                proc.communicate(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
            return
        except Exception:
            pass
    try:
        cap = open_video_capture(video_path)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield frame
        cap.release()
    except Exception:
        pass


def _analyze_video_one_pass(
    video_path: Path,
    roi: tuple = None,
    blur_kernel: int = 5,
    threshold_multiplier: float = 0.18,
    black_threshold: int = 60,
    white_threshold: int = 200,
    allowed_deviation_pct: float = 3.0,
    red_threshold: int = 40,
) -> dict:
    """Stream through the video exactly once, computing all metrics with no frame buffer.

    Peak RAM is bounded by ~10 BGR frames (baseline window) + two O(N) scalar
    arrays — independent of resolution or duration."""
    meta   = probe_video_metadata(video_path)
    fps    = meta["fps"] or 30.0
    width  = int(meta["width"])
    height = int(meta["height"])

    black_threshold = max(0, min(int(black_threshold), 255))
    white_threshold = max(0, min(int(white_threshold), 255))
    if white_threshold <= black_threshold:
        white_threshold = min(255, black_threshold + 1)
    red_threshold = max(0, min(int(red_threshold), 255))

    gen = _iter_video_frames(video_path)

    # Buffer first 10 frames for baseline computation only (~60 MB max)
    buf_bgr: list = []
    for frame in gen:
        buf_bgr.append(frame)
        if len(buf_bgr) >= 10:
            break

    if not buf_bgr:
        raise ValueError("Video contains no frames.")

    buf_gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in buf_bgr]

    x1, y1, x2, y2 = estimate_roi(buf_gray[0], roi)
    x2 = min(x2, buf_gray[0].shape[1])
    y2 = min(y2, buf_gray[0].shape[0])
    beam_roi = (x1, y1, x2, y2)

    bx1 = max(0, min(x1, width - 1))
    bx2 = max(bx1 + 1, min(x2, width))
    by1 = max(0, min(y1, height - 1))
    by2 = max(by1 + 1, min(y2, height))

    baseline = float(np.median([np.mean(g[y1:y2, x1:x2]) for g in buf_gray]))

    def _sig_metric(gray: Any) -> float:
        roi_blur = cv2.GaussianBlur(gray[y1:y2, x1:x2], (blur_kernel, blur_kernel), 0)
        return float((baseline - np.mean(roi_blur)) / max(baseline, 1.0))

    def _bw_row(bgr: Any) -> tuple:
        return measure_bw_red(bgr[by1:by2, bx1:bx2], black_threshold,
                              white_threshold, red_threshold) + (0.0,)

    # Process the buffered first 10 frames, then continue streaming the rest
    signal_metrics: list = [_sig_metric(g) for g in buf_gray]
    bw_rows:        list = [_bw_row(f)     for f in buf_bgr]
    del buf_bgr, buf_gray

    for frame_bgr in gen:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        signal_metrics.append(_sig_metric(gray))
        bw_rows.append(_bw_row(frame_bgr))

    if not signal_metrics:
        raise ValueError("Video contains no frames after streaming.")

    # Signal post-processing (mirrors extract_signal_from_frames logic exactly)
    metrics_arr = np.asarray(signal_metrics, dtype=np.float32)
    smooth      = np.convolve(metrics_arr, np.ones(5) / 5.0, mode="same")
    threshold   = float(threshold_multiplier * np.max(smooth))
    lower       = threshold * 0.70
    active      = np.zeros(len(smooth), dtype=bool)
    in_dist     = False
    for i, val in enumerate(smooth):
        if not in_dist and val >= threshold:
            in_dist = True
        elif in_dist and val < lower:
            in_dist = False
        active[i] = in_dist

    if not np.any(active):
        raise RuntimeError("No active beam disturbance found in the signal.")

    start_idx = int(np.argmax(active))
    end_idx   = int(len(active) - 1 - np.argmax(active[::-1]))

    # BW post-processing — shares the baselining helper with analyze_bw_composition
    bw_arr   = np.asarray(bw_rows, dtype=np.float32)
    base_n   = max(1, min(3, len(bw_arr)))
    bw_base, bw_deltas, delta = _bw_red_deltas(bw_arr, base_n)
    d_blk, d_wht, d_red, d_red_lum = bw_deltas

    allowed_dev = max(float(allowed_deviation_pct), 0.0)
    active_bw   = delta > allowed_dev
    bw_events: list = []
    i = 0
    while i < len(active_bw):
        if not active_bw[i]:
            i += 1
            continue
        es = i
        while i + 1 < len(active_bw) and active_bw[i + 1]:
            i += 1
        ee   = i
        win  = delta[es:ee + 1]
        peak = es + int(np.argmax(win))
        bw_events.append({
            "start_frame":       int(es),
            "end_frame":         int(ee),
            "peak_frame":        int(peak),
            "jump_frame":        int(es),
            "black_pct":         float(bw_arr[peak, BW_BLACK]),
            "white_pct":         float(bw_arr[peak, BW_WHITE]),
            "red_pct":           float(bw_arr[peak, BW_RED]),
            "red_lum_pct":       float(bw_arr[peak, BW_RED_LUM]),
            "delta_black_pct":   float(d_blk[peak]),
            "delta_white_pct":   float(d_wht[peak]),
            "delta_red_pct":     float(d_red[peak]),
            "delta_red_lum_pct": float(d_red_lum[peak]),
            "max_deviation_pct": float(delta[peak]),
        })
        i += 1

    return {
        "fps":                    fps,
        "width":                  width,
        "height":                 height,
        "frame_count":            len(signal_metrics),
        "signal":                 smooth,
        "start_idx":              start_idx,
        "end_idx":                end_idx,
        "baseline":               baseline,
        "threshold":              threshold,
        "beam_roi":               beam_roi,
        "bw_metrics":             bw_arr,
        "bw_events":              bw_events,
        "bw_baseline":            bw_base,
        "bw_allowed_deviation_pct": allowed_dev,
    }


class VideoFrameReader:
    """On-demand frame reader for the preview panel.

    Appears as a sequence (supports len / bool / index / iteration) but reads
    individual frames from disk via a kept-open VideoCapture, with a small LRU
    cache to absorb scrubbing and mode-switches.  Background analysis threads
    use _iter_video_frames directly and never touch this object's VideoCapture,
    so no locking is required."""

    _CACHE_SIZE = 16

    def __init__(self, video_path: Path, frame_count: int, fps: float,
                 width: int, height: int) -> None:
        self._path        = video_path
        self._frame_count = frame_count
        self._fps         = fps
        self._w           = width
        self._h           = height
        self._cap         = None
        self._cap_pos     = -1
        self._cache: dict = {}
        self._cache_order: list = []

    # ── Public sequence interface ─────────────────────────────────────────────
    def __len__(self) -> int:
        return self._frame_count

    def __bool__(self) -> bool:
        return self._frame_count > 0

    def __getitem__(self, idx: int) -> Any:
        if idx < 0:
            idx += self._frame_count
        if idx < 0 or idx >= self._frame_count:
            raise IndexError(f"Frame index {idx} out of range [0, {self._frame_count})")
        cached = self._cache.get(idx)
        if cached is not None:
            return cached
        frame = self._read_frame(idx)
        self._put_cache(idx, frame)
        return frame

    def __iter__(self):
        for i in range(self._frame_count):
            yield self[i]

    @property
    def video_path(self) -> Path:
        return self._path

    # ── Internal helpers ──────────────────────────────────────────────────────
    def _put_cache(self, idx: int, frame: Any) -> None:
        if idx in self._cache:
            return
        if len(self._cache_order) >= self._CACHE_SIZE:
            oldest = self._cache_order.pop(0)
            self._cache.pop(oldest, None)
        self._cache[idx] = frame
        self._cache_order.append(idx)

    def _open_cap(self) -> bool:
        if self._cap is not None and self._cap.isOpened():
            return True
        try:
            self._cap     = open_video_capture(self._path)
            self._cap_pos = 0
            return True
        except Exception:
            self._cap = None
            return False

    def _read_frame(self, idx: int) -> Any:
        if self._open_cap():
            if self._cap_pos != idx:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, float(idx))
                self._cap_pos = idx
            ok, frame = self._cap.read()
            self._cap_pos = idx + 1
            if ok and frame is not None:
                return frame
        return self._ffmpeg_frame(idx)

    def _ffmpeg_frame(self, idx: int) -> Any:
        """Single-frame fallback via ffmpeg when OpenCV seek fails."""
        ts  = idx / self._fps if self._fps > 0 else 0.0
        cmd = [
            "ffmpeg", "-v", "error", "-ss", f"{ts:.6f}",
            "-i", str(self._path), "-frames:v", "1",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
        ]
        try:
            proc       = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            frame_size = self._w * self._h * 3
            raw, _     = proc.communicate(timeout=15)
            if len(raw) >= frame_size:
                return (np.frombuffer(raw[:frame_size], dtype=np.uint8)
                        .reshape((self._h, self._w, 3)).copy())
        except Exception:
            pass
        return np.zeros((self._h, self._w, 3), dtype=np.uint8)

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._cache.clear()
        self._cache_order.clear()


def launch_gui() -> None:
    """Launch the Sediment Beam Analysis GUI."""
    _ensure_runtime_dependencies()
    import threading
    import shutil

    root = tk.Tk()
    root.title("Sediment Beam Analysis")
    root.geometry("1300x960")
    root.minsize(1000, 700)

    loading_lbl = ttk.Label(root, text="Loading interface…", style="Dim.TLabel")
    loading_lbl.place(relx=0.5, rely=0.5, anchor="center")
    root.update_idletasks()

    # ── Palette ──────────────────────────────────────────────────────────────
    BG       = "#f0f2f4"
    CARD     = "#ffffff"
    BORDER   = "#c9cdd4"
    TXT      = "#202124"
    MUTED    = "#5f6368"
    ACCENT   = "#1a73e8"
    ACCENT_H = "#1557b0"
    SEC      = "#dadce0"
    SEC_H    = "#bdc1c6"
    SUCCESS  = "#188038"
    ERR      = "#c5221f"
    WARN     = "#e37400"
    DARK_BG  = "#202124"

    # ── TTK "clam" theme ──────────────────────────────────────────────────────
    # clam draws all widgets in pure Tk — no native macOS AppKit rendering.
    # This makes colors immune to system dark mode on any Tk version.
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TXT,
                    font=("Arial", 10), relief="flat")
    style.configure("TFrame",              background=BG)
    style.configure("Card.TFrame",         background=CARD)
    style.configure("Bdg.TFrame",          background=BORDER)
    style.configure("TLabel",              background=BG,   foreground=TXT,   font=("Arial", 10))
    style.configure("BG.TLabel",           background=BG,   foreground=TXT,   font=("Arial", 10))
    style.configure("Dim.TLabel",          background=BG,   foreground=MUTED, font=("Arial", 9))
    style.configure("Card.TLabel",         background=CARD, foreground=TXT,   font=("Arial", 10))
    style.configure("Mut.TLabel",          background=CARD, foreground=MUTED, font=("Arial", 9))
    style.configure("Ttl.TLabel",          background=CARD, foreground=TXT,   font=("Arial", 11, "bold"),
                    padding=(12, 8, 12, 4))
    style.configure("Fld.TLabel",          background=CARD, foreground=TXT,   font=("Arial", 9, "bold"))
    style.configure("Hnt.TLabel",          background=CARD, foreground=MUTED, font=("Arial", 8))
    style.configure("Hdr.TLabel",          background=BG,   foreground=TXT,   font=("Arial", 17, "bold"))
    style.configure("Sub.TLabel",          background=BG,   foreground=MUTED, font=("Arial", 10))
    style.configure("Res.TLabel",          background=CARD, foreground=MUTED, font=("Arial", 9),
                    padding=(8, 4, 0, 0))
    style.configure("TButton",             background=SEC,    foreground=TXT,
                    font=("Arial", 10), padding=(10, 6), borderwidth=0)
    style.map("TButton",
              background=[("active", SEC_H), ("pressed", SEC_H), ("disabled", SEC)],
              foreground=[("disabled", MUTED)])
    style.configure("P.TButton",           background=ACCENT, foreground="#ffffff",
                    font=("Arial", 10, "bold"), padding=(10, 6), borderwidth=0)
    style.map("P.TButton",
              background=[("active", ACCENT_H), ("pressed", ACCENT_H), ("disabled", SEC)],
              foreground=[("disabled", MUTED)])
    style.configure("TEntry",              fieldbackground=CARD, foreground=TXT,
                    borderwidth=1, padding=4)
    style.map("TEntry",                    fieldbackground=[("disabled", BG)])
    style.configure("TRadiobutton",        background=BG,   foreground=TXT,  font=("Arial", 10))
    style.map("TRadiobutton",              background=[("active", BG)])
    style.configure("Card.TRadiobutton",   background=CARD, foreground=TXT,  font=("Arial", 9))
    style.map("Card.TRadiobutton",         background=[("active", CARD)])
    style.configure("Horizontal.TScale",   background=BG, troughcolor=BORDER, sliderthickness=14)
    style.configure("Vertical.TScrollbar", background=SEC, troughcolor=BG,
                    arrowcolor=TXT, bordercolor=BORDER)
    style.map("Vertical.TScrollbar",
              background=[("active", SEC_H), ("disabled", SEC)])
    root.configure(bg=BG)

    # ── App state ────────────────────────────────────────────────────────────
    app_state = {"state": "no_video", "is_playing": False,
                 "video_source": None, "video_name": ""}
    analysis_data = {
        "frames": [], "signal": np.array([]),
        "start_idx": 0, "end_idx": 0, "threshold": 0.0,
        "beam_roi": (0, 0, 0, 0), "fps": 30.0, "baseline": 0.0,
        "signal_image_path": None, "video_width": 0, "video_height": 0,
        "current_proc_frame": None,
        "bw_metrics": np.empty((0, BW_COLUMNS), dtype=np.float32),
        "bw_events": [],
        "bw_baseline": {"black_pct": 0.0, "white_pct": 0.0, "red_pct": 0.0,
                        "red_lum_pct": 0.0},
        "bw_change_log": "",
    }

    video_var         = tk.StringVar(value="")
    blur_var          = tk.StringVar(value="5")
    beam_var          = tk.StringVar(value="10.0")
    threshold_var     = tk.StringVar(value="0.18")
    black_thr_var     = tk.StringVar(value="60")
    white_thr_var     = tk.StringVar(value="200")
    red_thr_var       = tk.StringVar(value="40")
    deviation_var     = tk.StringVar(value="3.0")
    roi_var           = tk.StringVar(value="")
    current_frame_var = tk.IntVar(value=0)
    status_var        = tk.StringVar(value="No video loaded.")
    source_label_var  = tk.StringVar(value="Source: none")
    preview_mode_var  = tk.StringVar(value="Processed")
    frame_info_var    = tk.StringVar(value="")
    res_label_var     = tk.StringVar(value="")
    export_status_var = tk.StringVar(value="")
    debug_var         = tk.StringVar(value="")
    speed_var         = tk.StringVar(value="1×")
    fps_override_var  = tk.StringVar(value="")
    play_after_id     = [None]
    resize_after_id   = [None]
    preview_refresh_id = [None]
    signal_plot_photo = [None]
    task_id           = [0]
    change_jump_idx   = [0]
    slider_after_id   = [None]
    settings_after_id = [None]
    _sig_plot_cache   = {"path": None, "pil_img": None}
    _slider_prog      = [False]  # suppresses _on_slider during programmatic .set() calls

    # ── Widget helpers ───────────────────────────────────────────────────────
    def _btn(parent, text, cmd, primary=False, **kw):
        return ttk.Button(parent, text=text, command=cmd,
                          style="P.TButton" if primary else "TButton", **kw)

    def _section(parent, title):
        """Titled card. Returns body frame (pre-packed inside ring)."""
        ring = ttk.Frame(parent, style="Bdg.TFrame", padding=1)
        ring.pack(fill="x", padx=4, pady=(0, 8))
        inner = ttk.Frame(ring, style="Card.TFrame")
        inner.pack(fill="both", expand=True)
        ttk.Label(inner, text=title, style="Ttl.TLabel").pack(fill="x", anchor="w")
        ttk.Frame(inner, style="Bdg.TFrame", height=1).pack(fill="x", padx=12)
        body = ttk.Frame(inner, style="Card.TFrame", padding=(12, 8))
        body.pack(fill="x")
        return body

    def _entry_group(parent, label_text, var, hint=None):
        grp = ttk.Frame(parent, style="Card.TFrame")
        grp.pack(fill="x", pady=(2, 0))
        ttk.Label(grp, text=label_text, style="Fld.TLabel").pack(anchor="w")
        e = ttk.Entry(grp, textvariable=var)
        e.pack(fill="x", pady=(1, 0))
        if hint:
            ttk.Label(grp, text=hint, style="Hnt.TLabel").pack(anchor="w")
        return e

    # ═══════════════════════════════════════════════════════════════════════
    # ROOT LAYOUT — pack bottom items first so content fills the middle
    # ═══════════════════════════════════════════════════════════════════════

    # STATUS BAR (bottom)
    sts = ttk.Frame(root, style="TFrame", padding=(16, 5))
    sts.pack(side="bottom", fill="x")
    ttk.Frame(root, style="Bdg.TFrame", height=1).pack(side="bottom", fill="x")
    status_dot = ttk.Label(sts, text="●", style="Dim.TLabel")
    status_dot.pack(side="left")
    ttk.Label(sts, textvariable=status_var,
              style="Dim.TLabel").pack(side="left", padx=(4, 0))

    # RESULTS + EXPORT (above status bar)
    bot = ttk.Frame(root, style="TFrame", padding=(10, 8))
    bot.pack(side="bottom", fill="x")
    ttk.Frame(root, style="Bdg.TFrame", height=1).pack(side="bottom", fill="x")

    # Results card
    res_ring = ttk.Frame(bot, style="Bdg.TFrame", padding=1)
    res_ring.pack(side="left", fill="both", expand=True, padx=(0, 8))
    res_card = ttk.Frame(res_ring, style="Card.TFrame")
    res_card.pack(fill="both", expand=True)
    ttk.Label(res_card, text="Analysis Results",
              style="Ttl.TLabel").pack(fill="x", anchor="w")
    ttk.Frame(res_card, style="Bdg.TFrame", height=1).pack(fill="x", padx=12)
    rg = ttk.Frame(res_card, style="Card.TFrame", padding=(12, 8))
    rg.pack(fill="x")

    result_vars = {}
    _FIELDS = [
        ("video",       "Video"),
        ("roi",         "ROI"),
        ("baseline",    "Baseline Intensity"),
        ("threshold",   "Threshold"),
        ("fps",         "FPS"),
        ("start_frame", "Start Frame"),
        ("end_frame",   "End Frame"),
        ("duration",    "Duration"),
        ("velocity",    "Est. Settling Velocity"),
        ("bw_alerts",   "Visual Change Alerts"),
        ("bw_details",  "Change Details"),
    ]
    for col_off, chunk in enumerate([_FIELDS[:5], _FIELDS[5:]]):
        for r, (key, lbl_text) in enumerate(chunk):
            result_vars[key] = tk.StringVar(value="—")
            if key == "bw_details":
                row = max(len(_FIELDS[:5]), len(_FIELDS[5:]))
                ttk.Label(rg, text=lbl_text + ":", style="Fld.TLabel",
                          width=22).grid(row=row, column=0,
                                         sticky="nw", padx=(0, 4), pady=(3, 1))
                ttk.Label(rg, textvariable=result_vars[key], style="Card.TLabel",
                          wraplength=720, justify="left").grid(
                              row=row, column=1, columnspan=3,
                              sticky="ew", pady=(3, 1))
            else:
                ttk.Label(rg, text=lbl_text + ":", style="Fld.TLabel",
                          width=22).grid(row=r, column=col_off * 2,
                                         sticky="w", padx=(0, 4), pady=1)
                # The alerts line carries three baseline percentages, so let it
                # wrap instead of clipping at the fixed value-column width.
                if key == "bw_alerts":
                    val_lbl = ttk.Label(rg, textvariable=result_vars[key],
                                        style="Card.TLabel", wraplength=300,
                                        justify="left")
                else:
                    val_lbl = ttk.Label(rg, textvariable=result_vars[key],
                                        style="Card.TLabel", width=24)
                val_lbl.grid(row=r, column=col_off * 2 + 1, sticky="w", pady=1)

    # Export card
    exp_ring = ttk.Frame(bot, style="Bdg.TFrame", padding=1)
    exp_ring.pack(side="left", fill="y")
    exp_inner = ttk.Frame(exp_ring, style="Card.TFrame")
    exp_inner.pack(fill="both", expand=True)
    eb = ttk.Frame(exp_inner, style="Card.TFrame", padding=(14, 10))
    eb.pack(fill="both", expand=True)
    ttk.Label(eb, text="Export", style="Ttl.TLabel").pack(anchor="w")
    ttk.Frame(eb, style="Bdg.TFrame", height=1).pack(fill="x", pady=(0, 8))
    export_btn = _btn(eb, "Export Signal Image", lambda: _export_image(), primary=True)
    export_btn.pack(fill="x", pady=(0, 6))
    export_btn.state(["disabled"])
    export_frame_btn = _btn(eb, "Export Current Frame", lambda: _export_frame())
    export_frame_btn.pack(fill="x")
    export_frame_btn.state(["disabled"])
    export_bw_log_btn = _btn(eb, "Export BW Log", lambda: _export_bw_log())
    export_bw_log_btn.pack(fill="x", pady=(6, 0))
    export_bw_log_btn.state(["disabled"])
    ttk.Label(eb, textvariable=export_status_var, style="Mut.TLabel",
              wraplength=170, justify="left").pack(anchor="w", pady=(6, 0))

    # HEADER (top)
    hdr = ttk.Frame(root, style="TFrame", padding=(20, 14))
    hdr.pack(side="top", fill="x")
    ttk.Label(hdr, text="Sediment Settling Velocity Analyzer",
              style="Hdr.TLabel").pack(anchor="w")
    ttk.Label(hdr,
              text="Select a video or use the demo to analyze beam disturbance "
                   "and estimate settling velocity.",
              style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
    ttk.Frame(root, style="Bdg.TFrame", height=1).pack(side="top", fill="x")

    # MAIN CONTENT
    content = ttk.Frame(root, style="TFrame")
    content.pack(side="top", fill="both", expand=True)

    # ═══════════════════════════════════════════════════════════════════════
    # LEFT SIDEBAR — scrollable so added controls are always reachable
    # ═══════════════════════════════════════════════════════════════════════
    left_col = ttk.Frame(content, style="TFrame", width=300)
    left_col.pack(side="left", fill="y", padx=(10, 0), pady=10)
    left_col.pack_propagate(False)
    left_canvas = tk.Canvas(left_col, bg=BG, highlightthickness=0, width=300)
    left_scroll = ttk.Scrollbar(left_col, orient="vertical",
                                command=left_canvas.yview)
    left_canvas.configure(yscrollcommand=left_scroll.set)
    left_scroll.pack(side="right", fill="y")
    left_canvas.pack(side="left", fill="both", expand=True)
    left = ttk.Frame(left_canvas, style="TFrame")
    left_window = left_canvas.create_window((0, 0), window=left, anchor="nw")

    def _sync_left_scroll(_event=None):
        left_canvas.configure(scrollregion=left_canvas.bbox("all"))

    def _sync_left_width(event):
        left_canvas.itemconfigure(left_window, width=event.width)

    left.bind("<Configure>", _sync_left_scroll)
    left_canvas.bind("<Configure>", _sync_left_width)

    def _on_left_wheel(event):
        if event.num == 4:
            left_canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            left_canvas.yview_scroll(1, "units")
        else:
            step = -1 if event.delta > 0 else 1
            left_canvas.yview_scroll(step, "units")

    # Video Source card
    sb = _section(left, "Video Source")
    browse_btn = _btn(sb, "Browse Video…", lambda: _browse_video(), primary=True)
    browse_btn.pack(fill="x", pady=(0, 6))
    demo_btn = _btn(sb, "Use Demo Video", lambda: _use_demo())
    demo_btn.pack(fill="x")
    ttk.Label(sb, textvariable=source_label_var, style="Mut.TLabel",
              wraplength=240, justify="left").pack(anchor="w", pady=(8, 0))

    # Analysis Settings card
    stb = _section(left, "Analysis Settings")
    _entry_group(stb, "Blur Kernel",           blur_var,
                 "Positive odd integer (e.g. 5)")
    _entry_group(stb, "Beam Length (mm)",       beam_var)
    _entry_group(stb, "Threshold Multiplier",   threshold_var, "e.g. 0.18")
    _entry_group(stb, "Black Threshold",        black_thr_var,
                 "0-255 intensity cutoff")
    _entry_group(stb, "White Threshold",        white_thr_var,
                 "0-255 intensity cutoff")
    _entry_group(stb, "Red Threshold",          red_thr_var,
                 "0-255 red dominance margin")
    _entry_group(stb, "Allowed Deviation (%)",  deviation_var,
                 "Percent change before alert")
    _entry_group(stb, "ROI  (x1,y1,x2,y2)",   roi_var,
                 "Optional — leave blank for auto")
    _entry_group(stb, "FPS Override",           fps_override_var,
                 "Leave blank to use video FPS")
    update_btn = _btn(stb, "Update Analysis", lambda: _run_analysis())
    update_btn.pack(fill="x", pady=(10, 0))
    update_btn.state(["disabled"])
    detect_change_btn = _btn(stb, "Detect Visual Changes", lambda: _detect_visual_changes())
    detect_change_btn.pack(fill="x", pady=(6, 0))
    detect_change_btn.state(["disabled"])

    # Playback card
    pb = _section(left, "Playback")
    play_pause_btn = _btn(pb, "Play", lambda: _toggle_play())
    play_pause_btn.pack(fill="x", pady=(0, 6))
    play_pause_btn.state(["disabled"])
    jump_disturbance_btn = _btn(pb, "Jump to Beam Signal", lambda: _jump_to_disturbance())
    jump_disturbance_btn.pack(fill="x", pady=(0, 6))
    jump_disturbance_btn.state(["disabled"])
    jump_btn = _btn(pb, "Jump to Key Movement", lambda: _jump_to_key())
    jump_btn.pack(fill="x", pady=(0, 8))
    jump_btn.state(["disabled"])
    jump_change_btn = _btn(pb, "Jump to Detected Change", lambda: _jump_to_change())
    jump_change_btn.pack(fill="x", pady=(0, 8))
    jump_change_btn.state(["disabled"])

    spd_row = ttk.Frame(pb, style="Card.TFrame")
    spd_row.pack(fill="x", pady=(0, 4))
    ttk.Label(spd_row, text="Speed:", style="Fld.TLabel").pack(side="left", padx=(0, 6))
    for _spd in ("0.5×", "1×", "2×", "4×"):
        ttk.Radiobutton(spd_row, text=_spd, variable=speed_var, value=_spd,
                        style="Card.TRadiobutton").pack(side="left", padx=2)
    ttk.Label(pb, textvariable=frame_info_var, style="Mut.TLabel",
              anchor="w").pack(fill="x", pady=(4, 0))

    # ═══════════════════════════════════════════════════════════════════════
    # RIGHT PANEL
    # ═══════════════════════════════════════════════════════════════════════
    right = ttk.Frame(content, style="TFrame")
    right.pack(side="left", fill="both", expand=True, padx=10, pady=10)
    right.rowconfigure(1, weight=1)
    right.columnconfigure(0, weight=1)

    # Mode selector bar
    mode_bar = ttk.Frame(right, style="TFrame")
    mode_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    ttk.Label(mode_bar, text="Preview Mode:", style="BG.TLabel",
              font=("Arial", 10, "bold")).pack(side="left", padx=(0, 10))
    for _mode in ("Processed", "Original", "Side by Side", "Signal Plot", "BW Log"):
        ttk.Radiobutton(mode_bar, text=_mode, variable=preview_mode_var,
                        value=_mode, style="TRadiobutton").pack(side="left", padx=4)

    # Preview card
    pv_ring = ttk.Frame(right, style="Bdg.TFrame", padding=1)
    pv_ring.grid(row=1, column=0, sticky="nsew")
    pv_card = ttk.Frame(pv_ring, style="Card.TFrame")
    pv_card.pack(fill="both", expand=True)
    pv_card.rowconfigure(1, weight=1)
    pv_card.columnconfigure(0, weight=1)
    pv_card.columnconfigure(1, weight=1)

    ttk.Label(pv_card, textvariable=res_label_var,
              style="Res.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")

    # Single pane (Processed / Original)
    single_pane = ttk.Frame(pv_card, style="Card.TFrame")
    single_pane.grid(row=1, column=0, columnspan=2, sticky="nsew")
    single_pane.rowconfigure(0, weight=1)
    single_pane.columnconfigure(0, weight=1)
    preview_canvas = tk.Canvas(single_pane, bg=DARK_BG, highlightthickness=0)
    preview_canvas.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

    def _draw_preview_placeholder():
        preview_canvas.update_idletasks()
        cw = preview_canvas.winfo_width()
        ch = preview_canvas.winfo_height()
        if cw > 20 and ch > 20:
            preview_canvas.delete("placeholder")
            preview_canvas.create_text(
                cw // 2, ch // 2,
                text="Load a video or click  Use Demo Video  to begin.",
                fill=MUTED, font=("Arial", 13), anchor="center",
                tags="placeholder")

    root.after(300, _draw_preview_placeholder)

    # Side-by-side pane
    sbs_pane = ttk.Frame(pv_card, style="Card.TFrame")
    sbs_pane.grid(row=1, column=0, columnspan=2, sticky="nsew")
    sbs_pane.rowconfigure(1, weight=1)
    sbs_pane.columnconfigure(0, weight=1)
    sbs_pane.columnconfigure(1, weight=1)
    ttk.Label(sbs_pane, text="Original",
              style="Mut.TLabel").grid(row=0, column=0, pady=(6, 0))
    ttk.Label(sbs_pane, text="Processed",
              style="Mut.TLabel").grid(row=0, column=1, pady=(6, 0))
    orig_label = ttk.Label(sbs_pane, background=DARK_BG)
    orig_label.grid(row=1, column=0, sticky="nsew", padx=(8, 4), pady=(2, 8))
    proc_label = ttk.Label(sbs_pane, background=DARK_BG)
    proc_label.grid(row=1, column=1, sticky="nsew", padx=(4, 8), pady=(2, 8))
    sbs_pane.grid_remove()

    # Signal plot pane
    sig_pane = ttk.Frame(pv_card, style="Card.TFrame")
    sig_pane.grid(row=1, column=0, columnspan=2, sticky="nsew")
    sig_pane.rowconfigure(0, weight=1)
    sig_pane.columnconfigure(0, weight=1)
    signal_plot_canvas = tk.Canvas(sig_pane, bg=DARK_BG, highlightthickness=0)
    signal_plot_canvas.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
    sig_pane.grid_remove()

    # Black/white/red change log pane
    bw_log_pane = ttk.Frame(pv_card, style="Card.TFrame")
    bw_log_pane.grid(row=1, column=0, columnspan=2, sticky="nsew")
    bw_log_pane.rowconfigure(0, weight=1)
    bw_log_pane.columnconfigure(0, weight=1)
    bw_log_text = tk.Text(
        bw_log_pane,
        bg="#111315",
        fg="#f1f3f4",
        insertbackground="#f1f3f4",
        relief="flat",
        wrap="none",
        font=("Courier", 11),
        padx=10,
        pady=10,
    )
    bw_log_scroll_y = ttk.Scrollbar(bw_log_pane, orient="vertical",
                                    command=bw_log_text.yview)
    bw_log_scroll_x = ttk.Scrollbar(bw_log_pane, orient="horizontal",
                                    command=bw_log_text.xview)
    bw_log_text.configure(yscrollcommand=bw_log_scroll_y.set,
                          xscrollcommand=bw_log_scroll_x.set)
    bw_log_text.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=(8, 0))
    bw_log_scroll_y.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=(8, 0))
    bw_log_scroll_x.grid(row=1, column=0, sticky="ew", padx=(8, 0), pady=(0, 8))
    bw_log_pane.grid_remove()

    def _refresh_current_preview():
        preview_refresh_id[0] = None
        try:
            root.update_idletasks()
            mode = preview_mode_var.get()
            target = _preview_render_target(mode)
            if target == "signal":
                _render_signal_plot_preview()
            elif target == "bw":
                _render_bw_log_preview()
            elif analysis_data["frames"]:
                _update_preview(current_frame_var.get())
        except Exception:
            pass

    def _schedule_preview_refresh(delay: int = 0):
        if preview_refresh_id[0] is not None:
            root.after_cancel(preview_refresh_id[0])
        preview_refresh_id[0] = root.after(delay, _refresh_current_preview)

    def _on_pv_resize(event):
        if resize_after_id[0]:
            root.after_cancel(resize_after_id[0])
        resize_after_id[0] = root.after(75, lambda: _schedule_preview_refresh(0))

    pv_card.bind("<Configure>", _on_pv_resize)

    # Slider row
    sf = ttk.Frame(right, style="TFrame")
    sf.grid(row=2, column=0, sticky="ew", pady=(6, 2))
    sf.columnconfigure(0, weight=1)
    slider = ttk.Scale(sf, from_=0, to=100, orient="horizontal",
                       command=lambda v: _on_slider(v))
    slider.state(["disabled"])
    slider.grid(row=0, column=0, sticky="ew")
    ttk.Label(sf, textvariable=frame_info_var,
              style="Dim.TLabel").grid(row=1, column=0, sticky="e")

    # Debug strip
    dbg = ttk.Frame(right, style="TFrame", padding=(8, 3))
    dbg.grid(row=3, column=0, sticky="ew")
    ttk.Label(dbg, textvariable=debug_var, style="Dim.TLabel",
              font=("Courier", 9), anchor="w").pack(fill="x")

    # ── ROI interaction ──────────────────────────────────────────────────────
    roi_state = {
        "drag_mode": None,
        "drag_sx": 0, "drag_sy": 0,
        "roi_start": (0, 0, 0, 0),
        "scale":    1.0,
        "offset_x": 0,
        "offset_y": 0,
    }
    _HANDLE = 6

    def _v2c(vx, vy):
        return (vx * roi_state["scale"] + roi_state["offset_x"],
                vy * roi_state["scale"] + roi_state["offset_y"])

    def _c2v(cx, cy):
        s = roi_state["scale"] or 1.0
        return ((cx - roi_state["offset_x"]) / s,
                (cy - roi_state["offset_y"]) / s)

    def _draw_roi_handles(beam_roi):
        preview_canvas.delete("roi")
        if not beam_roi or not any(beam_roi):
            return
        x1, y1, x2, y2 = beam_roi
        cx1, cy1 = _v2c(x1, y1)
        cx2, cy2 = _v2c(x2, y2)
        preview_canvas.create_rectangle(cx1, cy1, cx2, cy2,
                                        outline="#00ffff", width=2, tags="roi")
        hs = _HANDLE
        for name, hx, hy in [
            ("nw", cx1, cy1), ("n", (cx1+cx2)/2, cy1), ("ne", cx2, cy1),
            ("w", cx1, (cy1+cy2)/2), ("e", cx2, (cy1+cy2)/2),
            ("sw", cx1, cy2), ("s", (cx1+cx2)/2, cy2), ("se", cx2, cy2),
        ]:
            preview_canvas.create_rectangle(
                hx-hs, hy-hs, hx+hs, hy+hs,
                fill="#00ffff", outline=CARD,
                tags=("roi", f"h_{name}"))

    def _hit_roi(cx, cy):
        roi = analysis_data["beam_roi"]
        if not roi or not any(roi):
            return None
        x1, y1, x2, y2 = roi
        dx1, dy1 = _v2c(x1, y1)
        dx2, dy2 = _v2c(x2, y2)
        hs = _HANDLE + 3
        for name, hx, hy in [
            ("nw", dx1, dy1), ("n", (dx1+dx2)/2, dy1), ("ne", dx2, dy1),
            ("w", dx1, (dy1+dy2)/2), ("e", dx2, (dy1+dy2)/2),
            ("sw", dx1, dy2), ("s", (dx1+dx2)/2, dy2), ("se", dx2, dy2),
        ]:
            if abs(cx - hx) <= hs and abs(cy - hy) <= hs:
                return f"resize_{name}"
        if dx1 + 5 < cx < dx2 - 5 and dy1 + 5 < cy < dy2 - 5:
            return "move"
        return None

    _CURSOR_MAP = {
        "resize_nw": "top_left_corner", "resize_ne": "top_right_corner",
        "resize_sw": "bottom_left_corner", "resize_se": "bottom_right_corner",
        "resize_n": "top_side", "resize_s": "bottom_side",
        "resize_w": "left_side", "resize_e": "right_side",
        "move": "fleur",
    }

    def _canvas_press(event):
        if not analysis_data["frames"]:
            return
        hit = _hit_roi(event.x, event.y)
        roi_state["drag_mode"] = hit if hit is not None else "draw"
        roi_state["drag_sx"]   = event.x
        roi_state["drag_sy"]   = event.y
        roi_state["roi_start"] = analysis_data["beam_roi"]

    def _canvas_drag(event):
        mode = roi_state["drag_mode"]
        if not mode:
            return
        vw = analysis_data["video_width"]
        vh = analysis_data["video_height"]
        if mode == "draw":
            ax, ay = _c2v(roi_state["drag_sx"], roi_state["drag_sy"])
            bx, by = _c2v(event.x, event.y)
            new_roi = (max(0, int(min(ax, bx))),
                       max(0, int(min(ay, by))),
                       min(vw or 9999, int(max(ax, bx))),
                       min(vh or 9999, int(max(ay, by))))
            analysis_data["beam_roi"] = new_roi
            roi_var.set(",".join(map(str, new_roi)))
            _draw_roi_handles(new_roi)
            return
        x1, y1, x2, y2 = roi_state["roi_start"]
        s   = roi_state["scale"] or 1.0
        dvx = (event.x - roi_state["drag_sx"]) / s
        dvy = (event.y - roi_state["drag_sy"]) / s
        nx1, ny1, nx2, ny2 = x1, y1, x2, y2
        if mode == "move":
            nx1 = int(x1 + dvx); ny1 = int(y1 + dvy)
            nx2 = int(x2 + dvx); ny2 = int(y2 + dvy)
            if nx1 < 0:  nx2 -= nx1; nx1 = 0
            if ny1 < 0:  ny2 -= ny1; ny1 = 0
            if nx2 > vw: nx1 -= nx2 - vw; nx2 = vw
            if ny2 > vh: ny1 -= ny2 - vh; ny2 = vh
        else:
            if "w" in mode: nx1 = max(0,  int(x1 + dvx))
            if "e" in mode: nx2 = min(vw, int(x2 + dvx))
            if "n" in mode: ny1 = max(0,  int(y1 + dvy))
            if "s" in mode: ny2 = min(vh, int(y2 + dvy))
            if nx2 - nx1 < 10: nx2 = nx1 + 10
            if ny2 - ny1 < 10: ny2 = ny1 + 10
        new_roi = (nx1, ny1, nx2, ny2)
        analysis_data["beam_roi"] = new_roi
        roi_var.set(",".join(map(str, new_roi)))
        _draw_roi_handles(new_roi)

    def _canvas_release(event):
        mode = roi_state["drag_mode"]
        roi_state["drag_mode"] = None
        preview_canvas.config(cursor="crosshair")
        if mode and analysis_data["frames"]:
            if mode == "draw":
                x1, y1, x2, y2 = analysis_data["beam_roi"]
                if abs(x2 - x1) < 10 or abs(y2 - y1) < 10:
                    analysis_data["beam_roi"] = roi_state["roi_start"]
                    _draw_roi_handles(roi_state["roi_start"])
                    return
            _reanalyze_with_roi()

    def _canvas_hover(event):
        if roi_state["drag_mode"]:
            return
        if not analysis_data["frames"]:
            preview_canvas.config(cursor="crosshair")
            return
        hit = _hit_roi(event.x, event.y)
        preview_canvas.config(cursor=_CURSOR_MAP.get(hit, "crosshair"))

    preview_canvas.bind("<Button-1>",        _canvas_press)
    preview_canvas.bind("<B1-Motion>",       _canvas_drag)
    preview_canvas.bind("<ButtonRelease-1>", _canvas_release)
    preview_canvas.bind("<Motion>",          _canvas_hover)

    # ═══════════════════════════════════════════════════════════════════════
    # LOGIC
    # ═══════════════════════════════════════════════════════════════════════

    def _update_ui():
        s = app_state["state"]
        analyzing      = s == "analyzing"
        has_video      = s in ("video_loaded", "analysis_complete",
                                "playing", "paused", "error")
        analysis_done  = s in ("analysis_complete", "playing", "paused")
        can_source     = not analyzing
        is_sig_mode    = preview_mode_var.get() == "Signal Plot"
        is_log_mode    = preview_mode_var.get() == "BW Log"

        _set_btn_state(browse_btn,      "normal" if can_source    else "disabled")
        _set_btn_state(demo_btn,        "normal" if can_source    else "disabled")
        _set_btn_state(update_btn,      "normal" if has_video and not analyzing else "disabled")
        _set_btn_state(detect_change_btn, "normal" if analysis_done and not analyzing else "disabled")
        # Playback controls are irrelevant in Signal Plot mode
        video_ok = analysis_done and not is_sig_mode and not is_log_mode
        _set_btn_state(play_pause_btn,  "normal" if video_ok else "disabled")
        _set_btn_state(jump_disturbance_btn, "normal" if video_ok else "disabled")
        _set_btn_state(jump_btn,        "normal" if video_ok else "disabled")
        has_changes = video_ok and bool(analysis_data.get("bw_events"))
        _set_btn_state(jump_change_btn, "normal" if has_changes else "disabled")
        slider.state(["!disabled"] if video_ok else ["disabled"])
        sig_ready   = analysis_done and bool(analysis_data.get("signal_image_path"))
        frame_ready = analysis_done and not is_sig_mode and \
                      analysis_data.get("current_proc_frame") is not None
        _set_btn_state(export_btn,       "normal" if sig_ready   else "disabled")
        _set_btn_state(export_frame_btn, "normal" if frame_ready else "disabled")
        has_bw_log = analysis_done and bool(analysis_data.get("bw_change_log"))
        _set_btn_state(export_bw_log_btn, "normal" if has_bw_log else "disabled")

        play_pause_btn.config(text="Pause" if app_state["is_playing"] else "Play")

        dot_color = {
            "analyzing":        WARN,
            "analysis_complete": SUCCESS,
            "error":            ERR,
        }.get(s, MUTED)
        status_dot.configure(foreground=dot_color)

    def _set_btn_state(btn, state):
        try:
            btn.config(state=state)
        except tk.TclError:
            pass

    def _set_state(new_state):
        app_state["state"] = new_state
        _update_ui()

    def _parse_inputs():
        blur_raw = blur_var.get().strip()
        if not blur_raw.lstrip("-").isdigit() or int(blur_raw) < 1:
            raise ValueError("Blur Kernel must be a positive integer (e.g. 5).")
        blur_k = int(blur_raw)
        if blur_k % 2 == 0:
            blur_k += 1

        try:
            beam_l = float(beam_var.get())
            if beam_l <= 0:
                raise ValueError()
        except ValueError:
            raise ValueError("Beam Length must be a positive number (e.g. 10.0).")

        try:
            thr = float(threshold_var.get())
            if thr <= 0:
                raise ValueError()
        except ValueError:
            raise ValueError("Threshold Multiplier must be a positive number (e.g. 0.18).")

        roi = None
        raw_roi = roi_var.get().strip()
        if raw_roi:
            parts = raw_roi.split(",")
            if len(parts) != 4:
                raise ValueError("ROI must be exactly 4 integers: x1,y1,x2,y2.")
            try:
                roi = tuple(int(p.strip()) for p in parts)
            except ValueError:
                raise ValueError("ROI values must all be integers: x1,y1,x2,y2.")

        try:
            black_thr = int(black_thr_var.get().strip())
            if not 0 <= black_thr <= 255:
                raise ValueError()
        except ValueError:
            raise ValueError("Black Threshold must be an integer from 0 to 255.")

        try:
            white_thr = int(white_thr_var.get().strip())
            if not 0 <= white_thr <= 255:
                raise ValueError()
        except ValueError:
            raise ValueError("White Threshold must be an integer from 0 to 255.")
        if white_thr <= black_thr:
            raise ValueError("White Threshold must be greater than Black Threshold.")

        try:
            red_thr = int(red_thr_var.get().strip())
            if not 0 <= red_thr <= 255:
                raise ValueError()
        except ValueError:
            raise ValueError("Red Threshold must be an integer from 0 to 255.")

        try:
            deviation = float(deviation_var.get().strip())
            if deviation < 0:
                raise ValueError()
        except ValueError:
            raise ValueError("Allowed Deviation must be zero or a positive percent.")

        return blur_k, beam_l, thr, roi, black_thr, white_thr, red_thr, deviation

    def _run_analysis(use_demo: bool = False):
        if app_state["state"] == "analyzing":
            status_var.set("Analysis already running — please wait.")
            return
        try:
            (blur_k, beam_l, thr, roi, black_thr, white_thr, red_thr,
             deviation) = _parse_inputs()
        except ValueError as exc:
            status_var.set(f"Invalid input: {exc}")
            messagebox.showerror("Invalid input", str(exc))
            return

        _stop_play()
        task_id[0] += 1
        my_id = task_id[0]
        _set_state("analyzing")
        status_var.set("Analyzing video…")

        def _worker():
            try:
                if use_demo:
                    result = run_analysis(
                        SYNTHETIC_DEMO_VIDEO,
                        blur_kernel=blur_k, beam_length_mm=beam_l,
                        threshold_multiplier=thr, roi=roi, use_demo=True,
                        save_plot=False,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                else:
                    path = video_var.get().strip()
                    result = run_analysis(
                        Path(path), blur_kernel=blur_k,
                        beam_length_mm=beam_l, threshold_multiplier=thr,
                        roi=roi, use_demo=False, save_plot=False,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                if result["frames"]:
                    h, w = result["frames"][0].shape[:2]
                    result["video_width"]  = w
                    result["video_height"] = h
                _sig_path = Path(tempfile.gettempdir()) / "beam_analysis_signal.png"
                try:
                    plot_signal(result["signal"], result["threshold"], _sig_path,
                                fps=float(result.get("fps", 30.0)),
                                start_idx=int(result.get("start_idx", 0)),
                                end_idx=int(result.get("end_idx", 0)),
                                bw_events=result.get("bw_events"))
                    result["signal_image_path"] = str(_sig_path) if _sig_path.exists() else None
                except Exception:
                    result["signal_image_path"] = None
                if task_id[0] == my_id:
                    root.after(0, lambda: _on_done(result))
            except Exception as exc:
                if task_id[0] == my_id:
                    root.after(0, lambda m=str(exc): _on_error(m))

        threading.Thread(target=_worker, daemon=True).start()

    def _refresh_bw_change_log():
        analysis_data["bw_change_log"] = build_bw_change_log(
            analysis_data.get("bw_metrics"),
            float(analysis_data.get("bw_allowed_deviation_pct", 0.0)),
            float(analysis_data.get("fps", 30.0)),
        )

    def _reanalyze_with_roi():
        """Re-run signal extraction on the already-loaded frames using the current ROI.
        Skips video I/O entirely — only the math is repeated, so it is fast."""
        if app_state["state"] == "analyzing":
            return  # already running; let it finish before next ROI update
        frames = analysis_data["frames"]
        if not frames:
            return
        # Read current numeric settings; fall back to defaults on bad input.
        try:
            (blur_k, beam_l, thr_mult, _, black_thr, white_thr, red_thr,
             deviation) = _parse_inputs()
        except ValueError:
            blur_k, beam_l, thr_mult = 5, 10.0, 0.18
            black_thr, white_thr, red_thr, deviation = 60, 200, 40, 3.0

        current_roi = analysis_data["beam_roi"]
        _stop_play()
        task_id[0] += 1
        my_id = task_id[0]
        _set_state("analyzing")
        status_var.set("Updating detection for new ROI…")

        def _worker():
            try:
                if isinstance(frames, VideoFrameReader):
                    # Stream the video — no full frame buffer in RAM
                    r = _analyze_video_one_pass(
                        frames.video_path, roi=current_roi,
                        blur_kernel=blur_k, threshold_multiplier=thr_mult,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                    sig      = r["signal"]
                    start    = r["start_idx"]
                    end      = r["end_idx"]
                    baseline = r["baseline"]
                    threshold = r["threshold"]
                    beam_roi  = r["beam_roi"]
                    bw_result = {k: r[k] for k in (
                        "bw_metrics", "bw_events", "bw_baseline",
                        "bw_allowed_deviation_pct",
                    )}
                else:
                    sig, start, end, baseline, threshold, beam_roi = extract_signal_from_frames(
                        frames, roi=current_roi, blur_kernel=blur_k,
                        threshold_multiplier=thr_mult,
                    )
                    bw_result = analyze_bw_composition(
                        frames, beam_roi,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                _sig_path = Path(tempfile.gettempdir()) / "beam_analysis_signal.png"
                try:
                    plot_signal(sig, threshold, _sig_path,
                                fps=float(analysis_data.get("fps", 30.0)),
                                start_idx=int(start), end_idx=int(end),
                                bw_events=bw_result.get("bw_events"))
                    _plot_path = str(_sig_path) if _sig_path.exists() else None
                except Exception:
                    _plot_path = None
                partial = {
                    "signal":            sig,
                    "start_idx":         start,
                    "end_idx":           end,
                    "baseline":          baseline,
                    "threshold":         threshold,
                    "beam_roi":          beam_roi,
                    "signal_image_path": _plot_path,
                    **bw_result,
                }
                if task_id[0] == my_id:
                    root.after(0, lambda: _on_roi_done(partial))
            except Exception as exc:
                if task_id[0] == my_id:
                    root.after(0, lambda m=str(exc): _on_error(m))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_roi_done(partial: dict):
        analysis_data.update(partial)
        change_jump_idx[0] = 0
        _refresh_bw_change_log()
        _sig_plot_cache["path"] = None  # invalidate so next render re-reads new PNG
        _fill_results(analysis_data)
        if preview_mode_var.get() == "Signal Plot":
            _render_signal_plot_preview()
        elif preview_mode_var.get() == "BW Log":
            _render_bw_log_preview()
        status_var.set("Detection updated for new ROI.")
        _set_state("analysis_complete")
        _update_preview(current_frame_var.get())

    def _on_done(result: dict):
        old_frames = analysis_data.get("frames")
        if isinstance(old_frames, VideoFrameReader):
            old_frames.release()
        analysis_data.update(result)
        change_jump_idx[0] = 0
        _refresh_bw_change_log()
        _sig_plot_cache["path"] = None  # invalidate so Signal Plot mode re-reads new PNG
        frames = result["frames"]
        n = len(frames)
        if n:
            slider.config(from_=0, to=max(0, n - 1))
            current_frame_var.set(0)
            _update_preview(0)

        _fill_results(result)
        if preview_mode_var.get() == "Signal Plot":
            _render_signal_plot_preview()
        elif preview_mode_var.get() == "BW Log":
            _render_bw_log_preview()

        vw  = result.get("video_width", 0)
        vh  = result.get("video_height", 0)
        fps = result.get("fps", 0.0)
        if vw and vh:
            duration_s = n / fps if fps > 0 else 0.0
            res_label_var.set(
                f"{vw} × {vh} px  |  {fps:.1f} fps  |  {n} frames"
                f"  |  {duration_s:.1f} s  |  streaming (low RAM)"
            )

        src = app_state.get("video_source", "")
        if src == "demo":
            source_label_var.set("Source: Demo video")
        else:
            name = app_state.get("video_name", "")
            source_label_var.set(f"Source: {name}" if name else "Source: file")

        status_var.set("Analysis complete.")
        _set_state("analysis_complete")

    def _detect_visual_changes():
        if app_state["state"] == "analyzing":
            status_var.set("Analysis already running — please wait.")
            return
        frames = analysis_data["frames"]
        if not frames:
            messagebox.showerror("Unavailable", "Load and analyze a video first.")
            return
        try:
            _, _, _, _, black_thr, white_thr, red_thr, deviation = _parse_inputs()
        except ValueError as exc:
            status_var.set(f"Invalid input: {exc}")
            messagebox.showerror("Invalid input", str(exc))
            return

        _stop_play()
        task_id[0] += 1
        my_id = task_id[0]
        _set_state("analyzing")
        status_var.set("Detecting ROI black/white/red changes…")
        roi = analysis_data["beam_roi"]

        def _worker():
            try:
                if isinstance(frames, VideoFrameReader):
                    r = _analyze_video_one_pass(
                        frames.video_path, roi=roi,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                    partial = {k: r[k] for k in (
                        "bw_metrics", "bw_events", "bw_baseline",
                        "bw_allowed_deviation_pct",
                    )}
                else:
                    partial = analyze_bw_composition(
                        frames, roi,
                        black_threshold=black_thr, white_threshold=white_thr,
                        allowed_deviation_pct=deviation,
                        red_threshold=red_thr,
                    )
                if task_id[0] == my_id:
                    root.after(0, lambda: _on_change_detection_done(partial))
            except Exception as exc:
                if task_id[0] == my_id:
                    root.after(0, lambda m=str(exc): _on_error(m))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_change_detection_done(partial: dict):
        analysis_data.update(partial)
        change_jump_idx[0] = 0
        _refresh_bw_change_log()
        _fill_results(analysis_data)
        _set_state("analysis_complete")
        events = analysis_data.get("bw_events", [])
        if events:
            first = events[0]["jump_frame"]
            _set_slider(first)
            _update_preview(first)
            allowed = analysis_data.get("bw_allowed_deviation_pct", 0.0)
            status_var.set(
                f"Detected {len(events)} ROI visual change alert(s) above {allowed:.2f}%."
            )
        else:
            allowed = analysis_data.get("bw_allowed_deviation_pct", 0.0)
            status_var.set(
                f"No ROI visual changes were above the {allowed:.2f}% allowed deviation."
            )

    def _on_error(msg: str):
        status_var.set(f"Analysis failed: {msg}")
        _set_state("error")
        messagebox.showerror("Analysis failed", msg)

    def _fill_results(result: dict):
        detected_fps = result["fps"]
        try:
            ov = fps_override_var.get().strip()
            effective_fps = float(ov) if ov else detected_fps
            if effective_fps <= 0:
                effective_fps = detected_fps
        except ValueError:
            effective_fps = detected_fps
        stats = compute_velocity(
            result["start_idx"], result["end_idx"],
            fps=effective_fps, beam_length_mm=float(beam_var.get()),
        )
        src = app_state.get("video_source", "")
        vname = ("Demo video" if src == "demo"
                 else (Path(video_var.get()).name if video_var.get() else "—"))
        result_vars["video"].set(vname)
        result_vars["roi"].set(str(result["beam_roi"]))
        result_vars["baseline"].set(f"{result['baseline']:.2f}")
        result_vars["threshold"].set(f"{result['threshold']:.4f}")
        fps_text = f"{detected_fps:.2f}"
        if effective_fps != detected_fps:
            fps_text += f"  (override: {effective_fps:.2f})"
        result_vars["fps"].set(fps_text)
        result_vars["start_frame"].set(str(result["start_idx"]))
        result_vars["end_frame"].set(str(result["end_idx"]))
        result_vars["duration"].set(
            f"{stats['duration_frames']} frames  ({stats['duration_seconds']:.3f} s)"
        )
        result_vars["velocity"].set(f"{stats['velocity_mm_per_s']:.3f} mm/s")
        events = result.get("bw_events", [])
        bw_base = result.get("bw_baseline",
                             {"black_pct": 0.0, "white_pct": 0.0, "red_pct": 0.0,
                              "red_lum_pct": 0.0})
        allowed_dev = float(result.get("bw_allowed_deviation_pct", 0.0))
        result_vars["bw_alerts"].set(
            f"{len(events)} alert(s) > {allowed_dev:.2f}%  "
            f"base B {bw_base['black_pct']:.1f}% / W {bw_base['white_pct']:.1f}%"
            f" / R {bw_base.get('red_pct', 0.0):.1f}%"
            f" (red lum {bw_base.get('red_lum_pct', 0.0):.1f}%)"
        )
        result_vars["bw_details"].set(format_bw_event_details(events, detected_fps))
        _update_ui()

    def _browse_video():
        path = filedialog.askopenfilename(
            title="Select video file",
            filetypes=[("Video files", "*.mp4 *.mov *.avi *.mkv"), ("All files", "*.*")],
        )
        if not path:
            return
        video_var.set(path)
        app_state["video_source"] = "file"
        app_state["video_name"]   = Path(path).name
        source_label_var.set(f"Source: {Path(path).name}")
        _set_state("video_loaded")
        status_var.set(f"Loaded: {Path(path).name}")
        _run_analysis(use_demo=False)

    def _use_demo():
        demo_path = Path(__file__).parent / DEFAULT_VIDEO
        if demo_path.exists():
            video_var.set(str(demo_path))
            app_state["video_source"] = "demo"
            app_state["video_name"]   = demo_path.name
            source_label_var.set(f"Source: Demo video ({demo_path.name})")
            _set_state("video_loaded")
            status_var.set(f"Loading demo video: {demo_path.name}")
            _run_analysis(use_demo=False)
            return

        video_var.set("")
        app_state["video_source"] = "demo"
        app_state["video_name"]   = "Synthetic demo"
        source_label_var.set("Source: Synthetic demo")
        _set_state("video_loaded")
        status_var.set("Demo video missing; loading synthetic fallback…")
        _run_analysis(use_demo=True)

    # ── preview rendering ────────────────────────────────────────────────────

    def _display_size(container, aspect_w, aspect_h, num_panels=1):
        """Return (w, h) scaled to fit container, preserving aspect ratio."""
        cw = container.winfo_width()
        ch = container.winfo_height()
        if cw < 20 or ch < 20 or aspect_w == 0 or aspect_h == 0:
            base = 480 // num_panels
            return base, int(base * aspect_h / max(aspect_w, 1))
        avail_w = max(1, (cw - 16) // num_panels)
        avail_h = max(1, ch - 16)
        scale   = min(avail_w / aspect_w, avail_h / aspect_h)
        return max(1, int(aspect_w * scale)), max(1, int(aspect_h * scale))

    def _to_photo(frame: Any, w: int, h: int) -> Any:
        resized = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        return ImageTk.PhotoImage(Image.fromarray(rgb))

    def _set_frame_info(frame_idx: int):
        total = len(analysis_data["frames"])
        if total <= 0:
            frame_info_var.set("")
            return
        fps = float(analysis_data.get("fps", 30.0))
        last_frame = max(0, total - 1)
        frame_idx = max(0, min(int(frame_idx), last_frame))
        current_s = frame_time_seconds(frame_idx, fps)
        total_s = video_duration_seconds(total, fps)
        frame_info_var.set(
            f"Frame {frame_idx} / {last_frame}\n"
            f"Second {current_s:.2f} / {total_s:.2f}"
        )

    def _update_debug_strip(frame_idx: int):
        sig = analysis_data["signal"]
        if not sig.size or frame_idx >= len(sig):
            debug_var.set("")
            return
        m     = float(sig[frame_idx])
        thr   = float(analysis_data["threshold"])
        s0    = analysis_data["start_idx"]
        e0    = analysis_data["end_idx"]
        state = "beam signal" if s0 <= frame_idx <= e0 else "baseline"
        roi   = analysis_data["beam_roi"]
        bl    = analysis_data["baseline"]
        bw_metrics = analysis_data.get("bw_metrics")
        bw_text = ""
        if bw_metrics is not None and len(bw_metrics) > frame_idx:
            row = bw_metrics[frame_idx]
            black_pct, white_pct = row[BW_BLACK], row[BW_WHITE]
            red_pct, red_lum_pct = row[BW_RED], row[BW_RED_LUM]
            dev_pct = row[BW_DEV]
            allowed = float(analysis_data.get("bw_allowed_deviation_pct", 0.0))
            state = "VISUAL CHANGE" if float(dev_pct) > allowed else "baseline"
            bw_text = (
                f"  black={black_pct:.1f}%  white={white_pct:.1f}%"
                f"  red={red_pct:.1f}%  red_lum={red_lum_pct:.1f}%"
                f"  bw_dev={dev_pct:.1f}%  allowed>{allowed:.1f}%"
            )
        debug_var.set(
            f"frame={frame_idx}  roi={roi}  "
            f"metric={m:.4f}  thr={thr:.4f}  baseline={bl:.1f}"
            f"{bw_text}  [{state}]"
        )

    def _update_preview(frame_idx: int):
        mode = preview_mode_var.get()
        if mode == "Signal Plot":
            _render_signal_plot_preview()
            return
        if mode == "BW Log":
            _render_bw_log_preview()
            return
        if not analysis_data["frames"]:
            return
        frame_idx = max(0, min(frame_idx, len(analysis_data["frames"]) - 1))
        current_frame_var.set(frame_idx)
        _set_frame_info(frame_idx)

        raw = analysis_data["frames"][frame_idx]
        vh, vw = raw.shape[:2]

        # Only annotate when the processed overlay will actually be displayed.
        # Skipping in Original mode removes one frame-copy + alpha-blend per tick.
        if mode in ("Processed", "Side by Side"):
            proc = annotate_preview_frame(
                raw, frame_idx,
                analysis_data["signal"], analysis_data["threshold"],
                analysis_data["start_idx"], analysis_data["end_idx"],
                analysis_data["beam_roi"],
                analysis_data.get("bw_metrics"),
                float(analysis_data.get("bw_allowed_deviation_pct", 0.0)),
            )
            analysis_data["current_proc_frame"] = proc
        else:
            proc = None  # Original mode — raw is shown directly

        sig_pane.grid_remove()
        bw_log_pane.grid_remove()
        if mode == "Side by Side":
            single_pane.grid_remove()
            sbs_pane.grid()
            pw, ph = _display_size(sbs_pane, vw, vh, num_panels=2)
            op = _to_photo(raw,  pw, ph)
            pp = _to_photo(proc, pw, ph)
            orig_label.configure(image=op); orig_label.image = op
            proc_label.configure(image=pp); proc_label.image = pp
        else:
            sbs_pane.grid_remove()
            single_pane.grid()
            # Fit video into canvas with letterboxing; store mapping for ROI interaction
            cw    = max(preview_canvas.winfo_width(),  100)
            ch    = max(preview_canvas.winfo_height(),  60)
            scale = min((cw - 16) / vw, (ch - 16) / vh)
            dw    = max(1, int(vw * scale))
            dh    = max(1, int(vh * scale))
            off_x = (cw - dw) // 2
            off_y = (ch - dh) // 2
            # Update roi_state so _v2c / _c2v map correctly
            roi_state["scale"]    = scale
            roi_state["offset_x"] = off_x
            roi_state["offset_y"] = off_y
            frame_to_show = raw if mode == "Original" else proc
            photo = _to_photo(frame_to_show, dw, dh)
            preview_canvas.delete("all")
            preview_canvas.create_image(off_x, off_y, anchor="nw",
                                        image=photo, tags="frame")
            preview_canvas._photo = photo  # keep reference — prevents GC
            _draw_roi_handles(analysis_data["beam_roi"])

        _update_debug_strip(frame_idx)

    def _set_slider(v):
        """Set slider value without triggering _on_slider."""
        _slider_prog[0] = True
        slider.set(float(v))
        _slider_prog[0] = False

    def _on_slider(value):
        if _slider_prog[0] or not analysis_data["frames"]:
            return
        idx = int(float(value))
        _set_frame_info(idx)
        if slider_after_id[0]:
            root.after_cancel(slider_after_id[0])
        slider_after_id[0] = root.after(30, lambda: _update_preview(idx))

    def _on_mode_change():
        _update_ui()  # refresh button states for new mode
        mode = preview_mode_var.get()
        if mode == "Signal Plot":
            single_pane.grid_remove()
            sbs_pane.grid_remove()
            bw_log_pane.grid_remove()
            sig_pane.grid()
        elif mode == "BW Log":
            single_pane.grid_remove()
            sbs_pane.grid_remove()
            sig_pane.grid_remove()
            bw_log_pane.grid()
        elif analysis_data["frames"]:
            sig_pane.grid_remove()
            bw_log_pane.grid_remove()
            if mode == "Side by Side":
                single_pane.grid_remove()
                sbs_pane.grid()
            else:
                sbs_pane.grid_remove()
                single_pane.grid()
        else:
            sig_pane.grid_remove()
            bw_log_pane.grid_remove()
            if mode == "Side by Side":
                single_pane.grid_remove()
                sbs_pane.grid()
            else:
                sbs_pane.grid_remove()
                single_pane.grid()
        root.update_idletasks()
        _schedule_preview_refresh(10)

    preview_mode_var.trace_add("write", lambda *_: _on_mode_change())

    # ── playback ─────────────────────────────────────────────────────────────

    def _stop_play():
        app_state["is_playing"] = False
        if play_after_id[0] is not None:
            root.after_cancel(play_after_id[0])
            play_after_id[0] = None
        play_pause_btn.config(text="Play")

    def _play_tick():
        if not app_state["is_playing"] or not analysis_data["frames"]:
            return
        next_idx = current_frame_var.get() + 1
        if next_idx >= len(analysis_data["frames"]):
            _stop_play()
            _set_state("analysis_complete")
            return
        _set_slider(next_idx)
        _update_preview(next_idx)
        spd_map = {"0.5×": 0.5, "1×": 1.0, "2×": 2.0, "4×": 4.0}
        speed   = spd_map.get(speed_var.get(), 1.0)
        # Cap display at 60 FPS (16 ms) — Tkinter cannot reliably render faster,
        # and high-FPS source videos (120/240 FPS) would otherwise stall the GUI.
        # Analysis accuracy uses native FPS; this only throttles the UI preview.
        delay   = max(16, int(1000 / max(analysis_data["fps"] * speed, 1)))
        play_after_id[0] = root.after(delay, _play_tick)

    def _toggle_play():
        if app_state["is_playing"]:
            _stop_play()
            _set_state("analysis_complete")
        else:
            if not analysis_data["frames"]:
                return
            app_state["is_playing"] = True
            play_pause_btn.config(text="Pause")
            _set_state("playing")
            _play_tick()

    def _jump_to_disturbance():
        if not analysis_data["frames"]:
            messagebox.showerror("Unavailable", "Run analysis first.")
            return
        try:
            frame = max(0, min(
                int(analysis_data["start_idx"]),
                len(analysis_data["frames"]) - 1,
            ))
        except Exception as exc:
            messagebox.showerror("Disturbance unavailable", str(exc))
            return
        _set_slider(frame)
        _update_preview(frame)
        status_var.set(f"Showing detected beam-signal start at frame {frame}.")

    def _jump_to_key():
        sig = analysis_data["signal"]
        if not sig.size:
            messagebox.showerror("Unavailable", "Run analysis first.")
            return
        try:
            s = max(0, int(analysis_data["start_idx"]))
            e = min(len(sig) - 1, int(analysis_data["end_idx"]))
            window = np.asarray(sig[s:e + 1], dtype=np.float32)
            if window.size == 0:
                raise ValueError("Empty disturbance window.")
            peak = int(np.argmax(window)) + s
        except Exception as exc:
            messagebox.showerror("Key movement unavailable", str(exc))
            return
        _set_slider(peak)
        _update_preview(peak)

    def _jump_to_change():
        events = analysis_data.get("bw_events", [])
        if not events:
            messagebox.showerror("Unavailable", "No visual changes were detected.")
            return
        idx = change_jump_idx[0] % len(events)
        event = events[idx]
        frame = int(event["jump_frame"])
        change_jump_idx[0] = (idx + 1) % len(events)
        _set_slider(frame)
        _update_preview(frame)
        status_var.set(
            f"Showing visual change {idx + 1} of {len(events)} at frame {frame}."
        )

    # ── black/white/red change log preview ───────────────────────────────────────

    def _render_bw_log_preview():
        single_pane.grid_remove()
        sbs_pane.grid_remove()
        sig_pane.grid_remove()
        bw_log_pane.grid()
        log_text = analysis_data.get("bw_change_log") or (
            "Run analysis to generate the black/white/red ROI change log."
        )
        bw_log_text.configure(state="normal")
        bw_log_text.delete("1.0", "end")
        bw_log_text.insert("1.0", log_text)
        bw_log_text.configure(state="disabled")

    # ── signal plot preview ──────────────────────────────────────────────────

    def _render_signal_plot_preview():
        """Render the signal trace into signal_plot_canvas (Signal Plot mode only).
        Uses the full pv_card area — same space the video preview normally occupies."""
        single_pane.grid_remove()
        sbs_pane.grid_remove()
        sig_pane.grid()
        signal_plot_canvas.delete("all")
        cw = max(signal_plot_canvas.winfo_width(),  100)
        ch = max(signal_plot_canvas.winfo_height(),  60)

        sig_path = analysis_data.get("signal_image_path")
        if not sig_path or not Path(sig_path).exists():
            signal_plot_canvas.create_text(
                cw // 2, ch // 2,
                text="Run analysis to view signal plot.",
                fill=MUTED, font=("Arial", 13), anchor="center",
            )
            return
        # Load PIL image from disk only when the path changes; reuse cached copy on resize
        if _sig_plot_cache["path"] != sig_path:
            try:
                _sig_plot_cache["pil_img"] = Image.open(sig_path).copy()
                _sig_plot_cache["path"]    = sig_path
            except Exception:
                _sig_plot_cache["pil_img"] = None
                _sig_plot_cache["path"]    = None
        pil_img = _sig_plot_cache["pil_img"]
        if pil_img is None:
            signal_plot_canvas.create_text(
                cw // 2, ch // 2,
                text="Signal plot unavailable.",
                fill=MUTED, font=("Arial", 13), anchor="center",
            )
            return
        try:
            scale = min((cw - 16) / pil_img.width, (ch - 16) / pil_img.height)
            dw    = max(1, int(pil_img.width  * scale))
            dh    = max(1, int(pil_img.height * scale))
            off_x = (cw - dw) // 2
            off_y = (ch - dh) // 2
            img   = pil_img.resize((dw, dh), Image.Resampling.BILINEAR)
            photo = ImageTk.PhotoImage(img)
            signal_plot_photo[0]          = photo
            signal_plot_canvas._sig_photo = photo
            signal_plot_canvas.create_image(off_x, off_y, anchor="nw", image=photo)
        except Exception:
            signal_plot_canvas.create_text(
                cw // 2, ch // 2,
                text="Signal plot unavailable.",
                fill=MUTED, font=("Arial", 13), anchor="center",
            )

    # ── export ───────────────────────────────────────────────────────────────

    def _export_image():
        sig_path = analysis_data.get("signal_image_path")
        if not sig_path or not Path(sig_path).exists():
            messagebox.showerror("Export failed",
                                 "No signal image available. Run analysis first.")
            return
        save_path = filedialog.asksaveasfilename(
            title="Save signal image",
            defaultextension=".png",
            initialfile="beam_signal_trace.png",
            filetypes=[("PNG image", "*.png"), ("All files", "*.*")],
        )
        if not save_path:
            return
        try:
            shutil.copy2(sig_path, save_path)
            export_status_var.set(f"Saved: {Path(save_path).name}")
            status_var.set(f"Signal image exported to {save_path}")
        except Exception as exc:
            export_status_var.set(f"Export failed.")
            messagebox.showerror("Export failed", str(exc))

    def _export_frame():
        frame = analysis_data.get("current_proc_frame")
        if frame is None:
            messagebox.showerror("Export failed", "No frame available. Run analysis first.")
            return
        fidx = current_frame_var.get()
        default_name = f"frame_{fidx:04d}_processed.png"
        save_path = filedialog.asksaveasfilename(
            title="Save processed frame",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[("PNG image", "*.png"), ("JPEG image", "*.jpg"), ("All files", "*.*")],
        )
        if not save_path:
            return
        try:
            cv2.imwrite(save_path, frame)
            export_status_var.set(f"Saved: {Path(save_path).name}")
            status_var.set(f"Frame {fidx} exported to {save_path}")
        except Exception as exc:
            export_status_var.set("Frame export failed.")
            messagebox.showerror("Export failed", str(exc))

    def _export_bw_log():
        log_text = analysis_data.get("bw_change_log", "")
        if not log_text:
            messagebox.showerror("Export failed", "No black/white/red log available. Run analysis first.")
            return
        save_path = filedialog.asksaveasfilename(
            title="Save black/white/red change log",
            defaultextension=".txt",
            initialfile="bw_change_log.txt",
            filetypes=[("Text file", "*.txt"), ("All files", "*.*")],
        )
        if not save_path:
            return
        try:
            Path(save_path).write_text(log_text, encoding="utf-8")
            export_status_var.set(f"Saved: {Path(save_path).name}")
            status_var.set(f"Black/white/red change log exported to {save_path}")
        except Exception as exc:
            export_status_var.set("BW log export failed.")
            messagebox.showerror("Export failed", str(exc))

    # ── ROI text-field → canvas sync ────────────────────────────────────────
    def _on_roi_text_changed(*_):
        raw = roi_var.get().strip()
        if not raw:
            return
        parts = raw.split(",")
        if len(parts) != 4:
            return
        try:
            new_roi = tuple(int(p.strip()) for p in parts)
        except ValueError:
            return
        analysis_data["beam_roi"] = new_roi
        if analysis_data["frames"]:
            _draw_roi_handles(new_roi)

    roi_var.trace_add("write", _on_roi_text_changed)

    # ── Auto-update when analysis settings change ────────────────────────────

    def _schedule_rerun(*_):
        """Debounce full re-analysis triggered by any signal-processing setting."""
        if settings_after_id[0] is not None:
            root.after_cancel(settings_after_id[0])
        if app_state["state"] not in (
            "video_loaded", "analysis_complete", "playing", "paused", "error"
        ):
            return
        settings_after_id[0] = root.after(800, _do_scheduled_rerun)

    def _do_scheduled_rerun():
        settings_after_id[0] = None
        _run_analysis(use_demo=not bool(video_var.get().strip()))

    def _schedule_display_refresh(*_):
        """Refresh velocity/results display for settings that don't require re-analysis."""
        if not analysis_data.get("frames"):
            return
        _fill_results(analysis_data)

    for _svar in (blur_var, threshold_var, black_thr_var, white_thr_var,
                  red_thr_var, deviation_var):
        _svar.trace_add("write", _schedule_rerun)
    for _svar in (beam_var, fps_override_var):
        _svar.trace_add("write", _schedule_display_refresh)

    # ── initialise UI state ──────────────────────────────────────────────────
    _update_ui()

    # Propagate mousewheel scrolling to all widgets inside the left sidebar
    def _bind_left_scroll(widget):
        widget.bind("<MouseWheel>", _on_left_wheel)
        widget.bind("<Button-4>",   _on_left_wheel)
        widget.bind("<Button-5>",   _on_left_wheel)
        for child in widget.winfo_children():
            _bind_left_scroll(child)

    root.after(100, lambda: _bind_left_scroll(left))

    loading_lbl.destroy()
    print("[UI] UI construction complete — entering mainloop")
    root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze beam disturbance in a video recording.")
    parser.add_argument("--video", type=str, default=str(DEFAULT_VIDEO), help="Path to the input video file.")
    parser.add_argument("--demo", action="store_true", help="Generate a synthetic demo video in the workspace first.")
    parser.add_argument("--roi", type=str, default=None, help="Optional ROI as x1,y1,x2,y2.")
    parser.add_argument("--beam-length-mm", type=float, default=10.0, help="Known beam length used for velocity estimation.")
    parser.add_argument("--blur-kernel", type=int, default=5, help="Gaussian blur kernel size used for filtering.")
    parser.add_argument("--threshold-multiplier", type=float, default=0.18, help="Threshold multiplier for detecting disturbance onset.")
    parser.add_argument("--gui", action="store_true", help="Launch the simple graphical interface.")
    args = parser.parse_args()

    gui_mode = args.gui or (len(sys.argv) == 1)
    if gui_mode:
        launch_gui()
        return

    video_path = Path(args.video)
    roi = None
    if args.roi:
        roi = tuple(map(int, args.roi.split(",")))

    _ensure_runtime_dependencies()

    if args.demo:
        signal, start_idx, end_idx, baseline, threshold, beam_roi = extract_signal_from_frames(
            generate_demo_frames(), roi=roi, blur_kernel=args.blur_kernel,
            threshold_multiplier=args.threshold_multiplier
        )
        fps = 30.0
    else:
        if not os.path.isfile(video_path):
            raise FileNotFoundError(f"Video not found: {video_path}")
        signal, start_idx, end_idx, baseline, threshold, beam_roi, fps = extract_signal(
            video_path, roi=roi, blur_kernel=args.blur_kernel,
            threshold_multiplier=args.threshold_multiplier
        )

    stats = compute_velocity(start_idx, end_idx, fps=fps, beam_length_mm=args.beam_length_mm)
    plot_signal(signal, threshold, Path("beam_signal_trace.png"), fps=fps,
                start_idx=start_idx, end_idx=end_idx)

    print("\nBeam disturbance analysis")
    print("-" * 32)
    print(f"Video: {video_path}")
    print(f"ROI used: {beam_roi}")
    print(f"Baseline intensity: {baseline:.2f}")
    print(f"Threshold: {threshold:.4f}")
    print(f"Start frame: {start_idx}")
    print(f"End frame: {end_idx}")
    print(f"Duration: {stats['duration_frames']} frames ({stats['duration_seconds']:.3f} s)")
    print(f"Estimated settling velocity: {stats['velocity_mm_per_s']:.3f} mm/s")
    print("Signal plot saved to: beam_signal_trace.png")


if __name__ == "__main__":
    main()
