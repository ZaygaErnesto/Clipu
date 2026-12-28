import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api } from "./api";
import type {
  AnalyzeResult,
  ClipCandidate,
  FramingMode,
  PublishPrivacy,
  Resolution,
  SubtitleAlign,
  SubtitleCue,
  SubtitleLanguage,
  SubtitleStyle,
  WhisperDevice,
  WhisperModel,
} from "./types";

export interface ClipWindow {
  start: number;
  end: number;
}

/** One analyzed video, kept so the rail can reopen it without a backend job store. */
export interface SessionSummary {
  id: string;
  url: string;
  title: string;
  clipCount: number;
  analyzedAt: number;
  fallback: boolean;
}

interface StudioState {
  url: string;
  clips: number;
  duration: number;
  align: boolean;
  mode: FramingMode;
  resolution: Resolution;
  cropX: number;
  snap: boolean;
  subtitles: boolean;
  subtitleStyle: SubtitleStyle;
  subtitlePosition: number;
  subtitleAlign: SubtitleAlign;
  subtitleScale: number;
  subtitleLanguage: SubtitleLanguage;
  whisperModel: WhisperModel;
  whisperDevice: WhisperDevice;
  subtitleOverrides: Record<number, SubtitleCue[]>;
  loopClip: boolean;
  showSafeZone: boolean;
  smartCrop: boolean;
  wordLevel: boolean;
  autoPrepare: boolean;
  autoUpload: boolean;
  publishPrivacy: PublishPrivacy;
  publishHashtags: string;
  publishCredit: boolean;
  publishUseAi: boolean;

  result: AnalyzeResult | null;
  selectedRank: number | null;
  /** Manual start/end edits, keyed by clip rank. Overrides analysis output. */
  overrides: Record<number, ClipWindow>;
  /** Settings snapshot used by the last successful analysis. */
  analyzedWith: { duration: number; align: boolean } | null;
  /** URL that produced the current result. Renders must use this, not the edited input. */
  analyzedUrl: string | null;
  /** Recently analyzed videos, newest first, capped at 20. */
  sessions: SessionSummary[];
  loading: boolean;
  error: string | null;

  setUrl: (url: string) => void;
  setClips: (n: number) => void;
  setDuration: (n: number) => void;
  setAlign: (v: boolean) => void;
  setMode: (m: FramingMode) => void;
  setResolution: (r: Resolution) => void;
  setCropX: (v: number) => void;
  setSnap: (v: boolean) => void;
  setSubtitles: (v: boolean) => void;
  setSubtitleStyle: (v: SubtitleStyle) => void;
  setSubtitlePosition: (v: number) => void;
  setSubtitleAlign: (v: SubtitleAlign) => void;
  setSubtitleScale: (v: number) => void;
  setSubtitleLanguage: (v: SubtitleLanguage) => void;
  setWhisperModel: (v: WhisperModel) => void;
  setWhisperDevice: (v: WhisperDevice) => void;
  setClipSubtitles: (rank: number, cues: SubtitleCue[]) => void;
  clearClipSubtitles: (rank: number) => void;
  setLoopClip: (v: boolean) => void;
  setShowSafeZone: (v: boolean) => void;
  addManualClip: (start?: number) => void;
  removeManualClip: (rank: number) => void;
  setSmartCrop: (v: boolean) => void;
  setWordLevel: (v: boolean) => void;
  setAutoPrepare: (v: boolean) => void;
  setAutoUpload: (v: boolean) => void;
  setPublishPrivacy: (v: PublishPrivacy) => void;
  setPublishHashtags: (v: string) => void;
  setPublishCredit: (v: boolean) => void;
  setPublishUseAi: (v: boolean) => void;
  selectClip: (rank: number) => void;
  setClipWindow: (rank: number, start: number, end: number) => void;
  resetClip: (rank: number) => void;

  analyze: () => Promise<void>;
  clearError: () => void;
  resetWorkspace: () => void;
  effectiveClips: () => ClipCandidate[];
  effectiveClip: (rank: number) => ClipCandidate | null;
  selectedClip: () => ClipCandidate | null;
}

