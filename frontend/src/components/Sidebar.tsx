import { useCallback, useEffect, useState } from "react";
import { Link2, Loader2, LogOut, Plus, Trash2, Youtube } from "lucide-react";
import { api } from "../api";
import { useStudio } from "../store";
import { fmtBytes } from "../utils";
import type { StorageInfo, YouTubeStatus } from "../types";
import BrandMark from "./BrandMark";
import PublishQueueModal from "./PublishQueueModal";

export default function Sidebar() {
  const sessions = useStudio((s) => s.sessions);
  const result = useStudio((s) => s.result);
  const currentUrl = useStudio((s) => s.url);
  const loading = useStudio((s) => s.loading);
  const setUrl = useStudio((s) => s.setUrl);
  const analyze = useStudio((s) => s.analyze);
  const resetWorkspace = useStudio((s) => s.resetWorkspace);
  const [online, setOnline] = useState<boolean | null>(null);
  const [storage, setStorage] = useState<StorageInfo | null>(null);
  const [ytStatus, setYtStatus] = useState<YouTubeStatus | null>(null);
  const [ytError, setYtError] = useState<string | null>(null);
  const [queueOpen, setQueueOpen] = useState(false);
  const [clearing, setClearing] = useState(false);

  const refreshStorage = useCallback(async () => {
    try {
      const [info, yt] = await Promise.all([api.storage(), api.youtubeStatus()]);
      setStorage(info);
      setYtStatus(yt);
    } catch {
      /* ignore */
    }
  }, []);

  const connectYoutube = async () => {
    setYtError(null);
    try {
      const { auth_url } = await api.youtubeAuthUrl();
      window.open(auth_url, "_blank", "noopener,noreferrer");
    } catch (e) {
      setYtError(e instanceof Error ? e.message : String(e));
    }
  };

  const disconnectYoutube = async () => {
    try {
      const status = await api.youtubeDisconnect();
      setYtStatus(status);
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    let active = true;
    let timer: number | undefined;

    const check = () => {
      api
        .health()
        .then((h) => {
          if (!active) return;
          setOnline(h.ffmpeg_ok);
          if (h.ffmpeg_ok) void refreshStorage();
          timer = window.setTimeout(check, h.ffmpeg_ok ? 30000 : 3000);
        })
        .catch(() => {
          if (!active) return;
          setOnline(false);
          timer = window.setTimeout(check, 3000);
        });
    };

    check();
    return () => {
      active = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [refreshStorage]);

  const handleClearCache = async () => {
    if (clearing) return;
    setClearing(true);
    try {
      const res = await api.clearCache();
      setStorage(res.storage);
    } catch {
      /* ignore */
    } finally {
      setClearing(false);
    }
  };

  const newSession = () => {
    resetWorkspace();
    document.getElementById("clipu-url")?.focus();
  };

  const openSession = (url: string) => {
    if (loading) return;
    setUrl(url);
    void analyze();
  };

  return (
    <aside
      aria-label="Sesi"
      className="shrink-0 border-b border-edge bg-panel lg:flex lg:h-full lg:w-[248px] lg:flex-col lg:border-b-0 lg:border-r"
    >
      <div className="flex items-center gap-2.5 px-3 py-2.5">
        <BrandMark />
        <div className="min-w-0">
          <p className="text-[14px] font-semibold leading-tight tracking-[-0.02em] text-ink">
            ClipU <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-dim">Studio</span>
          </p>
          <p className="truncate text-[11px] text-dim">Heatmap clipper</p>
        </div>
        <button type="button" onClick={newSession} className="btn btn-primary btn-sm ml-auto lg:hidden">
          <Plus className="h-3.5 w-3.5" /> Baru
        </button>
      </div>

      <div className="hidden min-h-0 flex-col gap-3 px-3 pb-3 lg:flex lg:flex-1">
        <button type="button" onClick={newSession} className="btn btn-primary w-full">
          <Plus className="h-4 w-4" /> Analisis baru
        </button>

        <nav aria-label="Sesi analisis" className="min-h-0 flex-1 overflow-y-auto">
          <p className="px-1 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-dim">Sesi</p>
          {sessions.length === 0 ? (
            <p className="px-1 py-1 text-[11px] leading-relaxed text-dim">Belum ada analisis.</p>
          ) : (
            <ul className="flex flex-col gap-0.5">
              {sessions.map((s) => {
                const active = Boolean(result) && currentUrl === s.url;
                return (
                  <li key={s.id}>
                    <button
                      type="button"
                      onClick={() => openSession(s.url)}
                      disabled={loading}
                      title={s.title}
                      className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left transition ${
                        active
                          ? "bg-accent/[0.1] text-ink shadow-[inset_0_0_0_1px_rgba(255,0,85,0.3)]"
                          : "text-muted hover:bg-raised hover:text-ink"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${s.fallback ? "bg-warn" : "bg-neon"}`}
                        aria-hidden="true"
                      />
                      <span className="min-w-0 flex-1 truncate text-[12px]">{s.title}</span>
                      <span className="chip chip-mute h-[18px] shrink-0 px-1 text-[10px]">{s.clipCount}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </nav>

        {ytStatus && (
          <div className="flex flex-col gap-1.5 rounded-md border border-edge bg-base/40 px-2.5 py-2 text-[10px]">
            <div className="flex items-center justify-between gap-1.5">
              <span className="flex items-center gap-1 font-medium text-ink">
                <Youtube className="h-3 w-3 text-accent" />
                {ytStatus.connected ? ytStatus.channel_title || "YouTube aktif" : "YouTube Shorts"}
              </span>
              {ytStatus.connected && (
                <button
                  type="button"
                  onClick={() => void disconnectYoutube()}
                  className="text-dim hover:text-danger"
                  title="Putuskan akun YouTube"
                >
                  <LogOut className="h-3 w-3" />
                </button>
              )}
            </div>
            <div className="flex items-center justify-between text-muted">
              <span>Upload hari ini</span>
              <span className="font-mono tnum text-ink">{ytStatus.quota.uploads_today}</span>
            </div>
            <div className="flex gap-1 pt-0.5">
              {!ytStatus.connected && (
                <button
                  type="button"
                  onClick={() => void connectYoutube()}
                  className="btn btn-quiet btn-sm h-6 flex-1 justify-center border border-edge px-1.5 text-[10px] text-muted hover:border-accent/50 hover:text-ink"
                >
                  <Link2 className="h-3 w-3" /> Hubungkan
                </button>
              )}
              <button
                type="button"
                onClick={() => setQueueOpen(true)}
                className="btn btn-quiet btn-sm h-6 flex-1 justify-center border border-edge px-1.5 text-[10px] text-neon hover:border-neon/50"
              >
                Antrean YT
              </button>
            </div>
            {ytError && <p className="text-[10px] leading-snug text-warn">{ytError}</p>}
          </div>
        )}

        {storage && (
          <div className="flex flex-col gap-1.5 rounded-md border border-edge bg-base/40 px-2.5 py-2 text-[10px]">
            <div className="flex items-center justify-between text-muted">
              <span>Cache ({storage.cache_files})</span>
              <span className="font-mono tnum text-ink">{fmtBytes(storage.cache_bytes)}</span>
            </div>
            <div className="flex items-center justify-between text-muted">
              <span>Output ({storage.output_files})</span>
              <span className="font-mono tnum text-ink">{fmtBytes(storage.output_bytes)}</span>
            </div>
            <button
              type="button"
              onClick={() => void handleClearCache()}
              disabled={clearing || storage.cache_bytes === 0}
              className="btn btn-quiet btn-sm mt-0.5 h-6 justify-center border border-edge px-2 text-[10px] text-dim hover:border-danger/40 hover:text-danger disabled:opacity-40"
            >
              {clearing ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
              Bersihkan cache
            </button>
          </div>
        )}

        <div className="flex items-center gap-2 border-t border-edge pt-2.5" aria-live="polite">
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              online === null ? "bg-dim" : online ? "bg-neon" : "bg-danger"
            }`}
            aria-hidden="true"
          />
          <span className={`text-[11px] ${online === false ? "text-danger" : "text-muted"}`}>
            {online === null ? "Memeriksa backend" : online ? "Backend & FFmpeg siap" : "Backend tidak aktif"}
          </span>
        </div>
      </div>

      <PublishQueueModal open={queueOpen} onClose={() => setQueueOpen(false)} />
    </aside>
  );
}
