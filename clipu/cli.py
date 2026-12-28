"""
ClipU CLI: User-friendly command-line interface for automatic video clipping.

All heavy lifting delegates to ``clipu.engine`` so the CLI and the Web Studio
share identical analysis, alignment, subtitle and rendering behaviour.
"""
import argparse
import sys

# Enable UTF-8 encoding on Windows console to prevent UnicodeEncodeError
if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from .config import OUTPUT_DIR, DEFAULT_CLIP_DURATION, DEFAULT_TARGET_CLIPS
from . import engine

console = Console(highlight=False)


def format_timestamp(seconds: float) -> str:
    """Format seconds into MM:SS or HH:MM:SS."""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def run_clipu(
    url: str,
    num_clips: int,
    duration: float,
    mode: str,
    align: bool = True,
    resolution: str = "1080x1920",
    crop_x: float | None = None,
    subtitles: bool = False,
    subtitle_style: str = "karaoke",
    smart_crop: bool = False,
    word_level: bool = False,
    download: str = "auto",
    subtitle_position: float = 0.10,
):
    console.print(Panel.fit(
        "[bold cyan]🎬 ClipU - YouTube Heatmap AI Clipper[/bold cyan]\n"
        "[italic gray]Automatically extract viral moments based on viewer replay behavior[/italic gray]",
        border_style="cyan"
    ))

    # 1. Analyze (metadata, heatmap, candidates, sentence marks)
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task(description="Analyzing video…", total=None)

        def on_progress(stage: str, percent: float) -> None:
            progress.update(task, description=f"{stage} ({percent:.0f}%)")

        try:
            result = engine.analyze(
                url, clips=num_clips, duration=duration, align=align, on_progress=on_progress,
            )
        except Exception as e:  # noqa: BLE001 - surface a friendly CLI error
            console.print(f"[bold red]✗ Analysis failed:[/bold red] {e}")
            return
        progress.update(task, completed=True)

    title = result.get("title") or "Unknown Title"
    channel = result.get("uploader") or "Unknown Channel"
    video_dur = result.get("duration") or 0

    console.print(f"\n[bold]Video:[/bold] [yellow]{title}[/yellow]")
    console.print(f"[bold]Channel:[/bold] {channel} | [bold]Duration:[/bold] {format_timestamp(video_dur)}\n")

    if not result.get("has_heatmap"):
        console.print("[bold yellow]⚠ No 'Most Replayed' heatmap available for this video.[/bold yellow]")
        console.print(
            "[dim]YouTube does not expose heatmap data for every video (even multi-million-view\n"
            "uploads). Falling back to evenly spaced, intro/outro-filtered intervals.\n"
            "For best results, use a video that shows the replay graph in the YouTube player.[/dim]\n"
        )
    else:
        console.print(
            f"[green]✓[/green] Heatmap detected with [bold cyan]{result.get('heatmap_points', 0)}[/bold cyan] "
            "engagement data points."
        )
    if result.get("has_transcript"):
        console.print(
            f"[green]✓[/green] Transcript available with "
            f"[bold cyan]{len(result.get('sentence_marks') or [])}[/bold cyan] sentence marks."
        )

    candidates = result.get("clips") or []
    if not candidates:
        console.print("[bold red]✗ No valid clips could be generated.[/bold red]")
        return

    # 2. Display detected clips
    table = Table(title="🎯 Detected High-Engagement Moments", header_style="bold magenta")
    table.add_column("Rank", justify="center", style="cyan")
    table.add_column("Peak Replay", justify="center", style="green")
    table.add_column("Clip Window", justify="center", style="yellow")
    table.add_column("Duration", justify="center")
    table.add_column("Replay Score", justify="right", style="bold green")
    table.add_column("Aligned", justify="center", style="dim")

    for c in candidates:
        score_str = f"{c['score']:.2f}" if c['score'] > 0 else "Fallback"
        aligned_str = "✓ Speech" if c.get('is_aligned') else "-"
        table.add_row(
            f"#{c['rank']}",
            format_timestamp(c['peak_time']),
            f"{format_timestamp(c['start_time'])} - {format_timestamp(c['end_time'])}",
            f"{c['duration']}s",
            score_str,
            aligned_str,
        )

    console.print(table)
    console.print()

    # 3. Render each clip through the shared engine
    generated = []
    for c in candidates:
        rank = c['rank']
        console.print(
            f"[bold cyan]▶ Processing Clip #{rank}[/bold cyan] "
            f"({format_timestamp(c['start_time'])} - {format_timestamp(c['end_time'])})…"
        )
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console
            ) as progress:
                task = progress.add_task(description="Rendering…", total=None)

                def on_render(stage: str, percent: float) -> None:
                    progress.update(task, description=f"{stage} ({percent:.0f}%)")

                res = engine.render_clip(
                    url,
                    c['start_time'],
                    c['end_time'],
                    mode=mode,
                    resolution=resolution,
                    title=title,
                    rank=rank,
                    crop_x=crop_x,
                    subtitles=subtitles,
                    subtitle_style=subtitle_style,
                    smart_crop=smart_crop,
                    word_level=word_level,
                    download=download,
                    subtitle_position=subtitle_position,
                    on_progress=on_render,
                )
                progress.update(task, completed=True)

            console.print(f"  [bold green]✓ Done![/bold green] Saved to: [underline]{res['path']}[/underline]\n")
            generated.append(res['path'])
        except Exception as e:  # noqa: BLE001
            console.print(f"  [bold red]✗ Failed to process Clip #{rank}:[/bold red] {e}\n")

    console.print(Panel.fit(
        f"[bold green]✨ Processing Complete![/bold green]\n"
        f"Generated [bold cyan]{len(generated)}[/bold cyan] vertical clips in: [yellow]{OUTPUT_DIR}[/yellow]",
        border_style="green"
    ))