/** Snap a time to the nearest sentence mark within `tol` seconds, else return it unchanged. */
export function snapTime(t: number, marks: number[], tol: number): number {
  let best = t;
  let bestDiff = tol;
  for (const m of marks) {
    const d = Math.abs(m - t);
    if (d < bestDiff) {
      bestDiff = d;
      best = m;
    }
  }
  return Math.round(best * 10) / 10;
}

export const useStudio = create<StudioState>()(persist((set, get) => ({
  url: "",
  clips: 3,
  duration: 45,
  align: true,
  mode: "blur",
  resolution: "1080x1920",
  cropX: 0.5,
  snap: true,
  subtitles: false,
  subtitleStyle: "karaoke",
  subtitlePosition: 0.12,
  subtitleAlign: "center",
  subtitleScale: 1.0,
  subtitleLanguage: "id",
  whisperModel: "small",
  whisperDevice: "auto",
  subtitleOverrides: {},
  loopClip: true,
  showSafeZone: false,
  smartCrop: false,
  wordLevel: false,
  autoPrepare: false,
  autoUpload: false,
  publishPrivacy: "private",
  publishHashtags: "#Shorts",
  publishCredit: true,
  publishUseAi: false,

  result: null,
  selectedRank: null,
  overrides: {},
  analyzedWith: null,
  analyzedUrl: null,
  sessions: [],
  loading: false,
  error: null,

  setUrl: (url) => set({ url }),
  setClips: (clips) => set({ clips }),
  setDuration: (duration) => set({ duration }),
  setAlign: (align) => set({ align }),
  setMode: (mode) => set({ mode }),
  setResolution: (resolution) => set({ resolution }),
  setCropX: (cropX) => set({ cropX: Math.min(Math.max(cropX, 0), 1) }),
  setSnap: (snap) => set({ snap }),
  setSubtitles: (subtitles) => set({ subtitles }),
  setSubtitleStyle: (subtitleStyle) => set({ subtitleStyle }),
  setSubtitlePosition: (subtitlePosition) => set({ subtitlePosition: Math.min(Math.max(subtitlePosition, 0.02), 0.85) }),
  setSubtitleAlign: (subtitleAlign) => set({ subtitleAlign }),
  setSubtitleScale: (subtitleScale) => set({ subtitleScale: Math.min(Math.max(subtitleScale, 0.6), 1.6) }),
  setSubtitleLanguage: (subtitleLanguage) => set({ subtitleLanguage }),
  setWhisperModel: (whisperModel) => set({ whisperModel }),
  setWhisperDevice: (whisperDevice) => set({ whisperDevice }),
  setClipSubtitles: (rank, cues) => set((s) => ({ subtitleOverrides: { ...s.subtitleOverrides, [rank]: cues } })),
  clearClipSubtitles: (rank) =>
    set((s) => {
      const next = { ...s.subtitleOverrides };
      delete next[rank];
      return { subtitleOverrides: next };
    }),
  setLoopClip: (loopClip) => set({ loopClip }),
  setShowSafeZone: (showSafeZone) => set({ showSafeZone }),
  addManualClip: (start = 0) =>
    set((s) => {
      if (!s.result) return s;
      const totalDur = s.result.duration || 0;
      if (totalDur <= 2) return s;
      const maxRank = s.result.clips.reduce((acc, c) => Math.max(acc, c.rank), 0);
      const nextRank = maxRank + 1;
      const sTime = Math.round(Math.max(0, Math.min(start, totalDur - 2)) * 10) / 10;
      const eTime = Math.round(Math.min(totalDur, sTime + s.duration) * 10) / 10;
      const clip: ClipCandidate = {
        rank: nextRank,
        peak_time: sTime,
        score: 0,
        start_time: sTime,
        end_time: Math.max(sTime + 2, eTime),
        duration: Math.round(Math.max(2, eTime - sTime) * 100) / 100,
        manual: true,
        is_aligned: false,
      };
      return {
        result: { ...s.result, clips: [...s.result.clips, clip] },
        selectedRank: nextRank,
      };
    }),
  removeManualClip: (rank) =>
    set((s) => {
      if (!s.result) return s;
      const remaining = s.result.clips.filter((c) => c.rank !== rank);
      const nextOverrides = { ...s.overrides };
      delete nextOverrides[rank];
      const nextSubOverrides = { ...s.subtitleOverrides };
      delete nextSubOverrides[rank];
      const nextSelected =
        s.selectedRank === rank
          ? remaining.length > 0
            ? remaining[0].rank
            : null
          : s.selectedRank;
      return {
        result: { ...s.result, clips: remaining },
        overrides: nextOverrides,
        subtitleOverrides: nextSubOverrides,
        selectedRank: nextSelected,
      };
    }),
  setSmartCrop: (smartCrop) => set({ smartCrop }),
  setWordLevel: (wordLevel) => set({ wordLevel }),
  setAutoPrepare: (autoPrepare) => set({ autoPrepare }),
  setAutoUpload: (autoUpload) => set((s) => ({ autoUpload, autoPrepare: autoUpload ? true : s.autoPrepare })),
  setPublishPrivacy: (publishPrivacy) => set({ publishPrivacy }),
  setPublishHashtags: (publishHashtags) => set({ publishHashtags }),
  setPublishCredit: (publishCredit) => set({ publishCredit }),
  setPublishUseAi: (publishUseAi) => set({ publishUseAi }),
  selectClip: (rank) => set({ selectedRank: rank }),

  setClipWindow: (rank, start, end) =>
    set((s) => {
      const dur = s.result?.duration ?? 0;
      const marks = s.result?.sentence_marks ?? [];
      let a = Math.max(0, Math.min(start, dur));
      let b = Math.max(0, Math.min(end, dur));
      if (s.snap && marks.length) {
        a = snapTime(a, marks, 0.6);
        b = snapTime(b, marks, 0.6);
      }
      if (b - a < 2) b = Math.min(dur, a + 2);
      return { overrides: { ...s.overrides, [rank]: { start: a, end: b } } };
    }),

  resetClip: (rank) =>
    set((s) => {
      const next = { ...s.overrides };
      delete next[rank];
      return { overrides: next };
    }),

  analyze: async () => {
    const { url, duration, align } = get();
    if (!url.trim()) {
      set({ error: "Masukkan URL YouTube terlebih dahulu." });
      return;
    }
    set({ loading: true, error: null, result: null, analyzedUrl: null, selectedRank: null, overrides: {}, subtitleOverrides: {} });
    try {
      const result = await api.analyze({ url, clips: null, duration, align });
      const session: SessionSummary = {
        id: result.id || url,
        url,
        title: result.title || "Tanpa judul",
        clipCount: result.clips.length,
        analyzedAt: Date.now(),
        fallback: !result.has_heatmap,
      };
      const topRank = result.clips.length > 0 ? Math.min(...result.clips.map((c) => c.rank)) : null;
      set((s) => ({
        result,
        analyzedUrl: url,
        analyzedWith: { duration, align },
        loading: false,
        selectedRank: topRank,
        sessions: [session, ...s.sessions.filter((x) => x.id !== session.id)].slice(0, 20),
      }));
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      set({
        loading: false,
        analyzedWith: null,
        analyzedUrl: null,
        error: message.includes("Failed to fetch")
          ? "Backend tidak merespons. Jalankan server lalu coba lagi."
          : message,
      });
    }
  },

  clearError: () => set({ error: null }),

  resetWorkspace: () =>
    set({
      url: "",
      result: null,
      selectedRank: null,
      overrides: {},
      subtitleOverrides: {},
      analyzedWith: null,
      analyzedUrl: null,
      loading: false,
      error: null,
    }),

  effectiveClips: () => {
    const { result, overrides } = get();
    if (!result) return [];
    return result.clips.map((c) => {
      const o = overrides[c.rank];
      if (!o) return c;
      return { ...c, start_time: o.start, end_time: o.end, duration: Math.round((o.end - o.start) * 100) / 100 };
    });
  },

  effectiveClip: (rank) => get().effectiveClips().find((c) => c.rank === rank) ?? null,

  selectedClip: () => {
    const { selectedRank } = get();
    if (selectedRank == null) return null;
    return get().effectiveClip(selectedRank);
  },
}), {
  name: "clipu-studio",
  version: 1,
  // Persist analysis and settings so a refresh keeps the workspace; transient
  // request state (loading / error) is reset. Functions are dropped by JSON.
  partialize: (s) => ({ ...s, loading: false, error: null }),
}));
