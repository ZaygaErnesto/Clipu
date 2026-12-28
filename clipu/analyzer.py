"""
ClipU Analyzer: Analyzes YouTube Heatmap data to detect peak engagement points
and determines optimal clipping windows.
"""
from typing import List, Dict, Any, Optional
import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import uniform_filter1d

from .config import (
    DEFAULT_INTRO_CUTOFF,
    DEFAULT_OUTRO_CUTOFF,
    DEFAULT_PEAK_POSITION,
    DEFAULT_MIN_GAP_BUFFER,
)


class HeatmapAnalyzer:
    def __init__(
        self,
        heatmap_data: List[Dict[str, Any]],
        video_duration: float,
        target_clip_duration: float = 45.0,
        intro_bias_cutoff: float = DEFAULT_INTRO_CUTOFF,
        outro_bias_cutoff: float = DEFAULT_OUTRO_CUTOFF,
        peak_position: float = DEFAULT_PEAK_POSITION,
        min_gap_buffer: float = DEFAULT_MIN_GAP_BUFFER,
    ):
        """
        :param heatmap_data: List of dicts with start_time, end_time, and value.
        :param video_duration: Total video length in seconds.
        :param target_clip_duration: Target duration of the generated clip in seconds.
        :param intro_bias_cutoff: Fraction of the video start to ignore (e.g. 0.05 = 5%).
        :param outro_bias_cutoff: Fraction of the video end to ignore.
        :param peak_position: Where the replay peak sits inside the clip (0.0-1.0).
                              A lower value yields a stronger hook at the start.
        :param min_gap_buffer: Extra seconds added when enforcing the minimum gap
                               between two clips (prevents overlap).
        """
        self.heatmap = heatmap_data or []
        self.video_duration = float(video_duration or 0.0)
        self.target_duration = float(target_clip_duration)
        self.intro_cutoff = intro_bias_cutoff
        self.outro_cutoff = outro_bias_cutoff
        self.peak_position = min(max(peak_position, 0.0), 1.0)
        self.min_gap_buffer = min_gap_buffer

    def smooth_signal(self, values: np.ndarray, window_size: int = 3) -> np.ndarray:
        """
        Applies a moving average to smooth out high-frequency noise.
        Uses 'nearest' edge handling so the signal is not distorted at the ends
        (unlike a naive ``mode='same'`` convolution).
        """
        if len(values) < window_size or window_size <= 1:
            return values
        return uniform_filter1d(values.astype(float), size=window_size, mode="nearest")

    def _compute_window(self, peak_t: float) -> Dict[str, float]:
        """Build a clip window around a peak using the configured hook position."""
        duration = self.target_duration
        if duration >= self.video_duration:
            return {"start_time": 0.0, "end_time": self.video_duration}

        start = peak_t - self.peak_position * duration
        end = start + duration

        if start < 0:
            start = 0.0
            end = duration
        if end > self.video_duration:
            end = self.video_duration
            start = max(0.0, end - duration)

        return {"start_time": round(start, 2), "end_time": round(end, 2)}

    @staticmethod
    def _overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
        return a_start < b_end and b_start < a_end

    def find_best_clips(
        self,
        top_k: Optional[int] = None,
        min_gap_seconds: Optional[float] = None,
        prominence: float = 0.03,
    ) -> List[Dict[str, Any]]:
        """
        Finds the most replayed moments and computes their start/end timestamps.
        When ``top_k`` is ``None`` or ``<= 0``, returns every rising peak that
        fits without overlapping. Guarantees the selected clips do not overlap.
        """
        unlimited = top_k is None or top_k <= 0
        if not self.heatmap:
            return self._fallback_intervals(top_k)

        mid_times = np.array([(p['start_time'] + p['end_time']) / 2.0 for p in self.heatmap], dtype=float)
        values = np.array([p.get('value', 0.0) for p in self.heatmap], dtype=float)

        if len(mid_times) == 0:
            return self._fallback_intervals(top_k)

        # Filter out intro and outro bias
        min_allowed_time = max(10.0, self.video_duration * self.intro_cutoff)
        max_allowed_time = self.video_duration * (1.0 - self.outro_cutoff)

        valid_mask = (mid_times >= min_allowed_time) & (mid_times <= max_allowed_time)
        if not np.any(valid_mask):
            valid_mask = np.ones(len(mid_times), dtype=bool)

        filtered_times = mid_times[valid_mask]
        filtered_values = values[valid_mask]

        smoothed_values = self.smooth_signal(filtered_values)

        # Minimum gap must be at least the clip duration + buffer to avoid overlap.
        if min_gap_seconds is None:
            min_gap_seconds = max(self.target_duration + self.min_gap_buffer, self.target_duration * 1.2)

        avg_bin_duration = (mid_times[-1] - mid_times[0]) / max(len(mid_times) - 1, 1)
        min_indices_gap = max(1, int(min_gap_seconds / max(avg_bin_duration, 1e-6)))

        peaks, _ = find_peaks(smoothed_values, distance=min_indices_gap, prominence=prominence)

        candidates: List[Dict[str, float]] = [
            {'peak_time': float(filtered_times[p]), 'score': float(smoothed_values[p])}
            for p in peaks
        ]

        if unlimited:
            # Ensure at least 1 clip even on a flat/monotonic curve.
            if not candidates and len(smoothed_values) > 0:
                best_idx = int(np.argmax(smoothed_values))
                candidates.append({
                    'peak_time': float(filtered_times[best_idx]),
                    'score': float(smoothed_values[best_idx]),
                })
        elif len(candidates) < top_k:
            # If find_peaks returned too few peaks, supplement with the highest remaining values.
            for idx in np.argsort(smoothed_values)[::-1]:
                t = float(filtered_times[idx])
                if all(abs(t - c['peak_time']) >= min_gap_seconds for c in candidates):
                    candidates.append({'peak_time': t, 'score': float(smoothed_values[idx])})
                if len(candidates) >= top_k:
                    break

        # Rank by score, then greedily accept non-overlapping windows.
        candidates.sort(key=lambda x: x['score'], reverse=True)

        selected: List[Dict[str, Any]] = []
        used_windows: List[tuple] = []
        for cand in candidates:
            if not unlimited and len(selected) >= top_k:
                break
            win = self._compute_window(cand['peak_time'])
            s, e = win['start_time'], win['end_time']
            if any(self._overlaps(s, e, us, ue) for us, ue in used_windows):
                continue
            selected.append({
                'peak_time': round(cand['peak_time'], 2),
                'score': round(cand['score'], 3),
                'start_time': s,
                'end_time': e,
                'duration': round(e - s, 2),
                'fallback': False,
            })
            used_windows.append((s, e))

        # Assign ranks by score (already sorted) before returning.
        for i, c in enumerate(selected):
            c['rank'] = i + 1

        # Return chronologically for a cleaner timeline / output order.
        selected.sort(key=lambda x: x['start_time'])
        return selected

    def _fallback_intervals(self, top_k: Optional[int]) -> List[Dict[str, Any]]:
        """
        Fallback when no heatmap is present: generates evenly spaced intervals,
        skipping the intro/outro bias regions so clips land on substantive content.
        """
        duration = self.video_duration or 0.0
        if duration <= 0:
            return []

        usable_start = max(10.0, duration * self.intro_cutoff)
        usable_end = duration * (1.0 - self.outro_cutoff)
        if usable_end <= usable_start:
            usable_start, usable_end = 0.0, duration

        span = usable_end - usable_start
        duration = min(self.target_duration, span) if span > 0 else self.target_duration
        if span <= 0:
            usable_start, usable_end = 0.0, duration
            span = duration

        if top_k is None or top_k <= 0:
            target_count = max(3, min(12, int(span // (self.target_duration * 4)) or 3))
        else:
            target_count = top_k

        # Fit at most as many windows as the usable span can hold without
        # overlapping, then distribute them evenly (no peak data to rank by).
        count = max(1, min(target_count, int(span // duration) or 1))
        if count == 1:
            starts = [usable_start]
        else:
            stride = (span - duration) / (count - 1)
            starts = [usable_start + i * stride for i in range(count)]

        clips: List[Dict[str, Any]] = []
        for i, start in enumerate(starts):
            peak = start + self.peak_position * duration
            clips.append({
                'rank': i + 1,
                'peak_time': round(min(max(peak, 0.0), self.video_duration), 2),
                'score': 0.0,
                'start_time': round(start, 2),
                'end_time': round(min(start + duration, self.video_duration), 2),
                'duration': round(duration, 2),
                'fallback': True,
            })

        clips.sort(key=lambda x: x['start_time'])
        return clips
