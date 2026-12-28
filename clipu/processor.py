"""
ClipU Processor: Video rendering, trimming, and 9:16 vertical re-formatting using FFmpeg.
"""
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional

from .config import get_ffmpeg_path, DEFAULT_LOUDNESS_LUFS
from .errors import JobCancelled

_LOUDNORM_JSON = re.compile(r'\{[^{}]*"input_i"[^{}]*\}', re.DOTALL)
_PROGRESS_TIME = re.compile(r"^out_time_(?:us|ms)=(-?\d+)$")


def parse_loudnorm_stats(stderr: str) -> Optional[Dict[str, str]]:
    """Extract the JSON block printed by ``loudnorm`` first pass, if usable."""
    match = _LOUDNORM_JSON.search(stderr or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not data.get("input_i") or data["input_i"] in {"-inf", "inf", "nan"}:
        return None
    return data


def build_blur_filter(width: int, height: int, blur_strength: int = 25) -> str:
    """
    Build the blur-canvas filter chain.

    The background is blurred at quarter resolution and then upscaled. A full
    ``boxblur`` on a 1080x1920 canvas costs ~16 s per 10 s clip on a laptop CPU;
    blurring 270x480 instead costs ~1.4 s and looks the same after scaling.
    """
    bw = max(64, width // 4)
    bh = max(64, height // 4)
    radius = max(3, int(round(blur_strength / 4)))
    return (
        f"[0:v]scale={bw}:{bh}:force_original_aspect_ratio=increase,"
        f"crop={bw}:{bh},boxblur={radius}:2,scale={width}:{height}[bg];"
        f"[0:v]scale={width}:-2[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )


class VideoProcessor:
    def __init__(self, ffmpeg_path: Optional[str] = None, loudness_lufs: float = DEFAULT_LOUDNESS_LUFS):
        self.ffmpeg_path = ffmpeg_path or get_ffmpeg_path()
        self.loudness_lufs = loudness_lufs

    def _loudnorm_filter(self, measured: Optional[Dict[str, str]] = None) -> str:
        base = f"loudnorm=I={self.loudness_lufs}:TP=-1.5:LRA=11"
        if not measured:
            return base
        return (
            f"{base}:measured_I={measured['input_i']}"
            f":measured_LRA={measured['input_lra']}"
            f":measured_TP={measured['input_tp']}"
            f":measured_thresh={measured['input_thresh']}"
            f":offset={measured.get('target_offset', '0')}"
            ":linear=true"
        )

    def _video_encoder_args(self, preset: str, crf: int) -> list:
        """Return FFmpeg video encoding flags (defaults to libx264)."""
        configured = os.environ.get("CLIPU_VIDEO_ENCODER", "libx264").strip().lower()
        if configured in ("nvenc", "h264_nvenc"):
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(crf)]
        if configured in ("qsv", "h264_qsv"):
            return ["-c:v", "h264_qsv", "-preset", preset, "-global_quality", str(crf)]
        if configured in ("amf", "h264_amf"):
            return ["-c:v", "h264_amf", "-quality", "speed", "-qp_i", str(crf), "-qp_p", str(crf)]
        return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf)]

    def _audio_args(
        self,
        has_audio: bool = True,
        measured: Optional[Dict[str, str]] = None,
        normalize_audio: bool = True,
    ) -> list:
        """Audio encoding args with optional EBU R128 loudness normalization.

        When ``measured`` comes from :meth:`measure_loudness`, this is the
        second pass of a two-pass ``loudnorm`` and hits the target loudness.
        """
        if not has_audio:
            # ``loudnorm`` fails when the source has no audio stream.
            return ["-an"]
        if not normalize_audio:
            return ["-c:a", "aac", "-b:a", "128k", "-ar", "48000"]
        return [
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-af", self._loudnorm_filter(measured),
        ]

    def measure_loudness(
        self,
        input_video_path: str,
        start_time: Optional[float] = None,
        duration: Optional[float] = None,
        cancel_event: Optional[object] = None,
    ) -> Optional[Dict[str, str]]:
        """First ``loudnorm`` pass: measure the exact segment that will render."""
        seek_args: list = []
        if start_time is not None and float(start_time) > 0:
            seek_args = ["-ss", f"{float(start_time):.3f}"]
        trim_args: list = []
        if duration is not None:
            trim_args = ["-t", f"{max(float(duration), 0.0):.3f}"]
        cmd = [
            self.ffmpeg_path, "-hide_banner", "-nostats",
            *seek_args,
            "-i", input_video_path,
            *trim_args,
            "-vn",
            "-af", f"{self._loudnorm_filter()}:print_format=json",
            "-f", "null", "-",
        ]
        try:
            code, _, stderr = self._run_ffmpeg(cmd, cancel_event=cancel_event)
        except (OSError, subprocess.SubprocessError):
            return None
        if code != 0:
            return None
        return parse_loudnorm_stats(stderr)

    def _run_ffmpeg(
        self,
        cmd: list,
        cancel_event: Optional[object] = None,
        cwd: Optional[str] = None,
        total_duration: Optional[float] = None,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> tuple:
        """Run FFmpeg with drained pipes, live progress parsing, and cancellation."""
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
        )
        stdout_chunks: list = []
        stderr_chunks: list = []
        last_pct = -1.0
        last_emit = 0.0

        def _drain_stdout() -> None:
            nonlocal last_pct, last_emit
            if proc.stdout is None:
                return
            for line in proc.stdout:
                stdout_chunks.append(line)
                if on_progress is None or not total_duration or total_duration <= 0:
                    continue
                match = _PROGRESS_TIME.match(line.strip())
                if not match:
                    continue
                us = int(match.group(1))
                if us < 0:
                    continue
                pct = min(99.0, max(0.0, (us / 1_000_000.0) / total_duration * 100.0))
                now = time.monotonic()
                if pct - last_pct >= 0.5 or now - last_emit >= 0.25:
                    last_pct = pct
                    last_emit = now
                    try:
                        on_progress(pct)
                    except Exception:
                        pass

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            for line in proc.stderr:
                stderr_chunks.append(line)

        t_out = threading.Thread(target=_drain_stdout, daemon=True)
        t_err = threading.Thread(target=_drain_stderr, daemon=True)
        t_out.start()
        t_err.start()

        try:
            while proc.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    proc.kill()
                    proc.wait(timeout=5)
                    raise JobCancelled("render dibatalkan")
                time.sleep(0.15)
        finally:
            t_out.join(timeout=2)
            t_err.join(timeout=2)

        return proc.returncode, "".join(stdout_chunks), "".join(stderr_chunks)

    def has_audio(self, input_video_path: str) -> bool:
        """Probe the input for an audio stream. Optimistic on probe failure."""
        cmd = [self.ffmpeg_path, "-hide_banner", "-i", input_video_path]
        try:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            return True
        return "Audio:" in result.stderr

    def extract_audio(
        self,
        input_video_path: str,
        start_time: float,
        end_time: float,
        output_path: str,
        cancel_event: Optional[object] = None,
    ) -> str:
        """
        Cut an audio-only slice of ``[start_time, end_time]``. Used to feed
        word-level transcription when the input is the full source video.
        """
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        length = max(float(end_time) - float(start_time), 0.1)
        cmd = [
            self.ffmpeg_path, "-y",
            "-ss", f"{max(float(start_time), 0.0):.3f}",
            "-i", input_video_path,
            "-t", f"{length:.3f}",
            "-vn", "-c:a", "aac", "-b:a", "96k",
            str(out),
        ]
        code, _, stderr = self._run_ffmpeg(cmd, cancel_event=cancel_event)
        if code != 0:
            raise RuntimeError(f"FFmpeg audio extract failed:\n{stderr[-500:]}")
        return str(out)

    def convert_to_vertical(
        self,
        input_video_path: str,
        output_video_path: str,
        mode: str = "blur",  # "blur", "crop", or "original"
        width: int = 1080,
        height: int = 1920,
        blur_strength: int = 25,
        crf: int = 22,
        preset: str = "fast",
        crop_x: float = 0.5,
        subtitles_path: Optional[str] = None,
        start_time: Optional[float] = None,
        duration: Optional[float] = None,
        cancel_event: Optional[object] = None,
        normalize_audio: bool = True,
        expected_duration: Optional[float] = None,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> str:
        """
        Converts an input video into 9:16 vertical format (Shorts / TikTok / Reels).

        :param mode: "blur", "crop", "split" or "original".
        :param crop_x: Horizontal focus for crop mode. 0.0 = left, 0.5 = center,
                       1.0 = right. Ignored by the blur/split/original modes.
        :param subtitles_path: Optional .ass file burned onto the video. FFmpeg
                               runs with cwd set to the file's directory so the
                               path needs no escaping on Windows.
        :param start_time: Optional absolute start inside the input. FFmpeg seeks
                           accurately during the encode, so a full source video
                           can be trimmed and reformatted in one pass.
        :param duration: Optional length to keep, starting at ``start_time``.
        :param normalize_audio: When False, skip two-pass loudnorm (faster previews).
        :param expected_duration: Optional target clip duration for progress reporting.
        :param on_progress: Optional callback receiving encode percent (0-100).
        """
        out_path = Path(output_video_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cx = min(max(float(crop_x), 0.0), 1.0)
        has_audio = self.has_audio(input_video_path)

        seek_args: list = []
        if start_time is not None and float(start_time) > 0:
            seek_args = ["-ss", f"{float(start_time):.3f}"]
        trim_args: list = []
        if duration is not None:
            trim_args = ["-t", f"{max(float(duration), 0.0):.3f}"]

        # First loudnorm pass measures the same slice, so the second pass in the
        # render below can hit the target instead of normalizing blindly.
        measured = (
            self.measure_loudness(input_video_path, start_time, duration, cancel_event=cancel_event)
            if has_audio and normalize_audio else None
        )

        # Burn-in fragment + the working directory FFmpeg must use for it.
        sub = ""
        run_cwd: Optional[str] = None
        if subtitles_path:
            sub_path = Path(subtitles_path)
            sub = f"ass={sub_path.name}"
            run_cwd = str(sub_path.parent)

        total_dur = duration if (duration is not None and duration > 0) else expected_duration
        progress_args = ["-progress", "pipe:1", "-nostats"] if (on_progress and total_dur and total_dur > 0) else []
        video_args = self._video_encoder_args(preset, crf)
        audio_args = self._audio_args(has_audio=has_audio, measured=measured, normalize_audio=normalize_audio)

        if mode == "blur":
            # Blurred background canvas with sharp centered foreground.
            # The blur runs at quarter resolution (see build_blur_filter).
            tail = f",{sub}" if sub else ""
            filter_complex = f"{build_blur_filter(width, height, blur_strength)}{tail}[v]"
            cmd = [
                self.ffmpeg_path, *progress_args, "-y",
                *seek_args,
                "-i", input_video_path,
                *trim_args,
                "-filter_complex", filter_complex,
                "-map", "[v]",
                "-map", "0:a?",
                *audio_args,
                *video_args,
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]

        elif mode == "crop":
            # Crop to 9:16, horizontally offset by crop_x (0=left, 0.5=center, 1=right).
            vf = (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height}:(iw-{width})*{cx}:(ih-{height})/2"
            )
            if sub:
                vf += f",{sub}"
            cmd = [
                self.ffmpeg_path, *progress_args, "-y",
                *seek_args,
                "-i", input_video_path,
                *trim_args,
                "-vf", vf,
                *audio_args,
                *video_args,
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]

        elif mode == "split":
            # Split-screen "podcast" layout: stack the left and right halves of
            # a 16:9 frame into a single 9:16 canvas.
            half = height // 2
            tail = f",{sub}" if sub else ""
            filter_complex = (
                f"[0:v]crop=iw/2:ih:0:0,scale={width}:{half}:force_original_aspect_ratio=increase,"
                f"crop={width}:{half}[top];"
                f"[0:v]crop=iw/2:ih:iw/2:0,scale={width}:{half}:force_original_aspect_ratio=increase,"
                f"crop={width}:{half}[bot];"
                f"[top][bot]vstack=inputs=2{tail}[v]"
            )
            cmd = [
                self.ffmpeg_path, *progress_args, "-y",
                *seek_args,
                "-i", input_video_path,
                *trim_args,
                "-filter_complex", filter_complex,
                "-map", "[v]",
                "-map", "0:a?",
                *audio_args,
                *video_args,
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]

        else:
            # Original aspect ratio (passthrough re-encode)
            cmd = [
                self.ffmpeg_path, *progress_args, "-y",
                *seek_args,
                "-i", input_video_path,
                *trim_args,
            ]
            if sub:
                cmd += ["-vf", sub]
            cmd += [
                *audio_args,
                *video_args,
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]

        code, _, stderr = self._run_ffmpeg(
            cmd,
            cancel_event=cancel_event,
            cwd=run_cwd,
            total_duration=total_dur,
            on_progress=on_progress,
        )
        if code != 0:
            raise RuntimeError(f"FFmpeg failed with error:\n{stderr[-800:]}")

        return str(out_path)
