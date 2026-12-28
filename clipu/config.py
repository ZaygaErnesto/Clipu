"""
ClipU Configuration and Path Management
"""
import os
import sys
import shutil
from pathlib import Path

# Base directories
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TEMP_DIR = BASE_DIR / ".temp"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

BIN_DIR = BASE_DIR / "bin"
BIN_DIR.mkdir(parents=True, exist_ok=True)

def get_ffmpeg_path() -> str:
    """
    Ensure ffmpeg.exe exists in bin/ and is available in PATH.
    Copies imageio-ffmpeg's bundled binary if needed.
    """
    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    ffmpeg_target = BIN_DIR / exe_name

    # If already copied to project bin/, return it
    if ffmpeg_target.exists():
        if str(BIN_DIR) not in os.environ.get("PATH", ""):
            os.environ["PATH"] = str(BIN_DIR) + os.pathsep + os.environ.get("PATH", "")
        return str(ffmpeg_target)

    # Check imageio_ffmpeg bundled binary
    try:
        import imageio_ffmpeg
        src_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if src_exe and os.path.exists(src_exe):
            shutil.copy2(src_exe, ffmpeg_target)
            if str(BIN_DIR) not in os.environ.get("PATH", ""):
                os.environ["PATH"] = str(BIN_DIR) + os.pathsep + os.environ.get("PATH", "")
            return str(ffmpeg_target)
    except Exception:
        pass

    # Fallback to system PATH
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg

    raise RuntimeError(
        "FFmpeg not found! Please install imageio-ffmpeg or add ffmpeg to PATH."
    )

# Pre-initialize FFmpeg on import
try:
    FFMPEG_PATH = get_ffmpeg_path()
except Exception:
    FFMPEG_PATH = ""

# Default Processing Settings
DEFAULT_CLIP_DURATION = 45  # seconds
DEFAULT_TARGET_CLIPS = 3
DEFAULT_RESOLUTION = (1080, 1920)  # 9:16 vertical
DEFAULT_BLUR_STRENGTH = 25
# x264 speed/quality trade-off. "veryfast" cuts render time roughly in half
# versus "fast" with a small size increase; override for archival renders.
DEFAULT_X264_PRESET = os.environ.get("CLIPU_X264_PRESET", "veryfast")

# Clip selection behaviour
# A minimum gap is enforced between two clips so they don't overlap.
# It is automatically widened to at least (target_duration + this buffer).
DEFAULT_MIN_GAP_BUFFER = 5.0
# Where the heatmap peak sits inside the clip window (0.0 = very start, 1.0 = very end).
# Putting the peak near the start creates a strong "hook" for short-form video.
DEFAULT_PEAK_POSITION = 0.3
# Fraction of the video to ignore at the start (intro bias) and end (outro).
DEFAULT_INTRO_CUTOFF = 0.05
DEFAULT_OUTRO_CUTOFF = 0.05

# Audio normalization (EBU R128 loudnorm target)
DEFAULT_LOUDNESS_LUFS = -14.0
