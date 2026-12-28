import { useCallback, useEffect, useState } from "react";
import { Captions, Loader2, Plus, RefreshCw, Replace, Trash2, TriangleAlert, X } from "lucide-react";
import { api } from "../api";
import type { ClipCandidate, SubtitleCue, SubtitleLanguage, WhisperDevice, WhisperModel } from "../types";

interface SubtitleEditorModalProps {
  open: boolean;
  onClose: () => void;
  url: string;
  title: string;
  clip: ClipCandidate;
  wordLevel: boolean;
  whisperModel: WhisperModel;
  whisperDevice: WhisperDevice;
  subtitleLanguage: SubtitleLanguage;
  initialCues?: SubtitleCue[];
  onSave: (cues: SubtitleCue[]) => void;
  onClear: () => void;
}

export default function SubtitleEditorModal({
  open,
  onClose,
  url,
  title,
  clip,
  wordLevel,
  whisperModel,
  whisperDevice,
  subtitleLanguage,
  initialCues,
  onSave,
  onClear,
}: SubtitleEditorModalProps) {
  const [cues, setCues] = useState<SubtitleCue[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [meta, setMeta] = useState<string>("");
  const [findText, setFindText] = useState("");
  const [replaceText, setReplaceText] = useState("");

  const fetchCues = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.extractSubtitles({
        url,
        clip: { start_time: clip.start_time, end_time: clip.end_time, rank: clip.rank },
        title,
        word_level: wordLevel,
        whisper_model: whisperModel,
        whisper_device: whisperDevice,
        subtitle_language: subtitleLanguage,
        download: "auto",
      });
      setCues(res.cues ?? []);
      setMeta(`${res.source} · ${res.model} · ${res.language} · ${res.device}`);
      if (!res.cues || res.cues.length === 0) {
        setError("Tidak ada subtitle yang ditemukan untuk klip ini. Kamu bisa menambahkan baris secara manual.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [url, clip.start_time, clip.end_time, clip.rank, title, wordLevel, whisperModel, whisperDevice, subtitleLanguage]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setFindText("");
    setReplaceText("");
    if (initialCues && initialCues.length > 0) {
      setCues(initialCues.map((c) => ({ ...c })));
      setMeta("suntingan manual");
    } else {
      setCues([]);
      void fetchCues();
    }
  }, [open, initialCues, fetchCues]);

  if (!open) return null;

  const updateCue = (index: number, patch: Partial<SubtitleCue>) => {
    setCues((prev) => prev.map((c, i) => (i === index ? { ...c, ...patch } : c)));
  };

  const removeCue = (index: number) => {
    setCues((prev) => prev.filter((_, i) => i !== index));
  };

  const addCue = () => {
    const lastEnd = cues.length > 0 ? cues[cues.length - 1].end : 0;
    const start = Math.round(lastEnd * 100) / 100;
    const end = Math.round((start + 2.0) * 100) / 100;
    setCues((prev) => [...prev, { start, end, text: "" }]);
  };

  const handleReplaceAll = () => {
    if (!findText) return;
    const escaped = findText.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp(escaped, "gi");
    setCues((prev) => prev.map((c) => ({ ...c, text: c.text.replace(regex, replaceText) })));
  };

  const handleSave = () => {
    const valid = cues
      .map((c) => ({
        start: Number(c.start),
        end: Number(c.end),
        text: c.text.trim(),
      }))
      .filter((c) => c.text.length > 0 && Number.isFinite(c.start) && Number.isFinite(c.end) && c.end > c.start)
      .sort((a, b) => a.start - b.start);

    if (valid.length === 0) {
      setError("Minimal harus ada 1 baris subtitle valid dengan teks tidak kosong dan waktu selesai > mulai.");
      return;
    }
    onSave(valid);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sub-editor-title"
    >
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-edge bg-panel shadow-pop">
        <div className="flex items-center justify-between gap-3 border-b border-edge px-4 py-3">
          <div className="min-w-0">
            <h2 id="sub-editor-title" className="flex items-center gap-2 text-[14px] font-semibold text-ink">
              <Captions className="h-4 w-4 text-accent" />
              Edit subtitle · Klip #{clip.rank}
            </h2>
            {meta && <p className="mt-0.5 font-mono text-[10px] text-dim">{meta}</p>}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => void fetchCues()}
              disabled={loading}
              className="btn btn-ghost btn-sm"
              title="Ekstrak ulang subtitle dengan setelan bahasa/model saat ini"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Muat ulang
            </button>
            <button
              type="button"
              onClick={onClose}
              className="btn btn-quiet btn-icon h-7 w-7"
              aria-label="Tutup editor subtitle"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-b border-edge/80 bg-base/40 px-4 py-2">
          <input
            value={findText}
            onChange={(e) => setFindText(e.target.value)}
            placeholder="Cari kata…"
            className="field h-8 min-w-[140px] flex-1 text-[12px]"
          />
          <input
            value={replaceText}
            onChange={(e) => setReplaceText(e.target.value)}
            placeholder="Ganti dengan…"
            className="field h-8 min-w-[140px] flex-1 text-[12px]"
          />
          <button
            type="button"
            onClick={handleReplaceAll}
            disabled={!findText}
            className="btn btn-ghost btn-sm shrink-0"
          >
            <Replace className="h-3.5 w-3.5" /> Ganti semua
          </button>
        </div>

        {error && (
          <div className="mx-4 mt-3 flex items-start gap-2 rounded-md border border-warn/40 bg-warn/[0.08] px-3 py-2 text-[11px] text-warn">
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
          {loading ? (
            <div className="flex flex-col items-center justify-center gap-2 py-12 text-muted">
              <Loader2 className="h-5 w-5 animate-spin text-accent" />
              <p className="text-[12px]">
                Mengekstrak subtitle ({wordLevel ? `Whisper ${whisperModel}` : "YouTube"})…
              </p>
            </div>
          ) : cues.length === 0 ? (
            <div className="py-10 text-center text-[12px] text-dim">Belum ada baris subtitle.</div>
          ) : (
            <ul className="flex flex-col gap-2">
              {cues.map((cue, i) => (
                <li key={i} className="flex items-center gap-2">
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    value={cue.start}
                    onChange={(e) => updateCue(i, { start: parseFloat(e.target.value) || 0 })}
                    className="field-mono h-8 w-[68px] shrink-0 text-[11px]"
                    aria-label={`Mulai baris ${i + 1}`}
                  />
                  <span className="text-[10px] text-dim">–</span>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    value={cue.end}
                    onChange={(e) => updateCue(i, { end: parseFloat(e.target.value) || 0 })}
                    className="field-mono h-8 w-[68px] shrink-0 text-[11px]"
                    aria-label={`Selesai baris ${i + 1}`}
                  />
                  <input
                    type="text"
                    value={cue.text}
                    onChange={(e) => updateCue(i, { text: e.target.value })}
                    className="field h-8 min-w-0 flex-1 text-[12px]"
                    aria-label={`Teks baris ${i + 1}`}
                  />
                  <button
                    type="button"
                    onClick={() => removeCue(i)}
                    className="btn btn-quiet btn-icon h-8 w-8 shrink-0 text-dim hover:text-danger"
                    aria-label={`Hapus baris ${i + 1}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}

          {!loading && (
            <button type="button" onClick={addCue} className="btn btn-ghost btn-sm mt-3">
              <Plus className="h-3.5 w-3.5" /> Tambah baris
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-edge px-4 py-3">
          <div>
            {initialCues && initialCues.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  onClear();
                  onClose();
                }}
                className="btn btn-quiet btn-sm text-danger hover:bg-danger/10 hover:text-danger"
              >
                <Trash2 className="h-3.5 w-3.5" /> Hapus suntingan
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={onClose} className="btn btn-ghost btn-sm">
              Batal
            </button>
            <button type="button" onClick={handleSave} disabled={loading} className="btn btn-primary btn-sm">
              Simpan subtitle
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
