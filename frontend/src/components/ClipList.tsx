import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Archive,
  Captions,
  ChevronDown,
  ChevronUp,
  Download,
  Film,
  FolderOpen,
  Loader2,
  Play,
  Plus,
  RotateCw,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  TriangleAlert,
  X,
  Youtube,
} from "lucide-react";
import { api, subscribeProgress } from "../api";
import { useStudio } from "../store";
import { usePlayer } from "../player";
import { clipColor, fmtBytes, fmtTime } from "../utils";
import StageStrip, { stageLabel } from "./RenderStages";
import SubtitleEditorModal from "./SubtitleEditorModal";
import PublishQueueModal from "./PublishQueueModal";
import type { ClipFile, PublishItem, RenderResult, TaskState } from "../types";

interface RenderState {
  stage: string;
  percent: number;
  status: "idle" | "running" | "done" | "error";
  taskId?: string;
  filename?: string;
  url?: string;
  error?: string;
  previewing?: boolean;
  previewTaskId?: string;
  preview?: string;
  previewStage?: string;
  previewPercent?: number;
  previewError?: string;
}

const IDLE: RenderState = { stage: "", percent: 0, status: "idle" };

export default function ClipList() {
  const result = useStudio((s) => s.result);
  const overrides = useStudio((s) => s.overrides);
  const inputUrl = useStudio((s) => s.url);
  const analyzedUrl = useStudio((s) => s.analyzedUrl);
  const sourceUrl = analyzedUrl ?? inputUrl;
  const targetDuration = useStudio((s) => s.duration);
  const mode = useStudio((s) => s.mode);
  const resolution = useStudio((s) => s.resolution);
  const cropX = useStudio((s) => s.cropX);
  const subtitles = useStudio((s) => s.subtitles);
  const subtitleStyle = useStudio((s) => s.subtitleStyle);
  const subtitlePosition = useStudio((s) => s.subtitlePosition);
  const subtitleAlign = useStudio((s) => s.subtitleAlign);
  const subtitleScale = useStudio((s) => s.subtitleScale);
  const subtitleLanguage = useStudio((s) => s.subtitleLanguage);
  const whisperModel = useStudio((s) => s.whisperModel);
  const whisperDevice = useStudio((s) => s.whisperDevice);
  const subtitleOverrides = useStudio((s) => s.subtitleOverrides);
  const setClipSubtitles = useStudio((s) => s.setClipSubtitles);
  const clearClipSubtitles = useStudio((s) => s.clearClipSubtitles);
  const addManualClip = useStudio((s) => s.addManualClip);
  const removeManualClip = useStudio((s) => s.removeManualClip);
  const smartCrop = useStudio((s) => s.smartCrop);
  const wordLevel = useStudio((s) => s.wordLevel);
  const autoPrepare = useStudio((s) => s.autoPrepare);
  const autoUpload = useStudio((s) => s.autoUpload);
  const publishPrivacy = useStudio((s) => s.publishPrivacy);
  const publishHashtags = useStudio((s) => s.publishHashtags);
  const publishCredit = useStudio((s) => s.publishCredit);
  const publishUseAi = useStudio((s) => s.publishUseAi);
  const selectedRank = useStudio((s) => s.selectedRank);
  const selectClip = useStudio((s) => s.selectClip);
  const resetClip = useStudio((s) => s.resetClip);
  const seek = usePlayer((s) => s.seek);

  const [renders, setRenders] = useState<Record<number, RenderState>>({});
  const [editingRank, setEditingRank] = useState<number | null>(null);
  const [publishModalItemId, setPublishModalItemId] = useState<string | null>(null);
  const [publishModalOpen, setPublishModalOpen] = useState(false);
  const [preparingRank, setPreparingRank] = useState<number | null>(null);
  const [publishByRank, setPublishByRank] = useState<Record<number, PublishItem>>({});
  const [checkedRanks, setCheckedRanks] = useState<Set<number>>(new Set());
  const [sortBy, setSortBy] = useState<"score" | "time">("score");
  const [batch, setBatch] = useState<{
    active: boolean;
    percent: number;
    stage: string;
    taskId?: string;
    error?: string;
  }>({
    active: false,
    percent: 0,
    stage: "",
  });
  const [savedClips, setSavedClips] = useState<ClipFile[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyPreview, setHistoryPreview] = useState<string | null>(null);

  const unsubsRef = useRef<Map<string, () => void>>(new Map());

  const clearSubscriptions = useCallback(() => {
    for (const unsub of unsubsRef.current.values()) unsub();
    unsubsRef.current.clear();
  }, []);

  const trackSubscription = useCallback((key: string, unsub: () => void) => {
    unsubsRef.current.get(key)?.();
    unsubsRef.current.set(key, unsub);
  }, []);

  const dropSubscription = useCallback((key: string) => {
    unsubsRef.current.get(key)?.();
    unsubsRef.current.delete(key);
  }, []);

  const refreshSavedClips = useCallback(async () => {
    try {
      const data = await api.listClips();
      setSavedClips(data.clips ?? []);
    } catch {
      /* ignore transient health errors */
    }
  }, []);

  useEffect(() => {
    void refreshSavedClips();
  }, [refreshSavedClips]);

  // Reset per-clip render states and close active SSE streams when switching videos or unmounting.
  useEffect(() => {
    clearSubscriptions();
    setRenders({});
    setCheckedRanks(new Set());
    setPublishByRank({});
    setBatch({ active: false, percent: 0, stage: "" });
    return () => {
      clearSubscriptions();
    };
  }, [result?.id, clearSubscriptions]);

  const clips = useMemo(() => {
    if (!result) return [];
    const mapped = result.clips.map((c) => {
      const o = overrides[c.rank];
      if (!o) return c;
      return { ...c, start_time: o.start, end_time: o.end, duration: Math.round((o.end - o.start) * 100) / 100 };
    });
    return sortBy === "time"
      ? mapped.sort((a, b) => a.start_time - b.start_time)
      : mapped.sort((a, b) => a.rank - b.rank);
  }, [result, overrides, sortBy]);

  if (!result) return null;

  const patch = (rank: number, next: Partial<RenderState>) =>
    setRenders((prev) => ({ ...prev, [rank]: { ...(prev[rank] ?? IDLE), ...next } }));

  const applyBatchResults = (list?: RenderResult[]) => {
    if (!list || list.length === 0) return;
    const nextPub: Record<number, PublishItem> = {};
    for (const r of list) {
      if (r.rank != null && r.publish_item) {
        nextPub[r.rank] = r.publish_item;
      }
    }
    setRenders((prev) => {
      const next = { ...prev };
      for (const r of list) {
        if (r.rank == null) continue;
        if (r.error) {
          next[r.rank] = { ...(next[r.rank] ?? IDLE), status: "error", percent: 0, stage: "", error: r.error };
        } else if (r.url) {
          next[r.rank] = {
            ...(next[r.rank] ?? IDLE),
            status: "done",
            percent: 100,
            stage: "done",
            url: r.url,
            filename: r.filename,
            error: undefined,
          };
        }
      }
      return next;
    });
    if (Object.keys(nextPub).length > 0) {
      setPublishByRank((prev) => ({ ...prev, ...nextPub }));
    }
  };

  const renderOne = async (rank: number) => {
    const clip = clips.find((c) => c.rank === rank);
    if (!clip) return;
    patch(rank, { status: "running", percent: 0, stage: "mengantre", error: undefined, taskId: undefined });
    try {
      const { task_id } = await api.render({
        url: sourceUrl,
        clip: { start_time: clip.start_time, end_time: clip.end_time, rank },
        mode,
        resolution,
        title: result.title,
        crop_x: smartCrop ? null : cropX,
        subtitles,
        subtitle_style: subtitleStyle,
        smart_crop: smartCrop,
        word_level: wordLevel,
        download: "auto",
        subtitle_position: subtitlePosition,
        subtitle_align: subtitleAlign,
        subtitle_scale: subtitleScale,
        subtitle_language: subtitleLanguage,
        whisper_model: whisperModel,
        whisper_device: whisperDevice,
        custom_subtitles: subtitleOverrides[rank] ?? null,
        auto_prepare: autoPrepare,
        auto_upload: autoUpload,
        publish_privacy: publishPrivacy,
        publish_hashtags: publishHashtags,
        publish_credit: publishCredit,
        publish_use_ai: publishUseAi,
      });
      patch(rank, { taskId: task_id });
      const subKey = `render:${rank}`;
      const unsub = subscribeProgress(task_id, (task: TaskState) => {
        if (task.status === "error") {
          dropSubscription(subKey);
          patch(rank, { status: "error", taskId: undefined, error: task.error ?? "gagal" });
        } else if (task.status === "cancelled") {
          dropSubscription(subKey);
          patch(rank, { status: "idle", taskId: undefined, percent: 0, stage: "", error: undefined });
        } else if (task.status === "done") {
          dropSubscription(subKey);
          const r = task.result as RenderResult;
          patch(rank, { status: "done", taskId: undefined, percent: 100, stage: "done", url: r.url, filename: r.filename });
          if (r.publish_item) {
            setPublishByRank((prev) => ({ ...prev, [rank]: r.publish_item! }));
          }
          void refreshSavedClips();
        } else {
          patch(rank, { status: "running", percent: task.percent, stage: task.stage });
        }
      });
      trackSubscription(subKey, unsub);
    } catch (e) {
      patch(rank, { status: "error", taskId: undefined, error: e instanceof Error ? e.message : String(e) });
    }
  };

  const cancelOne = async (rank: number) => {
    const taskId = renders[rank]?.taskId;
    dropSubscription(`render:${rank}`);
    if (taskId) {
      try {
        await api.cancelTask(taskId);
      } catch {
        /* ignore if already finished */
      }
    }
    patch(rank, { status: "idle", taskId: undefined, percent: 0, stage: "" });
  };

  const previewOne = async (rank: number) => {
    const clip = clips.find((c) => c.rank === rank);
    if (!clip) return;
    patch(rank, {
      previewing: true,
      previewTaskId: undefined,
      previewStage: "mengantre",
      previewPercent: 0,
      previewError: undefined,
    });
    try {
      const { task_id } = await api.preview({
        url: sourceUrl,
        clip: { start_time: clip.start_time, end_time: clip.end_time, rank },
        mode,
        crop_x: smartCrop ? null : cropX,
        subtitles,
        subtitle_style: subtitleStyle,
        subtitle_position: subtitlePosition,
        subtitle_align: subtitleAlign,
        subtitle_scale: subtitleScale,
        smart_crop: smartCrop,
        word_level: wordLevel,
        download: "auto",
        subtitle_language: subtitleLanguage,
        whisper_model: whisperModel,
        whisper_device: whisperDevice,
        custom_subtitles: subtitleOverrides[rank] ?? null,
      });
      patch(rank, { previewTaskId: task_id });
      const subKey = `preview:${rank}`;
      const unsub = subscribeProgress(task_id, (task: TaskState) => {
        if (task.status === "error") {
          dropSubscription(subKey);
          patch(rank, { previewing: false, previewTaskId: undefined, previewError: task.error ?? "pratinjau gagal" });
        } else if (task.status === "cancelled") {
          dropSubscription(subKey);
          patch(rank, { previewing: false, previewTaskId: undefined, previewPercent: 0, previewStage: "" });
        } else if (task.status === "done") {
          dropSubscription(subKey);
          const r = task.result as RenderResult;
          patch(rank, { previewing: false, previewTaskId: undefined, previewPercent: 100, preview: r.url });
        } else {
          patch(rank, { previewing: true, previewStage: task.stage, previewPercent: task.percent });
        }
      });
      trackSubscription(subKey, unsub);
    } catch (e) {
      patch(rank, { previewing: false, previewTaskId: undefined, previewError: e instanceof Error ? e.message : String(e) });
    }
  };

  const renderBatch = async (subset = clips) => {
    if (subset.length === 0) return;
    setBatch({ active: true, percent: 0, stage: "mengantre", error: undefined, taskId: undefined });
    try {
      const { task_id } = await api.renderAll({
        url: sourceUrl,
        clips: subset,
        mode,
        resolution,
        title: result.title,
        crop_x: smartCrop ? null : cropX,
        subtitles,
        subtitle_style: subtitleStyle,
        smart_crop: smartCrop,
        word_level: wordLevel,
        download: "auto",
        subtitle_position: subtitlePosition,
        subtitle_align: subtitleAlign,
        subtitle_scale: subtitleScale,
        subtitle_language: subtitleLanguage,
        whisper_model: whisperModel,
        whisper_device: whisperDevice,
        custom_subtitles_by_rank: subtitleOverrides,
        auto_prepare: autoPrepare,
        auto_upload: autoUpload,
        publish_privacy: publishPrivacy,
        publish_hashtags: publishHashtags,
        publish_credit: publishCredit,
        publish_use_ai: publishUseAi,
      });
      setBatch({ active: true, percent: 0, stage: "mengantre", taskId: task_id });
      const subKey = "batch";
      const unsub = subscribeProgress(task_id, (task: TaskState) => {
        const payload = task.result as { clips?: RenderResult[] } | null;
        if (payload?.clips) {
          applyBatchResults(payload.clips);
        }
        if (task.status === "error") {
          dropSubscription(subKey);
          setBatch({ active: false, percent: 0, stage: "", error: task.error ?? "Render gagal" });
          return;
        }
        if (task.status === "cancelled") {
          dropSubscription(subKey);
          setBatch({ active: false, percent: 0, stage: "" });
          void refreshSavedClips();
          return;
        }
        if (task.status === "done") {
          dropSubscription(subKey);
          setBatch({ active: false, percent: 100, stage: "selesai" });
          void refreshSavedClips();
        } else {
          setBatch({ active: true, percent: task.percent, stage: task.stage, taskId: task_id });
        }
      });
      trackSubscription(subKey, unsub);
    } catch (e) {
      setBatch({ active: false, percent: 0, stage: "", error: e instanceof Error ? e.message : String(e) });
    }
  };

  const cancelBatch = async () => {
    const taskId = batch.taskId;
    dropSubscription("batch");
    if (taskId) {
      try {
        await api.cancelTask(taskId);
      } catch {
        /* ignore if already finished */
      }
    }
    setBatch({ active: false, percent: 0, stage: "" });
  };

  const doneCount = clips.filter((c) => renders[c.rank]?.status === "done").length;
  const anySingleRunning = clips.some((c) => renders[c.rank]?.status === "running" || renders[c.rank]?.previewing);
  const doneFiles = clips
    .map((c) => renders[c.rank]?.filename)
    .filter((f): f is string => Boolean(f));
  const checkedClips = clips.filter((c) => checkedRanks.has(c.rank));
  const allChecked = clips.length > 0 && checkedClips.length === clips.length;

  const toggleCheck = (rank: number) => {
    setCheckedRanks((prev) => {
      const next = new Set(prev);
      if (next.has(rank)) next.delete(rank);
      else next.add(rank);
      return next;
    });
  };

  const toggleAllChecked = () => {
    if (allChecked) setCheckedRanks(new Set());
    else setCheckedRanks(new Set(clips.map((c) => c.rank)));
  };

  const prepareForYoutube = async (rank: number) => {
    const clip = clips.find((c) => c.rank === rank);
    const st = renders[rank];
    if (!clip || !st?.filename) return;
    const existing = publishByRank[rank];
    if (existing) {
      setPublishModalItemId(existing.id);
      setPublishModalOpen(true);
      return;
    }
    setPreparingRank(rank);
    patch(rank, { error: undefined });
    try {
      const excerpt = (subtitleOverrides[rank] ?? [])
        .slice(0, 4)
        .map((c) => c.text)
        .join(" ");
      const { item } = await api.preparePublish({
        filename: st.filename,
        source_url: sourceUrl,
        source_title: result.title || st.filename,
        start_time: clip.start_time,
        duration: clip.duration,
        rank,
        mode,
        transcript_excerpt: excerpt,
        privacy_status: publishPrivacy ?? "private",
        hashtags: publishHashtags ?? "#Shorts",
        include_source_credit: publishCredit ?? true,
        use_ai: publishUseAi ?? false,
      });
      setPublishByRank((prev) => ({ ...prev, [rank]: item }));
      setPublishModalItemId(item.id);
      setPublishModalOpen(true);
    } catch (e) {
      patch(rank, { error: e instanceof Error ? e.message : String(e) });
    } finally {
      setPreparingRank(null);
    }
  };

  const removeClip = async (rank: number) => {
    const st = renders[rank];
    if (!st?.filename) return;
    try {
      await api.deleteClip(st.filename);
      patch(rank, { status: "idle", percent: 0, stage: "", url: undefined, filename: undefined, error: undefined });
      void refreshSavedClips();
    } catch (e) {
      patch(rank, { status: "error", error: e instanceof Error ? e.message : String(e) });
    }
  };

  const removeSavedClip = async (filename: string) => {
    try {
      await api.deleteClip(filename);
      if (historyPreview === api.clipUrl(filename)) setHistoryPreview(null);
      setRenders((prev) => {
        const next = { ...prev };
        for (const [key, st] of Object.entries(next)) {
          if (st.filename === filename) {
            next[Number(key)] = { status: "idle", percent: 0, stage: "" };
          }
        }
        return next;
      });
      void refreshSavedClips();
    } catch {
      /* ignore */
    }
  };

  return (
    <section className="card flex flex-col" aria-labelledby="clips-heading">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-edge/80 px-4 py-3">
        <div className="min-w-0">
          <h2 id="clips-heading" className="panel-title">
            Klip terdeteksi <span className="font-normal text-dim">({clips.length})</span>
          </h2>
          <p className="mt-0.5 text-[11px] text-dim">
            {doneCount > 0 ? `${doneCount} klip sudah dirender` : "Urut dari skor replay tertinggi · semua puncak grafik"}
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
          <div className="seg h-[30px]" role="group" aria-label="Urutkan klip">
            <button
              type="button"
              onClick={() => setSortBy("score")}
              aria-pressed={sortBy === "score"}
              className={`seg-item px-2 text-[11px] ${sortBy === "score" ? "bg-raised text-ink" : "text-dim"}`}
            >
              Skor
            </button>
            <button
              type="button"
              onClick={() => setSortBy("time")}
              aria-pressed={sortBy === "time"}
              className={`seg-item px-2 text-[11px] ${sortBy === "time" ? "bg-raised text-ink" : "text-dim"}`}
            >
              Urutan waktu
            </button>
          </div>
          <button
            type="button"
            onClick={() => addManualClip(usePlayer.getState().currentTime)}
            className="btn btn-ghost btn-sm"
            title="Tambah klip baru mulai dari posisi playhead saat ini"
          >
            <Plus className="h-3.5 w-3.5" />
            Klip manual
          </button>
          {clips.length > 0 && (
            <button type="button" onClick={toggleAllChecked} className="btn btn-quiet btn-sm">
              {allChecked ? "Batal pilih" : "Pilih semua"}
            </button>
          )}
          {doneFiles.length > 0 && (
            <a
              href={api.zipUrl(doneFiles)}
              download
              className="btn btn-ghost btn-sm border-neon/40 text-neon hover:border-neon hover:text-neon"
              title="Unduh semua klip yang sudah dirender sebagai ZIP"
            >
              <Archive className="h-3.5 w-3.5" />
              ZIP
            </a>
          )}
          {batch.active ? (
            <button
              type="button"
              onClick={() => void cancelBatch()}
              className="btn btn-ghost btn-sm border-danger/40 text-danger hover:border-danger hover:bg-danger/10"
            >
              <Square className="h-3 w-3" />
              Batal ({batch.percent.toFixed(0)}%)
            </button>
          ) : (
            <>
              {checkedClips.length > 0 && (
                <button
                  type="button"
                  onClick={() => void renderBatch(checkedClips)}
                  disabled={anySingleRunning}
                  className="btn btn-primary btn-sm shrink-0"
                >
                  <Film className="h-3.5 w-3.5" />
                  Render terpilih ({checkedClips.length})
                </button>
              )}
              <button
                type="button"
                onClick={() => void renderBatch(clips)}
                disabled={clips.length === 0 || anySingleRunning}
                className="btn btn-go btn-sm shrink-0"
              >
                <Film className="h-3.5 w-3.5" />
                Render semua
              </button>
            </>
          )}
        </div>
      </div>

      {(batch.active || batch.error) && (
        <div className="shrink-0 border-b border-edge/80 px-4 py-2.5" aria-live="polite">
          {batch.error ? (
            <p className="flex items-start gap-1.5 text-[11px] text-danger">
              <TriangleAlert className="mt-px h-3 w-3 shrink-0" />
              {batch.error}
            </p>
          ) : (
            <div>
              <div className="mb-2 flex items-center justify-between gap-2 text-[11px]">
                <span className="min-w-0 truncate text-muted">Render semua · {stageLabel(batch.stage)}</span>
                <span className="shrink-0 font-mono tnum text-ink">{batch.percent.toFixed(0)}%</span>
              </div>
              <StageStrip stage={batch.stage} percent={batch.percent} status="running" variant="full" />
            </div>
          )}
        </div>
      )}

      <div className="p-3">
        {clips.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
            <Film className="h-5 w-5 text-dim" />
            <p className="text-[12px] text-muted">Analisis tidak menemukan klip.</p>
            <p className="hint max-w-[220px]">
              Coba ubah target durasi di bar atas, lalu analisis ulang.
            </p>
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
            {clips.map((c) => {
              const st = renders[c.rank] ?? IDLE;
              const isSel = selectedRank === c.rank;
              const color = clipColor(c.rank);
              const edited = Boolean(overrides[c.rank]);
              const hasMedia = Boolean(st.preview) || (st.status === "done" && Boolean(st.url));
              const replay = Math.round(Math.min(Math.max(c.score, 0), 1) * 99);
              const gap = c.duration - targetDuration;
              const scoreHint =
                `Skor ${replay}/99 dari intensitas replay heatmap, bukan prediksi virality. ` +
                `Durasi ${c.duration.toFixed(1)} dtk (target ${targetDuration} dtk, selisih ` +
                `${gap >= 0 ? "+" : ""}${gap.toFixed(1)} dtk). ` +
                (c.is_aligned ? "Batas kalimat aktif." : "Batas kalimat tidak aktif.");
              return (
                <li
                  key={c.rank}
                  className={`flex flex-col overflow-hidden rounded-lg border transition duration-150 ease-out ${
                    isSel
                      ? "border-accent/60 bg-accent/[0.045] shadow-raise"
                      : "border-edge bg-base/45 hover:border-edgeStrong"
                  }`}
                >
                  <div className="flex w-full items-center gap-2 px-2.5 py-2.5">
                    <input
                      type="checkbox"
                      checked={checkedRanks.has(c.rank)}
                      onChange={() => toggleCheck(c.rank)}
                      onClick={(e) => e.stopPropagation()}
                      aria-label={`Pilih klip ${c.rank}`}
                      className="h-3.5 w-3.5 shrink-0 cursor-pointer accent-[#FF0055]"
                    />
                    <button
                      type="button"
                      onClick={() => selectClip(c.rank)}
                      aria-pressed={isSel}
                      className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                    >
                      <span
                        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md font-mono text-[11px] font-bold text-[#07130d] ${
                          isSel ? "ring-2 ring-white/25" : ""
                        }`}
                        style={{ background: color }}
                      >
                        {c.rank}
                      </span>

                      <span className="min-w-0 flex-1">
                        <span className="flex items-baseline gap-1 font-mono text-[12px] tnum text-ink">
                          {fmtTime(c.start_time)}
                          <span className="text-dim">–</span>
                          {fmtTime(c.end_time)}
                        </span>
                        <span className="mt-1 flex flex-wrap items-center gap-1 text-[10px]">
                          <span className="chip chip-mute h-[18px] px-1.5 font-mono tnum">
                            {c.duration.toFixed(1)}s
                          </span>
                          {c.manual ? (
                            <span className="chip chip-neon h-[18px] px-1.5">manual</span>
                          ) : c.fallback ? (
                            <span className="chip chip-warn h-[18px] gap-1 px-1.5">
                              <TriangleAlert className="h-2.5 w-2.5" /> fallback
                            </span>
                          ) : (
                            <span
                              className="chip chip-accent h-[18px] gap-1 px-1.5"
                              title={scoreHint}
                            >
                              <Sparkles className="h-2.5 w-2.5" /> skor {replay}
                            </span>
                          )}
                          {c.is_aligned && (
                            <span className="chip chip-neon h-[18px] gap-1 px-1.5">
                              <ShieldCheck className="h-2.5 w-2.5" /> kalimat
                            </span>
                          )}
                          {edited && !c.manual && (
                            <span className="chip chip-mute h-[18px] px-1.5 text-accentSoft">diedit</span>
                          )}
                        </span>
                      </span>

                      {st.status === "done" && <span className="chip chip-neon shrink-0">siap</span>}
                    </button>
                    {c.manual && (
                      <button
                        type="button"
                        onClick={() => {
                          setCheckedRanks((prev) => {
                            const next = new Set(prev);
                            next.delete(c.rank);
                            return next;
                          });
                          removeManualClip(c.rank);
                        }}
                        className="btn btn-quiet btn-icon h-6 w-6 shrink-0 text-dim hover:text-danger"
                        title="Hapus klip manual"
                        aria-label={`Hapus klip manual ${c.rank}`}
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>

                  <div
                    className={`relative flex items-center justify-center overflow-hidden border-y border-edge/70 bg-black ${
                      hasMedia ? "h-[300px]" : "h-[132px]"
                    }`}
                  >
                    {st.preview ? (
                      <video
                        key={st.preview}
                        src={st.preview}
                        controls
                        autoPlay
                        loop
                        playsInline
                        className="h-full w-auto max-w-full"
                      />
                    ) : st.status === "done" && st.url ? (
                      <video
                        key={st.url}
                        src={st.url}
                        controls
                        preload="metadata"
                        playsInline
                        className="h-full w-auto max-w-full"
                      />
                    ) : (
                      <div className="flex w-full flex-col items-center gap-2 px-6 text-dim">
                        <Film className="h-5 w-5" />
                        <p className="text-[11px]">
                          {st.status === "running"
                            ? `${stageLabel(st.stage)} · ${st.percent.toFixed(0)}%`
                            : st.previewing
                              ? `Pratinjau · ${stageLabel(st.previewStage ?? "")} ${(st.previewPercent ?? 0).toFixed(0)}%`
                              : "Belum dirender"}
                        </p>
                        {st.status === "running" && (
                          <div className="w-full max-w-[200px]">
                            <StageStrip stage={st.stage} percent={st.percent} status="running" variant="compact" />
                          </div>
                        )}
                        {st.previewing && !st.status.includes("running") && (
                          <div className="w-full max-w-[200px]">
                            <StageStrip
                              stage={st.previewStage ?? ""}
                              percent={st.previewPercent ?? 0}
                              status="running"
                              variant="compact"
                            />
                          </div>
                        )}
                      </div>
                    )}

                    {st.preview && (
                      <button
                        type="button"
                        onClick={() => patch(c.rank, { preview: undefined })}
                        className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-md border border-edge bg-base/80 text-muted backdrop-blur transition hover:text-ink"
                        aria-label="Tutup pratinjau"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 px-2.5 py-2.5">
                    {st.status === "running" ? (
                      <button
                        type="button"
                        onClick={() => void cancelOne(c.rank)}
                        className="btn btn-ghost btn-sm border-danger/40 text-danger hover:border-danger hover:bg-danger/10"
                      >
                        <Square className="h-3 w-3" />
                        Batal
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => void renderOne(c.rank)}
                        disabled={batch.active}
                        className={`btn btn-sm ${st.status === "done" ? "btn-ghost" : "btn-primary"}`}
                      >
                        {st.status === "done" ? (
                          <RotateCw className="h-3.5 w-3.5" />
                        ) : (
                          <Play className="h-3.5 w-3.5" />
                        )}
                        {st.status === "done" ? "Render ulang" : "Render klip"}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => void previewOne(c.rank)}
                      disabled={st.status === "running" || st.previewing || batch.active}
                      className="btn btn-ghost btn-sm"
                      title="Pratinjau 6 detik hasil render"
                    >
                      {st.previewing ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Play className="h-3.5 w-3.5" />
                      )}
                      {st.previewing ? `${(st.previewPercent ?? 0).toFixed(0)}%` : "Pratinjau"}
                    </button>

                    {subtitles && (
                      <button
                        type="button"
                        onClick={() => setEditingRank(c.rank)}
                        disabled={st.status === "running" || batch.active}
                        className={`btn btn-ghost btn-sm ${
                          subtitleOverrides[c.rank]
                            ? "border-neon/40 text-neon hover:border-neon hover:text-neon"
                            : ""
                        }`}
                        title="Edit teks subtitle sebelum render"
                      >
                        <Captions className="h-3.5 w-3.5" />
                        {subtitleOverrides[c.rank] ? "Teks diedit" : "Edit teks"}
                      </button>
                    )}

                    {st.status === "done" && st.url && (
                      <a
                        href={st.url}
                        download
                        className="btn btn-ghost btn-sm border-neon/40 text-neon hover:border-neon hover:text-neon"
                      >
                        <Download className="h-3.5 w-3.5" /> Unduh
                      </a>
                    )}

                    {st.status === "done" && st.filename && (
                      <button
                        type="button"
                        onClick={() => void prepareForYoutube(c.rank)}
                        disabled={preparingRank === c.rank}
                        className="btn btn-ghost btn-sm border-accent/40 text-accentSoft hover:border-accent hover:text-ink"
                        title="Siapkan metadata & upload ke YouTube Shorts"
                      >
                        {preparingRank === c.rank ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Youtube className="h-3.5 w-3.5" />
                        )}
                        {publishByRank[c.rank]?.status === "uploaded"
                          ? "Terunggah YT"
                          : publishByRank[c.rank]
                            ? "Antrean YT"
                            : "Siapkan YT"}
                      </button>
                    )}

                    {st.status === "done" && (
                      <button
                        type="button"
                        onClick={() => seek(c.start_time)}
                        className="btn btn-quiet btn-sm"
                        title="Pindahkan playhead ke awal klip"
                        aria-label={`Putar klip ${c.rank} dari awal`}
                      >
                        <Play className="h-3 w-3" />
                      </button>
                    )}

                    {edited && (
                      <button
                        type="button"
                        onClick={() => resetClip(c.rank)}
                        className="btn btn-quiet btn-sm"
                        title="Reset ke rekomendasi"
                        aria-label={`Reset klip ${c.rank} ke rekomendasi`}
                      >
                        <RotateCw className="h-3 w-3" />
                      </button>
                    )}

                    {st.status === "done" && st.filename && (
                      <button
                        type="button"
                        onClick={() => void removeClip(c.rank)}
                        className="btn btn-quiet btn-sm ml-auto text-dim hover:text-danger"
                        title="Hapus file klip ini dari folder output"
                        aria-label={`Hapus file klip ${c.rank}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}

                    {st.previewError && (
                      <span className="flex w-full min-w-0 items-center gap-1 text-[10px] text-danger">
                        <TriangleAlert className="h-3 w-3 shrink-0" />
                        <span className="truncate" title={st.previewError}>
                          {st.previewError}
                        </span>
                      </span>
                    )}

                    {st.error && (
                      <span className="flex w-full min-w-0 items-center gap-1 text-[10px] text-danger">
                        <TriangleAlert className="h-3 w-3 shrink-0" />
                        <span className="truncate" title={st.error}>
                          {st.error}
                        </span>
                      </span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {savedClips.length > 0 && (
        <div className="border-t border-edge/80">
          <button
            type="button"
            onClick={() => setHistoryOpen((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-2.5 text-left text-[12px] text-muted transition hover:bg-raised/40 hover:text-ink"
          >
            <span className="flex items-center gap-2 font-medium">
              <FolderOpen className="h-3.5 w-3.5 text-dim" />
              Riwayat output ({savedClips.length})
            </span>
            {historyOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>

          {historyOpen && (
            <div className="border-t border-edge/70 bg-base/40 px-4 py-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="text-[11px] text-dim">File klip MP4 yang tersimpan di folder output.</p>
                <a
                  href={api.zipUrl([])}
                  download
                  className="btn btn-ghost btn-sm border-neon/40 text-neon hover:border-neon hover:text-neon"
                >
                  <Archive className="h-3 w-3" /> ZIP semua
                </a>
              </div>

              {historyPreview && (
                <div className="relative mb-3 flex h-[280px] items-center justify-center overflow-hidden rounded-lg border border-edge bg-black">
                  <video src={historyPreview} controls autoPlay playsInline className="h-full w-auto max-w-full" />
                  <button
                    type="button"
                    onClick={() => setHistoryPreview(null)}
                    className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-md border border-edge bg-base/80 text-muted hover:text-ink"
                    aria-label="Tutup pemutar riwayat"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              )}

              <ul className="max-h-56 divide-y divide-edge/60 overflow-y-auto rounded-lg border border-edge bg-panel/60">
                {savedClips.map((file) => (
                  <li key={file.filename} className="flex items-center gap-2 px-3 py-2 text-[11px]">
                    <span className="min-w-0 flex-1 truncate font-mono text-ink" title={file.filename}>
                      {file.filename}
                    </span>
                    <span className="shrink-0 font-mono tnum text-dim">{fmtBytes(file.size)}</span>
                    <button
                      type="button"
                      onClick={() => setHistoryPreview(file.url)}
                      className="btn btn-quiet btn-sm px-2"
                      title="Putar klip"
                    >
                      <Play className="h-3 w-3" />
                    </button>
                    <a
                      href={file.url}
                      download
                      className="btn btn-quiet btn-sm px-2 text-neon hover:text-neon"
                      title="Unduh MP4"
                    >
                      <Download className="h-3 w-3" />
                    </a>
                    <button
                      type="button"
                      onClick={() => void removeSavedClip(file.filename)}
                      className="btn btn-quiet btn-sm px-2 text-dim hover:text-danger"
                      title="Hapus file"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {editingRank != null && clips.find((c) => c.rank === editingRank) && (
        <SubtitleEditorModal
          open={editingRank != null}
          onClose={() => setEditingRank(null)}
          url={sourceUrl}
          title={result.title}
          clip={clips.find((c) => c.rank === editingRank)!}
          wordLevel={wordLevel}
          whisperModel={whisperModel}
          whisperDevice={whisperDevice}
          subtitleLanguage={subtitleLanguage}
          initialCues={subtitleOverrides[editingRank]}
          onSave={(cues) => setClipSubtitles(editingRank, cues)}
          onClear={() => clearClipSubtitles(editingRank)}
        />
      )}

      <PublishQueueModal
        open={publishModalOpen}
        onClose={() => setPublishModalOpen(false)}
        focusItemId={publishModalItemId}
      />
    </section>
  );
}