def main():
    parser = argparse.ArgumentParser(
        description="ClipU: Automatically cut YouTube videos by viewer replay heatmap."
    )
    parser.add_argument("--url", "-u", type=str, required=True, help="YouTube video URL")
    parser.add_argument("--clips", "-c", type=int, default=DEFAULT_TARGET_CLIPS,
                        help="Number of clips to generate (default: 3)")
    parser.add_argument("--duration", "-d", type=float, default=DEFAULT_CLIP_DURATION,
                        help="Target duration per clip in seconds (default: 45)")
    parser.add_argument("--mode", "-m", type=str, choices=["blur", "crop", "split", "original"],
                        default="blur", help="Framing mode (default: blur)")
    parser.add_argument("--resolution", "-r", type=str, choices=["1080x1920", "720x1280"],
                        default="1080x1920", help="Export resolution (default: 1080x1920)")
    parser.add_argument("--crop-x", type=float, default=None,
                        help="Horizontal crop focus 0..1 for crop mode (default: center)")
    parser.add_argument("--smart-crop", action="store_true",
                        help="Detect the speaker and pick crop_x automatically (crop mode)")
    parser.add_argument("--subtitles", action="store_true", help="Burn subtitles onto the clip")
    parser.add_argument("--subtitle-style", type=str, choices=["karaoke", "clean"],
                        default="karaoke", help="Subtitle style (default: karaoke)")
    parser.add_argument("--word-level", action="store_true",
                        help="Use faster-whisper word timestamps for subtitles")
    parser.add_argument("--subtitle-position", type=float, default=0.10,
                        help="Subtitle vertical position, 0.0-0.7 from bottom (default 0.10)")
    parser.add_argument("--download", type=str, choices=["auto", "segment", "full"],
                        default="auto",
                        help="auto: one full download for short videos, segments otherwise "
                             "(default); segment: always fetch just the clip window; "
                             "full: always download the whole video once")
    parser.add_argument("--no-align", action="store_true",
                        help="Disable sentence boundary snapping via transcripts")

    args = parser.parse_args()
    run_clipu(
        url=args.url,
        num_clips=args.clips,
        duration=args.duration,
        mode=args.mode,
        align=not args.no_align,
        resolution=args.resolution,
        crop_x=args.crop_x,
        subtitles=args.subtitles,
        subtitle_style=args.subtitle_style,
        smart_crop=args.smart_crop,
        word_level=args.word_level,
        download=args.download,
        subtitle_position=args.subtitle_position,
    )


if __name__ == "__main__":
    main()
