import { useEffect, useMemo, useState } from "react";
import { CornerDownLeft, Play, RotateCcw, Scissors, Timer } from "lucide-react";
import { useStudio } from "../store";
import { usePlayer } from "../player";
import { fmtTimePrecise, parseTime } from "../utils";

function TimeInput({
  label,
  value,
  min,
  max,
  onCommit,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onCommit: (t: number) => void;
}) {
  const [draft, setDraft] = useState(fmtTimePrecise(value));
  const [editing, setEditing] = useState(false);
  const [invalid, setInvalid] = useState(false);

  useEffect(() => {
    if (!editing) setDraft(fmtTimePrecise(value));
  }, [value, editing]);

  const commit = () => {
    const parsed = parseTime(draft);
    setEditing(false);
    setInvalid(false);
    if (parsed == null) {
      setDraft(fmtTimePrecise(value));
      return;
    }
    const next = Math.min(max, Math.max(min, parsed));
    setDraft(fmtTimePrecise(next));
    if (Math.abs(next - value) > 0.001) onCommit(next);
  };

  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] font-medium uppercase tracking-[0.1em] text-dim">{label}</span>
      <input
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value);
          setInvalid(parseTime(e.target.value) == null);
        }}
        onFocus={(e) => {
          setEditing(true);
          e.currentTarget.select();
        }}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            e.currentTarget.blur();
          }
          if (e.key === "Escape") {
            setDraft(fmtTimePrecise(value));
            setInvalid(false);
            e.currentTarget.blur();
          }
        }}
        inputMode="decimal"
        spellCheck={false}
        aria-label={`${label} klip (mm:ss.d)`}
        aria-invalid={invalid}
        className={`field-mono w-full ${invalid ? "border-danger/70 ring-2 ring-danger/20" : ""}`}
      />
    </label>
  );
}

function Nudge({ amount, onNudge }: { amount: number; onNudge: (delta: number) => void }) {
  const label = amount > 0 ? `+${amount % 1 === 0 ? amount : amount.toFixed(1)}` : `−${Math.abs(amount)}`;
  return (
    <button
      type="button"
      onClick={() => onNudge(amount)}
      className="h-6 min-w-[30px] rounded border border-edge bg-raised/70 px-1 font-mono text-[11px] tnum text-muted transition hover:border-edgeStrong hover:bg-raised hover:text-ink"
      aria-label={`Geser ${label} detik`}
    >
      {label}
    </button>
  );
}

