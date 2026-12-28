import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  Loader2,
  RefreshCw,
  Square,
  Trash2,
  TriangleAlert,
  Upload,
  X,
  Youtube,
} from "lucide-react";
import { api, subscribeProgress } from "../api";
import type { PublishItem, PublishPrivacy, QuotaStatus, TaskState, YouTubeStatus } from "../types";

interface PublishQueueModalProps {
  open: boolean;
  onClose: () => void;
  focusItemId?: string | null;
}

const PRIVACY_OPTIONS: { value: PublishPrivacy; label: string }[] = [
  { value: "private", label: "Private (Draft)" },
  { value: "unlisted", label: "Unlisted" },
  { value: "public", label: "Public" },
];

export default function PublishQueueModal({ open, onClose, focusItemId }: PublishQueueModalProps) {
  const [items, setItems] = useState<PublishItem[]>([]);
  const [quota, setQuota] = useState<QuotaStatus | null>(null);
  const [ytStatus, setYtStatus] = useState<YouTubeStatus | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Editable draft fields
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [privacy, setPrivacy] = useState<PublishPrivacy>("private");
  const [publishAt, setPublishAt] = useState("");
  const [scheduleGapHours, setScheduleGapHours] = useState(0);

  // Active upload progress
  const [uploadTask, setUploadTask] = useState<{
    taskId: string;
    percent: number;
    label: string;
  } | null>(null);
  const unsubRef = useRef<(() => void) | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [q, yt] = await Promise.all([api.listPublishQueue(), api.youtubeStatus()]);
      setItems(q.items ?? []);
      setQuota(q.quota);
      setYtStatus(yt);
      setSelectedId((prev) => {
        if (focusItemId && q.items.some((x) => x.id === focusItemId)) return focusItemId;
        if (prev && q.items.some((x) => x.id === prev)) return prev;
        return q.items[0]?.id ?? null;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [focusItemId]);

  useEffect(() => {
    if (!open) return;
    void loadData();
    return () => {
      unsubRef.current?.();
      unsubRef.current = null;
    };
  }, [open, loadData]);

  const selected = items.find((i) => i.id === selectedId) ?? null;

  useEffect(() => {
    if (!selected) return;
    setTitle(selected.title);
    setDescription(selected.description);
    setTagsText((selected.tags ?? []).join(", "));
    setPrivacy(selected.privacy_status);
    setPublishAt(selected.publish_at ? selected.publish_at.slice(0, 16) : "");
  }, [selected?.id, selected?.updated_at]);

  if (!open) return null;

  const saveDraft = async () => {
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      const tags = tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const isoPublish = publishAt ? `${publishAt}:00Z` : "";
      const { item } = await api.updatePublishItem(selected.id, {
        title: title.trim().slice(0, 100),
        description,
        tags,
        privacy_status: isoPublish ? "private" : privacy,
        publish_at: isoPublish || null,
      });
      setItems((prev) => prev.map((x) => (x.id === item.id ? item : x)));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const copyMetadata = async () => {
    const text = `${title}\n\n${description}\n\nTags: ${tagsText}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  const removeItem = async (id: string) => {
    try {
      await api.deletePublishItem(id);
      setItems((prev) => prev.filter((x) => x.id !== id));
      if (selectedId === id) setSelectedId(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const trackUpload = (taskId: string, label: string) => {
    unsubRef.current?.();
    setUploadTask({ taskId, percent: 0, label });
    unsubRef.current = subscribeProgress(taskId, (st: TaskState) => {
      if (st.status === "done" || st.status === "error" || st.status === "cancelled") {
        unsubRef.current?.();
        unsubRef.current = null;
        setUploadTask(null);
        if (st.status === "error" && st.error) setError(st.error);
        void loadData();
      } else {
        setUploadTask({ taskId, percent: st.percent, label });
      }
    });
  };

  const uploadOne = async () => {
    if (!selected) return;
    setError(null);
    await saveDraft();
    try {
      const { task_id } = await api.uploadPublishItem(selected.id);
      trackUpload(task_id, `Mengunggah "${selected.title.slice(0, 28)}…"`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const uploadAllPending = async () => {
    setError(null);
    try {
      const { task_id } = await api.uploadPublishQueue({
        schedule_interval_hours: scheduleGapHours,
      });
      trackUpload(task_id, "Mengunggah antrean Shorts…");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const cancelUpload = async () => {
    if (!uploadTask) return;
    try {
      await api.cancelTask(uploadTask.taskId);
    } catch {
      /* ignore */
    }
  };

  const pendingCount = items.filter((i) => i.status === "draft" || i.status === "queued" || i.status === "failed").length;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="publish-queue-title"
    >
      <div className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl border border-edge bg-panel shadow-pop">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-edge px-4 py-3">
          <div className="min-w-0">
            <h2 id="publish-queue-title" className="flex items-center gap-2 text-[14px] font-semibold text-ink">
              <Youtube className="h-4 w-4 text-accent" />
              Antrean YouTube Shorts ({items.length})
            </h2>
            <p className="mt-0.5 text-[11px] text-dim">
              {ytStatus?.connected
                ? `Channel: ${ytStatus.channel_title ?? "Terhubung"} · Upload hari ini: ${quota?.uploads_today ?? 0}`
                : "Mode draft lokal — hubungkan akun YouTube di sidebar untuk upload langsung."}
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            {pendingCount > 0 && ytStatus?.connected && !uploadTask && (
              <div className="flex items-center gap-1.5">
                <select
                  value={scheduleGapHours}
                  onChange={(e) => setScheduleGapHours(Number(e.target.value))}
                  className="field h-8 px-2 text-[11px]"
                  title="Jeda jadwal tayang otomatis antar Shorts"
                >
                  <option value={0}>Tanpa jadwal</option>
                  <option value={4}>Jadwal tiap 4 jam</option>
                  <option value={6}>Jadwal tiap 6 jam</option>
                  <option value={12}>Jadwal tiap 12 jam</option>
                  <option value={24}>Jadwal tiap 24 jam</option>
                </select>
                <button type="button" onClick={() => void uploadAllPending()} className="btn btn-go btn-sm">
                  <Upload className="h-3.5 w-3.5" />
                  Upload antrean ({pendingCount})
                </button>
              </div>
            )}
            <button type="button" onClick={() => void loadData()} disabled={loading} className="btn btn-ghost btn-sm">
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button type="button" onClick={onClose} className="btn btn-quiet btn-icon h-7 w-7" aria-label="Tutup">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {uploadTask && (
          <div className="flex items-center gap-3 border-b border-edge bg-base/60 px-4 py-2 text-[11px]">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" />
            <span className="flex-1 truncate text-ink">
              {uploadTask.label} ({uploadTask.percent.toFixed(0)}%)
            </span>
            <button
              type="button"
              onClick={() => void cancelUpload()}
              className="btn btn-ghost btn-sm border-danger/40 text-danger hover:bg-danger/10"
            >
              <Square className="h-3 w-3" /> Batal
            </button>
          </div>
        )}

        {error && (
          <div className="mx-4 mt-3 flex items-start gap-2 rounded-md border border-danger/40 bg-danger/[0.08] px-3 py-2 text-[11px] text-danger">
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span className="flex-1">{error}</span>
          </div>
        )}

        <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[280px_minmax(0,1fr)]">
          <div className="overflow-y-auto border-b border-edge p-3 md:border-b-0 md:border-r">
            {items.length === 0 ? (
              <p className="py-10 text-center text-[12px] text-dim">
                Belum ada klip di antrean. Klik <strong>Siapkan YT</strong> pada klip yang sudah dirender.
              </p>
            ) : (
              <ul className="flex flex-col gap-1.5">
                {items.map((it) => {
                  const on = it.id === selectedId;
                  return (
                    <li key={it.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedId(it.id)}
                        className={`flex w-full flex-col gap-1 rounded-lg border px-2.5 py-2 text-left transition ${
                          on
                            ? "border-accent/60 bg-accent/[0.08] text-ink"
                            : "border-edge bg-base/40 text-muted hover:border-edgeStrong hover:text-ink"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="truncate text-[12px] font-medium">{it.title}</span>
                          <span
                            className={`chip h-[18px] shrink-0 px-1.5 text-[10px] ${
                              it.status === "uploaded"
                                ? "chip-neon"
                                : it.status === "failed"
                                  ? "border-danger/40 bg-danger/10 text-danger"
                                  : "chip-mute"
                            }`}
                          >
                            {it.status}
                          </span>
                        </div>
                        <span className="truncate font-mono text-[10px] text-dim">{it.filename}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="min-h-0 overflow-y-auto p-4">
            {!selected ? (
              <div className="py-16 text-center text-[12px] text-dim">Pilih item antrean untuk melihat atau mengedit metadata.</div>
            ) : (
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  {selected.shorts_eligible ? (
                    <span className="chip chip-neon gap-1">
                      <CheckCircle2 className="h-3 w-3" /> Memenuhi syarat Shorts ({selected.mode} · {selected.duration.toFixed(0)}s)
                    </span>
                  ) : (
                    <span className="chip chip-warn gap-1">
                      <TriangleAlert className="h-3 w-3" /> Bukan Shorts optimal
                    </span>
                  )}
                  {selected.studio_url && (
                    <a
                      href={selected.studio_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-ghost btn-sm border-neon/40 text-neon"
                    >
                      <ExternalLink className="h-3 w-3" /> Buka YouTube Studio
                    </a>
                  )}
                  {selected.youtube_url && (
                    <a
                      href={selected.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-quiet btn-sm text-muted"
                    >
                      <ExternalLink className="h-3 w-3" /> Lihat Shorts
                    </a>
                  )}
                </div>

                {selected.shorts_warnings.length > 0 && (
                  <div className="rounded-md border border-warn/40 bg-warn/[0.08] px-3 py-2 text-[11px] text-warn">
                    {selected.shorts_warnings.join(" ")}
                  </div>
                )}

                {selected.error && (
                  <div className="rounded-md border border-danger/40 bg-danger/[0.08] px-3 py-2 text-[11px] text-danger">
                    Error terakhir: {selected.error}
                  </div>
                )}

                <div>
                  <div className="mb-1 flex items-baseline justify-between">
                    <span className="label">Judul Shorts</span>
                    <span className="font-mono text-[10px] text-dim">{title.length}/100</span>
                  </div>
                  <input
                    value={title}
                    maxLength={100}
                    onChange={(e) => setTitle(e.target.value)}
                    className="field h-9 text-[12px]"
                  />
                </div>

                <div>
                  <span className="mb-1 block label">Deskripsi</span>
                  <textarea
                    rows={4}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="field py-2 text-[12px]"
                  />
                </div>

                <div>
                  <span className="mb-1 block label">Tags (pisahkan dengan koma)</span>
                  <input
                    value={tagsText}
                    onChange={(e) => setTagsText(e.target.value)}
                    className="field h-8 text-[12px]"
                    placeholder="Shorts, podcast, viral"
                  />
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <span className="mb-1 block label">Privasi</span>
                    <select
                      value={privacy}
                      disabled={Boolean(publishAt)}
                      onChange={(e) => setPrivacy(e.target.value as PublishPrivacy)}
                      className="field h-8 text-[12px]"
                    >
                      {PRIVACY_OPTIONS.map((p) => (
                        <option key={p.value} value={p.value}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <span className="mb-1 flex items-center gap-1 label">
                      <Clock className="h-3 w-3" /> Jadwal tayang (UTC, opsional)
                    </span>
                    <input
                      type="datetime-local"
                      value={publishAt}
                      onChange={(e) => setPublishAt(e.target.value)}
                      className="field h-8 text-[12px]"
                    />
                  </div>
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-edge pt-3">
                  <div className="flex items-center gap-1.5">
                    <button type="button" onClick={() => void copyMetadata()} className="btn btn-ghost btn-sm">
                      {copied ? <Check className="h-3.5 w-3.5 text-neon" /> : <Copy className="h-3.5 w-3.5" />}
                      {copied ? "Tersalin" : "Salin metadata"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void removeItem(selected.id)}
                      className="btn btn-quiet btn-sm text-dim hover:text-danger"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Hapus
                    </button>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button type="button" onClick={() => void saveDraft()} disabled={saving} className="btn btn-ghost btn-sm">
                      {saving ? "Menyimpan…" : "Simpan draft"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void uploadOne()}
                      disabled={Boolean(uploadTask) || !ytStatus?.connected || selected.status === "uploaded"}
                      className="btn btn-primary btn-sm"
                      title={!ytStatus?.connected ? "Hubungkan akun YouTube di sidebar terlebih dahulu" : "Upload klip ke YouTube"}
                    >
                      <Upload className="h-3.5 w-3.5" />
                      {selected.status === "uploaded" ? "Sudah terunggah" : "Upload ke YouTube"}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}
