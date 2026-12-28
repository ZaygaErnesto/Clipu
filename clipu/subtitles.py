"""
ClipU Subtitles: builds an ASS (Advanced SubStation Alpha) subtitle file for
burn-in. Supports a karaoke "sweep highlight" style where the currently spoken
unit lights up as it is pronounced.

Timestamps passed in are RELATIVE to the clip start (seconds), because the
subtitle file is burned onto the already-trimmed segment.
"""
import re
from typing import Any, Dict, List, Optional

_NON_SPEECH_RE = re.compile(
    r"\[(?:musik|music|tepuk tangan|applause|tertawa|laughter|suara|sound|cheering|sorak)[^\]]*\]",
    re.IGNORECASE,
)

# ASS colors are &HBBGGRR
WHITE = "&H00FFFFFF"
ACCENT = "&H005500FF"   # crimson #FF0055 -> BGR 55 00 FF
DIM = "&H00B0B0B0"
BLACK = "&H00000000"
YELLOW = "&H0000D4FF"  # #FFD400 -> BGR 00 D4 FF

# Caption presets. "karaoke" and "clean" keep their original look; the extra
# presets follow the bold/boxed short-form styles popularised by OpusClip,
# Submagic, and CapCut.
STYLE_PRESETS = {
    "karaoke": {"uppercase": False, "sweep": True, "name": "Karaoke"},
    "clean": {"uppercase": False, "sweep": False, "name": "Clean"},
    "bold": {"uppercase": True, "sweep": True, "name": "Bold"},
    "box": {"uppercase": True, "sweep": False, "name": "Box"},
}


