"""
ClipU Validation Harness
-----------------------
Runs heatmap/transcript availability checks against a list of YouTube URLs so we
can measure how often "Most Replayed" data is actually available (this is the
single biggest external risk for the product).

Usage:
    python tools/validate.py URL1 URL2 ...
    python tools/validate.py --file urls.txt
    python tools/validate.py --clips 3 --duration 45 URL1 URL2
"""
import argparse
import sys
from pathlib import Path
from typing import List

# Make the project importable when run as `python tools/validate.py`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clipu.extractor import VideoExtractor  # noqa: E402
from clipu.analyzer import HeatmapAnalyzer  # noqa: E402
from clipu.config import DEFAULT_CLIP_DURATION, DEFAULT_TARGET_CLIPS  # noqa: E402


def fmt_ts(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def validate_one(url: str, clips: int, duration: float) -> dict:
    ex = VideoExtractor(url)
    info = ex.fetch_metadata()
    heatmap = ex.get_heatmap_data()

    result = {
        "url": url,
        "id": info.get("id"),
        "title": (info.get("title") or "")[:50],
        "duration": info.get("duration") or 0,
        "view_count": info.get("view_count"),
        "heatmap_points": len(heatmap),
        "has_heatmap": len(heatmap) > 0,
    }

    analyzer = HeatmapAnalyzer(heatmap, result["duration"] or 1, target_clip_duration=duration)
    candidates = analyzer.find_best_clips(top_k=clips)
    result["fallback_used"] = bool(candidates) and all(c.get("fallback") for c in candidates)
    result["clips"] = candidates

    try:
        result["has_transcript"] = len(ex.fetch_transcripts()) > 0
    except Exception:
        result["has_transcript"] = False

    return result


def main():
    parser = argparse.ArgumentParser(description="ClipU heatmap availability validator")
    parser.add_argument("urls", nargs="*", help="YouTube URLs")
    parser.add_argument("--file", help="Text file with one URL per line")
    parser.add_argument("--clips", type=int, default=DEFAULT_TARGET_CLIPS)
    parser.add_argument("--duration", type=float, default=DEFAULT_CLIP_DURATION)
    args = parser.parse_args()

    urls: List[str] = list(args.urls)
    if args.file:
        urls += [ln.strip() for ln in Path(args.file).read_text(encoding="utf-8").splitlines() if ln.strip()]

    if not urls:
        parser.error("No URLs provided. Pass URLs as arguments or use --file.")

    total = len(urls)
    with_heatmap = 0
    rows = []

    for url in urls:
        try:
            r = validate_one(url, args.clips, args.duration)
            with_heatmap += 1 if r["has_heatmap"] else 0
            rows.append(r)
            status = "HEATMAP" if r["has_heatmap"] else ("FALLBACK" if r["fallback_used"] else "NONE")
            print(f"[{status:8s}] {r['id']} | dur={fmt_ts(r['duration'])} | "
                  f"views={r['view_count']} | hm_pts={r['heatmap_points']:3d} | "
                  f"tr={'Y' if r['has_transcript'] else 'N'} | {r['title']}")
        except Exception as e:
            print(f"[ERROR   ] {url} -> {type(e).__name__}: {str(e)[:80]}")

    print("\n" + "=" * 60)
    print(f"Validated: {len(rows)}/{total} | Heatmap available: {with_heatmap}/{len(rows)}")
    if rows:
        pct = 100.0 * with_heatmap / len(rows)
        print(f"Heatmap availability: {pct:.0f}%")


if __name__ == "__main__":
    main()
