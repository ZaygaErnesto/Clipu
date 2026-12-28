import type { FormEvent } from "react";
import { ArrowRight, Loader2, Minus, Plus, RotateCw, X, Youtube } from "lucide-react";
import { useStudio } from "../store";
import { fmtTime } from "../utils";

function Stepper({
  label,
  value,
  min,
  max,
  step,
  suffix,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  suffix?: string;
  onChange: (n: number) => void;
}) {
  const clamp = (n: number) => Math.min(max, Math.max(min, n));
  return (
    <div className="flex h-8 items-center gap-1 rounded-md border border-edge bg-base px-1">
      <span className="pl-1.5 pr-1 text-[11px] font-medium text-muted">{label}</span>
      <button
        type="button"
        onClick={() => onChange(clamp(value - step))}
        disabled={value <= min}
        className="flex h-6 w-6 items-center justify-center rounded text-muted transition hover:bg-raised hover:text-ink disabled:opacity-30"
        aria-label={`${label} kurang`}
      >
        <Minus className="h-3.5 w-3.5" />
      </button>
      <output className="min-w-[34px] text-center font-mono text-[12px] tnum text-ink">
        {value}
        {suffix}
      </output>
      <button
        type="button"
        onClick={() => onChange(clamp(value + step))}
        disabled={value >= max}
        className="flex h-6 w-6 items-center justify-center rounded text-muted transition hover:bg-raised hover:text-ink disabled:opacity-30"
        aria-label={`${label} lebih`}
      >
        <Plus className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export default function TopBar() {
  const {
    url,
    setUrl,
    analyze,
    loading,
    result,
    duration,
    align,
    analyzedWith,
    analyzedUrl,
    setDuration,
    setAlign,
  } = useStudio();

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!loading) void analyze();
  };

  const urlDirty = Boolean(result && analyzedUrl && url.trim() !== analyzedUrl.trim());
  const settingsDirty =
    Boolean(result && analyzedWith) &&
    (analyzedWith!.duration !== duration || analyzedWith!.align !== align);
  const dirty = settingsDirty || urlDirty;

  return (
    <header className="relative z-20 shrink-0 border-b border-edge bg-panel/95 shadow-raise backdrop-blur">
      <div className="flex flex-wrap items-end justify-between gap-3 px-4 pb-2.5 pt-3">
        <div className="min-w-0">
          <h1 className="truncate text-[16px] font-semibold tracking-[-0.02em] text-ink">
            {result?.title ?? "ClipU Studio"}
          </h1>
          {result ? (
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              {result.uploader && <span className="chip chip-mute">{result.uploader}</span>}
              <span className="chip chip-mute">{fmtTime(result.duration)}</span>
              {!result.has_heatmap && <span className="chip chip-warn">fallback</span>}
              <span className="chip chip-mute">{result.clips.length} klip</span>
              {urlDirty && (
                <span
                  className="chip chip-warn"
                  title="Render tetap memakai video yang sudah dianalisis sampai kamu menganalisis ulang."
                >
                  URL berubah
                </span>
              )}
            </div>
          ) : (
            <p className="mt-0.5 text-[12px] text-muted">
              Tempel URL YouTube, deteksi semua momen ramai, lalu potong klip vertikal.
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-col gap-2 border-t border-edge/70 px-4 py-2.5 xl:flex-row xl:items-center">
        <form onSubmit={onSubmit} className="flex min-w-0 flex-1 gap-2">
          <div className="relative min-w-0 flex-1">
            <Youtube className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-dim" />
            <input
              id="clipu-url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Tempel URL YouTube — https://www.youtube.com/watch?v=…"
              aria-label="URL video YouTube"
              spellCheck={false}
              className="field h-9 pl-9 pr-9"
            />
            {url && (
              <button
                type="button"
                onClick={() => setUrl("")}
                className="absolute right-2 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded text-dim transition hover:bg-raised hover:text-ink"
                aria-label="Kosongkan URL"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          <button type="submit" disabled={loading} className="btn btn-primary h-9 shrink-0 px-4">
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4" />}
            {loading ? "Menganalisis…" : "Analisis video"}
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          <Stepper label="Durasi" value={duration} min={15} max={90} step={5} suffix="s" onChange={setDuration} />

          <label className="flex h-8 cursor-pointer items-center gap-2 rounded-md border border-edge bg-base px-2.5 text-[12px] text-muted">
            <input
              type="checkbox"
              checked={align}
              onChange={(e) => setAlign(e.target.checked)}
              className="switch"
              aria-label="Snap batas kalimat saat analisis"
            />
            Snap kalimat
          </label>

          {dirty && (
            <button
              type="button"
              onClick={() => void analyze()}
              disabled={loading}
              className="btn btn-ghost h-8 border-accent/40 text-accentSoft"
              title="Setelan analisis berubah — jalankan ulang"
            >
              <RotateCw className="h-3.5 w-3.5" /> Analisis ulang
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