def _escape_ass_text(text: str) -> str:
    """Normalize linebreaks/whitespace and escape ASS override delimiters."""
    cleaned = " ".join((text or "").replace("\r\n", " ").replace("\n", " ").replace("\r", " ").split())
    return cleaned.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    cs = int(round(seconds * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{c:02d}"


def _wrap_text(text: str, max_chars: int) -> List[str]:
    """Wrap a single cue's text into lines of at most ``max_chars`` characters."""
    words = text.split()
    lines: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for w in words:
        add = len(w) + (1 if cur else 0)
        if cur and cur_len + add > max_chars:
            lines.append(" ".join(cur))
            cur, cur_len = [w], len(w)
        else:
            cur.append(w)
            cur_len += add
    if cur:
        lines.append(" ".join(cur))
    return lines or [text]


def _wrap_units(units: List[Dict[str, Any]], max_chars: int) -> List[Dict[str, Any]]:
    """
    Split cues wider than ``max_chars`` into wrapped lines, distributing each
    cue's duration across its lines by character length so karaoke timing stays
    proportional.
    """
    out: List[Dict[str, Any]] = []
    for u in units:
        text = (u.get("text") or "").strip()
        if not text:
            continue
        lines = _wrap_text(text, max_chars)
        if len(lines) == 1:
            out.append({**u, "text": lines[0]})
            continue
        total = sum(len(l) for l in lines) or 1
        dur = max(0.0, u["end"] - u["start"])
        t = u["start"]
        for l in lines:
            d = dur * (len(l) / total)
            out.append({"start": t, "end": t + d, "text": l})
            t += d
    return out


def _group_units(units: List[Dict[str, Any]], max_chars: int = 32, max_gap: float = 0.9) -> List[List[Dict[str, Any]]]:
    """Group word/cue units into display lines."""
    lines: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] = []
    length = 0
    for u in units:
        text = (u.get("text") or "").strip()
        if not text:
            continue
        add_len = len(text) + 1
        gap = (u["start"] - current[-1]["end"]) if current else 0.0
        if current and (length + add_len > max_chars or gap > max_gap):
            lines.append(current)
            current, length = [], 0
        current.append({**u, "text": text})
        length += add_len
    if current:
        lines.append(current)
    return lines


ALIGN_MAP = {
    "left": 1,
    "center": 2,
    "right": 3,
}


def build_ass(
    units: List[Dict[str, Any]],
    width: int,
    height: int,
    style: str = "karaoke",
    font: str = "Arial",
    position: float = 0.10,
    align: str = "center",
    font_scale: float = 1.0,
) -> str:
    """
    :param units: list of {'start': float, 'end': float, 'text': str} relative to clip start.
    :param style: ``karaoke`` (sweep highlight), ``clean`` (plain), ``bold``
                  (uppercase, yellow sweep, thick outline), or ``box``
                  (uppercase on a translucent box).
    :param position: vertical anchor as a fraction of the height measured from
                     the bottom (0.10 = 10% above the lower edge, 0.5 = middle,
                     up to 0.85 near the top).
    :param align: horizontal alignment (``left``, ``center``, ``right``).
    :param font_scale: relative text scale multiplier (0.6 - 1.6).
    """
    preset = STYLE_PRESETS.get(style, STYLE_PRESETS["karaoke"])
    if preset["uppercase"]:
        units = [{**u, "text": (u.get("text") or "").upper()} for u in units]

    scale = min(max(float(font_scale), 0.6), 1.6)
    font_size = max(18, int(height * 0.045 * scale))
    outline = max(2, int(font_size * 0.06))
    bold_outline = max(3, int(font_size * 0.10))
    margin_v = int(height * min(max(float(position), 0.01), 0.85))
    ass_align = ALIGN_MAP.get((align or "center").lower(), 2)
    # Keep each line inside the frame: average Arial glyph ~0.52em wide.
    usable = max(width - 120, 240)
    max_chars = max(12, int(usable / (font_size * 0.52)))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,{font},{font_size},{ACCENT},{WHITE},{BLACK},&H64000000,-1,0,0,0,100,100,0,0,1,{outline},2,{ass_align},60,60,{margin_v},1
Style: Clean,{font},{font_size},{WHITE},{WHITE},{BLACK},&H64000000,-1,0,0,0,100,100,0,0,1,{outline},2,{ass_align},60,60,{margin_v},1
Style: Bold,{font},{font_size},{WHITE},{YELLOW},{BLACK},&H64000000,-1,0,0,0,100,100,0,0,1,{bold_outline},2,{ass_align},60,60,{margin_v},1
Style: Box,{font},{font_size},{WHITE},{YELLOW},{BLACK},&H99000000,-1,0,0,0,100,100,0,0,3,10,0,{ass_align},60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    rows: List[str] = []
    wrapped = _wrap_units(units, max_chars)
    for line in _group_units(wrapped, max_chars=max_chars):
        if not line:
            continue
        line_start = line[0]["start"]
        line_end = line[-1]["end"]
        if preset["sweep"]:
            parts = []
            for u in line:
                dur_cs = max(1, int(round((u["end"] - u["start"]) * 100)))
                parts.append(f"{{\\kf{dur_cs}}}{_escape_ass_text(u['text'])} ")
            text = "".join(parts).rstrip()
        else:
            text = " ".join(_escape_ass_text(u["text"]) for u in line)
        rows.append(
            f"Dialogue: 0,{_ass_time(line_start)},{_ass_time(line_end)},{preset['name']},,0,0,0,,{text}"
        )

    return header + "\n".join(rows) + "\n"


def slice_units(
    segments: List[Dict[str, Any]],
    start: float,
    end: float,
    offset: float = 0.0,
    strip_non_speech: bool = True,
) -> List[Dict[str, Any]]:
    """
    Keep transcript cues overlapping [start, end] and shift them to be relative
    to the clip start. ``offset`` is subtracted (usually equals ``start``).
    Also strips non-speech tags (e.g. ``[Musik]``) and clamps rolling overlaps
    commonly emitted by YouTube auto-captions.
    """
    out: List[Dict[str, Any]] = []
    for seg in segments:
        s = float(seg.get("start", 0.0))
        d = float(seg.get("duration", 0.0))
        e = s + d
        if e <= start or s >= end:
            continue
        text = (seg.get("text") or "").strip()
        if strip_non_speech:
            text = _NON_SPEECH_RE.sub(" ", text)
        text = " ".join(text.split())
        if not text:
            continue
        out.append({
            "start": max(s, start) - offset,
            "end": min(e, end) - offset,
            "text": text,
        })

    out.sort(key=lambda u: u["start"])
    for i in range(len(out) - 1):
        nxt_start = out[i + 1]["start"]
        if out[i]["end"] > nxt_start and nxt_start > out[i]["start"] + 0.05:
            out[i]["end"] = round(nxt_start, 3)
    return out


def group_units_to_cues(
    units: List[Dict[str, Any]],
    max_chars: int = 38,
    max_gap: float = 0.85,
) -> List[Dict[str, Any]]:
    """Group word-level units into editable subtitle line cues."""
    cues: List[Dict[str, Any]] = []
    for line in _group_units(units, max_chars=max_chars, max_gap=max_gap):
        if not line:
            continue
        cues.append({
            "start": round(float(line[0]["start"]), 2),
            "end": round(float(line[-1]["end"]), 2),
            "text": " ".join(u["text"] for u in line),
        })
    return cues


def expand_cues_to_words(cues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Split edited cues into proportional word timing units (by character length)
    so karaoke/bold sweep highlights continue to animate smoothly word by word.
    """
    words_out: List[Dict[str, Any]] = []
    for cue in cues:
        text = " ".join((cue.get("text") or "").split())
        if not text:
            continue
        start = float(cue.get("start", 0.0))
        end = float(cue.get("end", start))
        dur = max(0.05, end - start)
        parts = text.split()
        if len(parts) == 1:
            words_out.append({"start": start, "end": start + dur, "text": parts[0]})
            continue
        total = sum(len(w) for w in parts) or 1
        t = start
        for w in parts:
            d = dur * (len(w) / total)
            words_out.append({"start": t, "end": t + d, "text": w})
            t += d
    return words_out
