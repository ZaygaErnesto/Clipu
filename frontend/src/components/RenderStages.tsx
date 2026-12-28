export interface RenderStep {
  label: string;
  hint: string;
}

/** Five stages the render worker actually reports, in pipeline order. */
export const RENDER_STEPS: RenderStep[] = [
  { label: "Antre", hint: "Menunggu slot render" },
  { label: "Unduh", hint: "Mengambil segmen sumber" },
  { label: "Fokus", hint: "Framing, crop, dan skala" },
  { label: "Teks", hint: "Subtitle dan penempatan" },
  { label: "Render", hint: "Encode MP4 final" },
];

type Status = "idle" | "running" | "done" | "error";

const STAGE_LABELS: Record<string, string> = {
  queued: "Antre",
  mengantre: "Antre",
  downloading: "Unduh",
  smart_crop: "Fokus",
  subtitles: "Teks",
  rendering: "Render",
  done: "Selesai",
};

export function stageLabel(stage: string): string {
  return STAGE_LABELS[stage] ?? (stage || "Menunggu");
}

/** Map a backend stage string (or raw percent) to a zero-based step index. */
export function stageIndex(stage: string, percent: number, status: Status): number {
  if (status === "done") return RENDER_STEPS.length;
  if (status === "idle") return 0;

  const known: Record<string, number> = {
    queued: 0,
    mengantre: 0,
    downloading: 1,
    smart_crop: 2,
    subtitles: 3,
    rendering: 4,
  };
  if (stage in known) return known[stage];

  if (percent < 5) return 0;
  if (percent < 45) return 1;
  if (percent < 52) return 2;
  if (percent < 60) return 3;
  return 4;
}

export default function StageStrip({
  stage,
  percent,
  status,
  variant = "compact",
}: {
  stage: string;
  percent: number;
  status: Status;
  variant?: "compact" | "full";
}) {
  const active = stageIndex(stage, percent, status);
  const current = RENDER_STEPS[Math.min(active, RENDER_STEPS.length - 1)];
  const failed = status === "error";

  return (
    <div
      className="w-full"
      role="progressbar"
      aria-label="Tahap render"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(percent)}
      aria-valuetext={`${current.label} · ${percent.toFixed(0)}%`}
    >
      <ol className="flex items-start gap-1">
        {RENDER_STEPS.map((step, i) => {
          const complete = active > i;
          const running = active === i && status === "running";
          const bad = failed && active === i;
          return (
            <li key={step.label} className="flex min-w-0 flex-1 flex-col gap-1" title={step.hint}>
              <span
                className={`h-1 rounded-full transition-colors duration-200 ${
                  bad ? "bg-danger" : complete ? "bg-neon" : running ? "bg-accent" : "bg-raised"
                }`}
                aria-hidden="true"
              />
              {variant === "full" && (
                <span
                  className={`truncate text-[10px] leading-none ${
                    bad
                      ? "text-danger"
                      : complete
                        ? "text-neon"
                        : running
                          ? "text-ink"
                          : "text-dim"
                  }`}
                  aria-current={running ? "step" : undefined}
                >
                  {step.label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {variant === "compact" && (
        <p className="mt-1 truncate text-[10px] leading-none text-dim">
          {failed ? "gagal" : status === "done" ? "selesai" : current.label}
        </p>
      )}
    </div>
  );
}
