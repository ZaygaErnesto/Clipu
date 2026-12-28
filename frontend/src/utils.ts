export function fmtTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  const rem = s % 60;
  const mm = String(m % 60).padStart(2, "0");
  const ss = String(rem).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** Timecode with tenths — used wherever a cut can land between seconds. */
export function fmtTimePrecise(seconds: number): string {
  const t = Math.max(0, seconds);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = Math.floor(t % 60);
  const tenth = Math.floor((t * 10) % 10);
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}.${tenth}` : `${mm}:${ss}.${tenth}`;
}

/** Parse "83.5", "1:23.5" or "1:02:03" into seconds. Returns null when invalid. */
export function parseTime(value: string): number | null {
  const raw = value.trim().replace(",", ".");
  if (!raw) return null;
  const parts = raw.split(":");
  if (parts.length > 3) return null;
  let total = 0;
  for (const part of parts) {
    if (!/^\d*(\.\d*)?$/.test(part) || part === "" || part === ".") return null;
    total = total * 60 + Number(part);
  }
  return Number.isFinite(total) ? total : null;
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const CLIP_COLORS = [
  "#10B981",
  "#F59E0B",
  "#38BDF8",
  "#E879F9",
  "#FACC15",
  "#4ADE80",
  "#FB7185",
  "#A78BFA",
];

export function clipColor(rank: number): string {
  return CLIP_COLORS[(rank - 1) % CLIP_COLORS.length];
}