export default function TrimBar() {
  const result = useStudio((s) => s.result);
  const selectedRank = useStudio((s) => s.selectedRank);
  const overrides = useStudio((s) => s.overrides);
  const setClipWindow = useStudio((s) => s.setClipWindow);
  const resetClip = useStudio((s) => s.resetClip);
  const snap = useStudio((s) => s.snap);
  const setSnap = useStudio((s) => s.setSnap);
  const currentTime = usePlayer((s) => s.currentTime);
  const seek = usePlayer((s) => s.seek);

  const clip = useMemo(() => {
    if (!result || selectedRank == null) return null;
    const base = result.clips.find((c) => c.rank === selectedRank);
    if (!base) return null;
    const o = overrides[selectedRank];
    if (!o) return base;
    return { ...base, start_time: o.start, end_time: o.end, duration: Math.round((o.end - o.start) * 100) / 100 };
  }, [result, selectedRank, overrides]);

  if (!result) return null;

  if (!clip) {
    return (
      <section className="card flex items-center gap-3 p-3.5 text-[12px] text-muted">
        <Scissors className="h-4 w-4 shrink-0 text-dim" />
        Pilih klip di daftar untuk merapikan titik potong.
      </section>
    );
  }

  const duration = result.duration;
  const nudge = (which: "start" | "end", delta: number) => {
    if (which === "start") setClipWindow(clip.rank, clip.start_time + delta, clip.end_time);
    else setClipWindow(clip.rank, clip.start_time, clip.end_time + delta);
  };
  const edited = Boolean(overrides[clip.rank]);

  return (
    <section className="card p-4" aria-labelledby="trim-heading">
      <div className="flex items-center justify-between gap-3">
        <h2 id="trim-heading" className="flex items-center gap-1.5 panel-title">
          <Scissors className="h-3.5 w-3.5 text-accent" />
          Rapikan klip #{clip.rank}
        </h2>
        <div className="flex items-center gap-2">
          <span className="chip chip-mute font-mono">{clip.duration.toFixed(1)} s</span>
          {edited && (
            <button
              type="button"
              onClick={() => resetClip(clip.rank)}
              className="btn btn-quiet btn-sm text-warn hover:text-warn"
              title="Kembalikan ke rekomendasi analisis"
            >
              <RotateCcw className="h-3 w-3" /> Reset
            </button>
          )}
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-edge bg-base/40 p-2.5">
          <div className="flex items-end gap-2">
            <div className="w-[92px] shrink-0">
              <TimeInput
                label="Mulai"
                value={clip.start_time}
                min={0}
                max={clip.end_time - 2}
                onCommit={(t) => setClipWindow(clip.rank, t, clip.end_time)}
              />
            </div>
            <div className="flex flex-1 flex-wrap gap-1 pb-0.5">
              {[-1, -0.1, 0.1, 1].map((d) => (
                <Nudge key={d} amount={d} onNudge={(delta) => nudge("start", delta)} />
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setClipWindow(clip.rank, Math.min(currentTime, clip.end_time - 2), clip.end_time)}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-md border border-accent/35 bg-accent/[0.08] px-2 py-1.5 text-[11px] font-medium text-accentSoft transition hover:bg-accent/[0.14]"
          >
            <CornerDownLeft className="h-3 w-3" /> Set mulai di playhead
          </button>
        </div>

        <div className="rounded-lg border border-edge bg-base/40 p-2.5">
          <div className="flex items-end gap-2">
            <div className="w-[92px] shrink-0">
              <TimeInput
                label="Selesai"
                value={clip.end_time}
                min={clip.start_time + 2}
                max={duration}
                onCommit={(t) => setClipWindow(clip.rank, clip.start_time, t)}
              />
            </div>
            <div className="flex flex-1 flex-wrap gap-1 pb-0.5">
              {[-1, -0.1, 0.1, 1].map((d) => (
                <Nudge key={d} amount={d} onNudge={(delta) => nudge("end", delta)} />
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setClipWindow(clip.rank, clip.start_time, Math.max(currentTime, clip.start_time + 2))}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-md border border-accent/35 bg-accent/[0.08] px-2 py-1.5 text-[11px] font-medium text-accentSoft transition hover:bg-accent/[0.14]"
          >
            <CornerDownLeft className="h-3 w-3" /> Set selesai di playhead
          </button>
        </div>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-dim">
        <span className="flex items-center gap-1.5">
          <Play className="h-3 w-3" />
          <button
            type="button"
            onClick={() => seek(clip.start_time)}
            className="font-medium text-muted underline decoration-edgeStrong underline-offset-2 transition hover:text-ink"
          >
            Putar dari awal klip
          </button>
        </span>
        <span className="flex items-center gap-1.5 font-mono tnum">
          <Timer className="h-3 w-3" />
          playhead {fmtTimePrecise(currentTime)}
          <button
            type="button"
            onClick={() => setSnap(!snap)}
            aria-pressed={snap}
            className={`ml-1 rounded border px-1.5 py-px font-sans text-[10px] transition ${
              snap
                ? "border-neon/40 bg-neon/[0.08] text-neon"
                : "border-edge text-dim hover:border-edgeStrong hover:text-muted"
            }`}
            title="Magnetkan titik potong ke batas kalimat"
          >
            snap {snap ? "on" : "off"}
          </button>
        </span>
      </div>
    </section>
  );
}