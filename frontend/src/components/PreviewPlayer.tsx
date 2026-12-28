import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as RPointerEvent } from "react";
import { CornerDownLeft, Crop, MonitorPlay, Pause, Play, Repeat, Shield, SkipBack, SkipForward } from "lucide-react";
import { useStudio } from "../store";
import { usePlayer } from "../player";
import { fmtTime, fmtTimePrecise } from "../utils";

declare global {
  interface Window {
    YT: any;
    onYouTubeIframeAPIReady?: () => void;
  }
}

let ytApiPromise: Promise<any> | null = null;

function loadYouTubeApi(): Promise<any> {
  if (ytApiPromise) return ytApiPromise;
  ytApiPromise = new Promise((resolve) => {
    if (window.YT && window.YT.Player) {
      resolve(window.YT);
      return;
    }
    const prior = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      prior?.();
      resolve(window.YT);
    };
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    document.head.appendChild(tag);
  });
  return ytApiPromise;
}

const MODE_LABEL: Record<string, string> = {
  blur: "Blur canvas",
  crop: "Center crop",
  split: "Split podcast",
  original: "Original 16:9",
};

const BAND = 0.3164; // 9:16 window as a fraction of a 16:9 stage width

export default function PreviewPlayer() {
  const result = useStudio((s) => s.result);
  const mode = useStudio((s) => s.mode);
  const cropX = useStudio((s) => s.cropX);
  const setCropX = useStudio((s) => s.setCropX);
  const selectedRank = useStudio((s) => s.selectedRank);
  const overrides = useStudio((s) => s.overrides);
  const setClipWindow = useStudio((s) => s.setClipWindow);
  const loopClip = useStudio((s) => s.loopClip);
  const setLoopClip = useStudio((s) => s.setLoopClip);
  const showSafeZone = useStudio((s) => s.showSafeZone);
  const setShowSafeZone = useStudio((s) => s.setShowSafeZone);
  const subtitles = useStudio((s) => s.subtitles);
  const subtitleStyle = useStudio((s) => s.subtitleStyle);
  const subtitlePosition = useStudio((s) => s.subtitlePosition);
  const setSubtitlePosition = useStudio((s) => s.setSubtitlePosition);
  const subtitleAlign = useStudio((s) => s.subtitleAlign);
  const subtitleScale = useStudio((s) => s.subtitleScale);
  const registerSeek = usePlayer((s) => s.registerSeek);
  const currentTime = usePlayer((s) => s.currentTime);
  const duration = usePlayer((s) => s.duration);

  const selected = useMemo(() => {
    if (!result || selectedRank == null) return null;
    const base = result.clips.find((c) => c.rank === selectedRank);
    if (!base) return null;
    const o = overrides[selectedRank];
    if (!o) return base;
    return { ...base, start_time: o.start, end_time: o.end, duration: Math.round((o.end - o.start) * 100) / 100 };
  }, [result, selectedRank, overrides]);

  const hostRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<any>(null);
  const readyRef = useRef(false);
  const dragging = useRef(false);
  const subDragging = useRef(false);
  const lastLoopSeekRef = useRef(0);
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const loopClipRef = useRef(loopClip);
  loopClipRef.current = loopClip;
  const [playing, setPlaying] = useState(false);
  const [embedError, setEmbedError] = useState<string | null>(null);
  const selectedStartRef = useRef<number | null>(null);
  selectedStartRef.current = selected?.start_time ?? null;

  // (Re)create the player whenever the analyzed video changes.
  useEffect(() => {
    let cancelled = false;
    readyRef.current = false;
    setEmbedError(null);
    if (!result?.id || !hostRef.current) return;

    loadYouTubeApi().then((YT) => {
      if (cancelled || !hostRef.current) return;
      playerRef.current?.destroy?.();
      playerRef.current = new YT.Player(hostRef.current, {
        videoId: result.id,
        width: "100%",
        height: "100%",
        playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
        events: {
          onReady: () => {
            readyRef.current = true;
            registerSeek((t: number) => {
              try {
                playerRef.current?.seekTo?.(t, true);
                playerRef.current?.playVideo?.();
                setPlaying(true);
              } catch {
                /* not ready */
              }
            });
          },
          onError: (ev: { data?: number }) => {
            const code = ev?.data;
            if (code === 101 || code === 150) {
              setEmbedError("Pemilik video memblokir pemutaran embed YouTube. Tenang — pemotongan & render klip tetap berjalan normal.");
            } else if (code === 100) {
              setEmbedError("Video tidak tersedia untuk pratinjau embed. Render tetap dapat dicoba melalui backend.");
            } else {
              setEmbedError("Pratinjau YouTube gagal dimuat. Kamu tetap bisa mengatur waktu dan merender klip.");
            }
          },
        },
      });
    });

    return () => {
      cancelled = true;
      try {
        playerRef.current?.destroy?.();
      } catch {
        /* ignore */
      }
      playerRef.current = null;
      readyRef.current = false;
    };
  }, [result?.id, registerSeek]);

  // Poll playback time to drive the playhead, transport state, and optional clip auto-loop.
  useEffect(() => {
    const id = window.setInterval(() => {
      const p = playerRef.current;
      if (!readyRef.current || !p?.getCurrentTime) return;
      try {
        const t = p.getCurrentTime() || 0;
        const isPlaying = p.getPlayerState?.() === 1;
        usePlayer.getState().setTime(t);
        usePlayer.getState().setDuration(p.getDuration() || 0);
        setPlaying(isPlaying);

        const cur = selectedRef.current;
        if (isPlaying && loopClipRef.current && cur && t >= cur.end_time - 0.1) {
          const now = Date.now();
          if (now - lastLoopSeekRef.current > 1000) {
            lastLoopSeekRef.current = now;
            p.seekTo?.(cur.start_time, true);
          }
        }
      } catch {
        /* ignore */
      }
    }, 200);
    return () => window.clearInterval(id);
  }, []);

  // Seek the player only when switching to a different clip (not on every drag pixel).
  useEffect(() => {
    if (selectedRank == null || !readyRef.current || selectedStartRef.current == null) return;
    usePlayer.getState().seek(selectedStartRef.current);
  }, [selectedRank]);

  const onBandPointerMove = useCallback(
    (e: RPointerEvent) => {
      if (!dragging.current || !stageRef.current) return;
      const rect = stageRef.current.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width;
      const cx = (px - BAND / 2) / (1 - BAND);
      setCropX(cx);
    },
    [setCropX]
  );

  const onSubPointerMove = useCallback(
    (e: RPointerEvent) => {
      if (!subDragging.current || !stageRef.current) return;
      const rect = stageRef.current.getBoundingClientRect();
      const fromBottom = (rect.bottom - e.clientY) / rect.height;
      setSubtitlePosition(Math.round(fromBottom * 100) / 100);
    },
    [setSubtitlePosition]
  );

  const togglePlay = () => {
    const p = playerRef.current;
    if (!p?.playVideo) return;
    try {
      if (playing) {
        p.pauseVideo?.();
        setPlaying(false);
      } else {
        p.playVideo?.();
        setPlaying(true);
      }
    } catch {
      /* not ready */
    }
  };

  const jump = (delta: number) => {
    const p = playerRef.current;
    if (!p?.seekTo) return;
    try {
      p.seekTo(Math.max(0, (p.getCurrentTime() || 0) + delta), true);
    } catch {
      /* not ready */
    }
  };

  if (!result) return null;

  const vertical = mode !== "original";
  const bandLeftPct = vertical ? (mode === "crop" ? (1 - BAND) * cropX * 100 : 50 - (BAND * 100) / 2) : 0;

  return (
    <section className="card shrink-0 overflow-hidden" aria-labelledby="preview-heading">
      <div className="flex items-center justify-between gap-3 border-b border-edge/80 px-3.5 py-2.5">
        <h2 id="preview-heading" className="flex items-center gap-1.5 panel-title">
          <MonitorPlay className="h-3.5 w-3.5 text-accent" />
          Pratinjau sumber
        </h2>
        <div className="flex items-center gap-1.5">
          {vertical && (
            <button
              type="button"
              onClick={() => setShowSafeZone(!showSafeZone)}
              aria-pressed={showSafeZone}
              className={`btn btn-sm px-2 ${
                showSafeZone ? "border-warn/50 bg-warn/10 text-warn" : "btn-quiet text-muted"
              }`}
              title="Tampilkan batas aman UI TikTok / Reels / Shorts"
            >
              <Shield className="h-3 w-3" /> Safe zone
            </button>
          )}
          <span className="chip chip-mute">{MODE_LABEL[mode]}</span>
          <span className="chip chip-mute font-mono">{vertical ? "9:16" : "16:9"}</span>
        </div>
      </div>

      <div
        ref={stageRef}
        className="relative aspect-video w-full overflow-hidden bg-black"
        role="group"
        aria-label={
          mode === "crop"
            ? "Pratinjau video. Geser bingkai hijau untuk memilih fokus crop."
            : "Pratinjau video sumber."
        }
      >
        <div className="absolute inset-0 [&>iframe]:h-full [&>iframe]:w-full">
          <div ref={hostRef} className="h-full w-full" />
        </div>

        {embedError && (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-base/90 p-6 text-center">
            <p className="max-w-md text-[12px] leading-relaxed text-warn">{embedError}</p>
          </div>
        )}

        {vertical && (
          <div className="pointer-events-none absolute inset-0">
            <div
              className="absolute left-0 top-0 h-full bg-black/55"
              style={{ width: `${bandLeftPct}%` }}
            />
            <div
              className="absolute right-0 top-0 h-full bg-black/55"
              style={{ width: `${Math.max(0, 100 - bandLeftPct - BAND * 100)}%` }}
            />
            <div
              className={`absolute top-0 h-full ${
                mode === "crop" ? "border-x border-neon/80" : "border-x border-dashed border-white/40"
              }`}
              style={{ width: `${BAND * 100}%`, left: `${bandLeftPct}%` }}
            >
              {mode === "crop" ? (
                <div
                  className="pointer-events-auto absolute left-1/2 top-2 flex h-6 -translate-x-1/2 cursor-ew-resize items-center gap-1 rounded border border-neon/60 bg-[#04140d]/90 px-1.5 text-[10px] font-medium text-neon shadow-pop"
                  onPointerDown={(e) => {
                    dragging.current = true;
                    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
                  }}
                  onPointerMove={onBandPointerMove}
                  onPointerUp={(e) => {
                    dragging.current = false;
                    (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
                  }}
                >
                  <Crop className="h-2.5 w-2.5" />
                  geser fokus
                </div>
              ) : (
                <span className="absolute left-1/2 top-2 -translate-x-1/2 whitespace-nowrap rounded bg-black/65 px-1.5 py-0.5 text-[10px] text-white/70">
                  area 9:16
                </span>
              )}

              {showSafeZone && (
                <div className="pointer-events-none absolute inset-0">
                  <div className="absolute inset-x-0 top-0 flex h-[12%] items-center justify-center border-b border-dashed border-warn/60 bg-warn/15 text-[8px] font-medium uppercase tracking-wider text-warn/90">
                    area atas
                  </div>
                  <div className="absolute bottom-[20%] right-0 flex h-[45%] w-[18%] items-center justify-center border-l border-dashed border-warn/60 bg-warn/15 text-center text-[8px] font-medium text-warn/90">
                    tombol
                  </div>
                  <div className="absolute inset-x-0 bottom-0 flex h-[20%] items-center justify-center border-t border-dashed border-warn/60 bg-warn/15 text-[8px] font-medium uppercase tracking-wider text-warn/90">
                    caption / UI bawah
                  </div>
                </div>
              )}

              {subtitles && (
                <div
                  className={`pointer-events-none absolute inset-x-2 flex ${
                    subtitleAlign === "left"
                      ? "justify-start"
                      : subtitleAlign === "right"
                        ? "justify-end"
                        : "justify-center"
                  }`}
                  style={{ bottom: `${subtitlePosition * 100}%` }}
                >
                  <button
                    type="button"
                    onPointerDown={(e) => {
                      e.stopPropagation();
                      subDragging.current = true;
                      (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
                    }}
                    onPointerMove={onSubPointerMove}
                    onPointerUp={(e) => {
                      e.stopPropagation();
                      subDragging.current = false;
                      (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
                    }}
                    className={`pointer-events-auto cursor-ns-resize select-none rounded px-2 py-0.5 font-bold leading-tight shadow-pop transition-colors ${
                      subtitleStyle === "box"
                        ? "bg-black/75 uppercase text-white"
                        : subtitleStyle === "bold"
                          ? "uppercase text-yellow-300 [text-shadow:0_1px_3px_rgba(0,0,0,0.95)]"
                          : subtitleStyle === "karaoke"
                            ? "text-white [text-shadow:0_1px_3px_rgba(0,0,0,0.95)]"
                            : "text-white [text-shadow:0_1px_2px_rgba(0,0,0,0.9)]"
                    }`}
                    style={{ fontSize: `${Math.round(12 * subtitleScale)}px` }}
                    title="Geser atas/bawah untuk atur posisi subtitle"
                  >
                    {subtitleStyle === "karaoke" ? (
                      <>
                        <span className="text-accent">Contoh</span> subtitle
                      </>
                    ) : (
                      "Contoh subtitle"
                    )}
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {!vertical && subtitles && (
          <div
            className={`pointer-events-none absolute inset-x-6 flex ${
              subtitleAlign === "left"
                ? "justify-start"
                : subtitleAlign === "right"
                  ? "justify-end"
                  : "justify-center"
            }`}
            style={{ bottom: `${subtitlePosition * 100}%` }}
          >
            <button
              type="button"
              onPointerDown={(e) => {
                e.stopPropagation();
                subDragging.current = true;
                (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
              }}
              onPointerMove={onSubPointerMove}
              onPointerUp={(e) => {
                e.stopPropagation();
                subDragging.current = false;
                (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
              }}
              className={`pointer-events-auto cursor-ns-resize select-none rounded px-2.5 py-0.5 font-bold leading-tight shadow-pop ${
                subtitleStyle === "box"
                  ? "bg-black/75 uppercase text-white"
                  : subtitleStyle === "bold"
                    ? "uppercase text-yellow-300 [text-shadow:0_1px_3px_rgba(0,0,0,0.95)]"
                    : "text-white [text-shadow:0_1px_3px_rgba(0,0,0,0.95)]"
              }`}
              style={{ fontSize: `${Math.round(14 * subtitleScale)}px` }}
              title="Geser atas/bawah untuk atur posisi subtitle"
            >
              {subtitleStyle === "karaoke" ? (
                <>
                  <span className="text-accent">Contoh</span> subtitle
                </>
              ) : (
                "Contoh subtitle"
              )}
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-edge/80 bg-panel/60 px-3.5 py-2.5">
        <button
          type="button"
          onClick={togglePlay}
          className="btn btn-ghost btn-icon"
          aria-label={playing ? "Jeda" : "Putar"}
          title={playing ? "Jeda" : "Putar"}
        >
          {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
        </button>
        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => jump(-2)}
            className="btn btn-quiet btn-icon"
            aria-label="Mundur 2 detik"
            title="Mundur 2 detik"
          >
            <SkipBack className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => jump(2)}
            className="btn btn-quiet btn-icon"
            aria-label="Maju 2 detik"
            title="Maju 2 detik"
          >
            <SkipForward className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setLoopClip(!loopClip)}
            aria-pressed={loopClip}
            className={`btn btn-sm px-2 ${
              loopClip ? "border-neon/40 bg-neon/[0.08] text-neon" : "btn-quiet text-muted"
            }`}
            title="Ulangi klip terpilih secara otomatis saat mencapai akhir"
          >
            <Repeat className="h-3 w-3" /> Loop
          </button>
        </div>

        <span className="font-mono text-[11px] tnum text-muted">
          <span className="text-ink">{fmtTimePrecise(currentTime)}</span>
          <span className="px-1 text-dim">/</span>
          {fmtTime(duration || result.duration)}
        </span>

        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            disabled={!selected}
            onClick={() => selected && setClipWindow(selected.rank, Math.min(currentTime, selected.end_time - 2), selected.end_time)}
            className="btn btn-ghost btn-sm"
            title="Jadikan posisi playhead titik awal klip terpilih"
          >
            <CornerDownLeft className="h-3 w-3" /> Mulai di sini
          </button>
          <button
            type="button"
            disabled={!selected}
            onClick={() => selected && setClipWindow(selected.rank, selected.start_time, Math.max(currentTime, selected.start_time + 2))}
            className="btn btn-ghost btn-sm"
            title="Jadikan posisi playhead titik akhir klip terpilih"
          >
            <CornerDownLeft className="h-3 w-3" /> Selesai di sini
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 text-[11px] text-dim">
        {selected ? (
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-accent" />
            <span className="text-muted">Klip #{selected.rank}</span>
            <span className="font-mono tnum text-ink">
              {fmtTime(selected.start_time)} → {fmtTime(selected.end_time)}
            </span>
            <span className="font-mono tnum">· {selected.duration.toFixed(1)} s</span>
          </span>
        ) : (
          <span>Belum ada klip terpilih.</span>
        )}
        <span>
          {mode === "crop"
            ? `Fokus ${(cropX * 100).toFixed(0)}% · bingkai hijau = hasil akhir`
            : vertical
              ? "Area terang = hasil akhir 9:16"
              : "Video diekspor tanpa reframing"}
        </span>
      </div>
    </section>
  );
}