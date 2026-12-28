"""
ClipU Aligner: Aligns clip start and end timestamps with speech/sentence boundaries
using YouTube subtitles or Faster-Whisper to avoid awkward mid-sentence cuts.
"""
from typing import List, Dict, Any, Optional


class BoundaryAligner:
    def __init__(self, transcripts: Optional[List[Dict[str, Any]]] = None):
        """
        :param transcripts: List of dicts, e.g.:
               [{'start': 10.2, 'duration': 2.5, 'text': 'Halo semuanya'}, ...]
        """
        self.transcripts = transcripts or []
        self._preprocess()

    def _preprocess(self):
        for item in self.transcripts:
            if 'end' not in item:
                item['end'] = item['start'] + item.get('duration', 0.0)
            item['text'] = item.get('text', '').strip()

    def is_available(self) -> bool:
        return bool(self.transcripts)

    def align_window(
        self,
        raw_start: float,
        raw_end: float,
        video_duration: float,
        max_shift: float = 6.0,
        min_duration: float = 5.0,
    ) -> Dict[str, Any]:
        """
        Adjusts raw_start and raw_end to snap to sentence/phrase boundaries.

        Strategy (avoids mid-word / hanging cuts):
          - Start snaps to the *start of the cue* nearest to raw_start (so we
            begin at the beginning of a spoken phrase).
          - End snaps to the *end of the cue* nearest to raw_end (so we finish
            at the end of a spoken phrase).
        Snapping is only applied when a boundary lies within ``max_shift`` seconds.

        :return: Dict with aligned start_time, end_time, and shift metadata.
        """
        if not self.transcripts:
            return {
                'start_time': round(raw_start, 2),
                'end_time': round(raw_end, 2),
                'aligned': False,
                'start_text': '',
                'end_text': '',
            }

        # --- Snap start to nearest cue start ---
        best_start, best_start_diff, start_text = raw_start, float('inf'), ''
        for cue in self.transcripts:
            diff = abs(cue['start'] - raw_start)
            if diff <= max_shift and diff < best_start_diff:
                best_start_diff, best_start, start_text = diff, cue['start'], cue['text']

        # --- Snap end to nearest cue end ---
        best_end, best_end_diff, end_text = raw_end, float('inf'), ''
        for cue in self.transcripts:
            diff = abs(cue['end'] - raw_end)
            if diff <= max_shift and diff < best_end_diff:
                best_end_diff, best_end, end_text = diff, cue['end'], cue['text']

        best_start = max(0.0, best_start)
        best_end = min(video_duration, best_end)

        if best_end - best_start < min_duration:
            # Snapping collapsed the window; fall back to the raw window.
            best_start, best_end, aligned = raw_start, raw_end, False
        else:
            aligned = (round(best_start, 2) != round(raw_start, 2)) or \
                      (round(best_end, 2) != round(raw_end, 2))

        return {
            'start_time': round(best_start, 2),
            'end_time': round(best_end, 2),
            'aligned': aligned,
            'start_text': start_text,
            'end_text': end_text,
        }
