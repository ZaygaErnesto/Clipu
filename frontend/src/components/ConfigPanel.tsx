import { useEffect, useState } from "react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Captions,
  Cpu,
  Crop,
  Layers,
  RectangleHorizontal,
  Rows2,
  ScanFace,
  Settings2,
  Youtube,
  Zap,
} from "lucide-react";
import { api } from "../api";
import { useStudio } from "../store";
import type {
  FramingMode,
  PublishPrivacy,
  Resolution,
  SubtitleAlign,
  SubtitleLanguage,
  WhisperDevice,
  WhisperModel,
  WhisperRuntime,
} from "../types";

const SUB_POS_PRESETS: { label: string; value: number }[] = [
  { label: "Bawah", value: 0.12 },
  { label: "TikTok", value: 0.24 },
  { label: "Tengah", value: 0.48 },
  { label: "Atas", value: 0.76 },
];

const SUB_ALIGNS: { value: SubtitleAlign; label: string; icon: typeof AlignCenter }[] = [
  { value: "left", label: "Kiri", icon: AlignLeft },
  { value: "center", label: "Tengah", icon: AlignCenter },
  { value: "right", label: "Kanan", icon: AlignRight },
];

const SUB_SCALES: { value: number; label: string }[] = [
  { value: 0.85, label: "Kecil" },
  { value: 1.0, label: "Sedang" },
  { value: 1.2, label: "Besar" },
];

const WHISPER_MODELS: { value: WhisperModel; label: string; hint: string }[] = [
  { value: "base", label: "base", hint: "Cepat · dasar" },
  { value: "small", label: "small", hint: "Seimbang · ID bagus" },
  { value: "medium", label: "medium", hint: "Akurat · lebih berat" },
  { value: "large-v3-turbo", label: "large-v3-turbo", hint: "Terbaik ID · ideal GPU" },
];

const SUBTITLE_LANGS: { value: SubtitleLanguage; label: string }[] = [
  { value: "id", label: "Indonesia" },
  { value: "auto", label: "Otomatis" },
  { value: "en", label: "English" },
];

const MODES: { value: FramingMode; label: string; hint: string; icon: typeof Crop }[] = [
  { value: "blur", label: "Blur canvas", hint: "9:16 · latar blur", icon: Layers },
  { value: "crop", label: "Center crop", hint: "9:16 · potong tengah", icon: Crop },
  { value: "split", label: "Split", hint: "podcast atas–bawah", icon: Rows2 },
  { value: "original", label: "Original", hint: "16:9 asli", icon: RectangleHorizontal },
];

const RESOLUTIONS: { value: Resolution; label: string; hint: string }[] = [
  { value: "1080x1920", label: "1080p", hint: "FHD · paling tajam" },
  { value: "720x1280", label: "720p", hint: "cepat dirender" },
];

function Divider() {
  return <div className="h-px bg-edge/80" />;
}

export default function ConfigPanel() {
  const hasTranscript = useStudio((s) => s.result?.has_transcript ?? true);
  const [whisperInfo, setWhisperInfo] = useState<WhisperRuntime | null>(null);
  const {
    mode,
    resolution,
    cropX,
    subtitles,
    subtitleStyle,
    subtitlePosition,
    subtitleAlign,
    subtitleScale,
    subtitleLanguage,
    whisperModel,
    whisperDevice,
    smartCrop,
    wordLevel,
    autoPrepare,
    autoUpload,
    publishPrivacy,
    publishHashtags,
    publishCredit,
    publishUseAi,
    setMode,
    setResolution,
    setCropX,
    setSubtitles,
    setSubtitleStyle,
    setSubtitlePosition,
    setSubtitleAlign,
    setSubtitleScale,
    setSubtitleLanguage,
    setWhisperModel,
    setWhisperDevice,
    setSmartCrop,
    setWordLevel,
    setAutoPrepare,
    setAutoUpload,
    setPublishPrivacy,
    setPublishHashtags,
    setPublishCredit,
    setPublishUseAi,
  } = useStudio();

  useEffect(() => {
    api
      .health()
      .then((h) => {
        if (h.whisper) setWhisperInfo(h.whisper);
      })
      .catch(() => {
        /* ignore */
      });
  }, []);

  return (
    <section
      className="card flex min-h-0 flex-col p-4"
      aria-labelledby="export-heading"
    >
      <div className="flex shrink-0 items-center justify-between">
        <h2 id="export-heading" className="flex items-center gap-1.5 panel-title">
          <Settings2 className="h-3.5 w-3.5 text-neon" />
          Setelan ekspor
        </h2>
        <span className="chip chip-mute font-mono">
          {mode === "original" ? "16:9" : "9:16"} · {resolution}
        </span>
      </div>

      <div className="mt-4 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto pr-1">
        <div>
          <div className="mb-2 flex items-baseline justify-between">
            <span className="label">Framing</span>
            <span className="hint">dipakai saat render</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {MODES.map((m) => {
              const Icon = m.icon;
              const on = mode === m.value;
              return (
                <button
                  key={m.value}
                  type="button"
                  onClick={() => setMode(m.value)}
                  aria-pressed={on}
                  className={`group flex items-start gap-2 rounded-lg border px-2.5 py-2 text-left transition duration-150 ease-out ${
                    on
                      ? "border-accent/60 bg-accent/[0.09]"
                      : "border-edge bg-base/40 hover:border-edgeStrong hover:bg-raised/50"
                  }`}
                >
                  <Icon className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${on ? "text-accentSoft" : "text-dim"}`} />
                  <span className="min-w-0">
                    <span className={`block text-[12px] font-medium ${on ? "text-ink" : "text-muted"}`}>
                      {m.label}
                    </span>
                    <span className="mt-0.5 block truncate text-[10px] text-dim">{m.hint}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {mode === "crop" && (
          <div className="flex flex-col gap-2.5 rounded-lg border border-edge bg-base/40 p-3">
            <label className="flex cursor-pointer items-center justify-between gap-3">
              <span className="flex items-center gap-1.5 text-[12px] font-medium text-muted">
                <ScanFace className="h-3.5 w-3.5 text-neon" />
                Smart crop (deteksi wajah)
              </span>
              <input
                type="checkbox"
                checked={smartCrop}
                onChange={(e) => setSmartCrop(e.target.checked)}
                className="switch"
              />
            </label>

            <div className={smartCrop ? "opacity-40" : undefined}>
              <div className="mb-1 flex items-baseline justify-between">
                <span className="label">Fokus horizontal</span>
                <span className="font-mono text-[12px] tnum text-ink">{(cropX * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                value={Math.round(cropX * 100)}
                disabled={smartCrop}
                onChange={(e) => setCropX(Number(e.target.value) / 100)}
                className="range"
                aria-label="Fokus crop horizontal"
              />
              <div className="flex justify-between text-[10px] text-dim">
                <span>kiri</span>
                <span>tengah</span>
                <span>kanan</span>
              </div>
            </div>
            {smartCrop && <p className="hint text-neon/80">Mendeteksi posisi wajah utama di segmen klip secara otomatis.</p>}
          </div>
        )}

        <Divider />

        <div>
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 label">
              <Captions className="h-3.5 w-3.5 text-dim" />
              Subtitle
            </span>
            <input
              type="checkbox"
              checked={subtitles}
              onChange={(e) => setSubtitles(e.target.checked)}
              className="switch"
              aria-label="Bakar subtitle ke video"
            />
          </div>
          {subtitles ? (
            <div className="flex flex-col gap-2">
              <div className="grid grid-cols-2 gap-1.5">
                {(
                  [
                    ["karaoke", "Karaoke", "sweep crimson"],
                    ["clean", "Clean", "putih polos"],
                    ["bold", "Bold", "kapital + kuning"],
                    ["box", "Box", "kotak gelap"],
                  ] as const
                ).map(([s, label, hint]) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setSubtitleStyle(s)}
                      aria-pressed={subtitleStyle === s}
                      title={hint}
                      className={`rounded-lg border px-2 py-1.5 text-left transition duration-150 ${
                        subtitleStyle === s
                          ? "border-accent/60 bg-accent/[0.09] text-ink"
                          : "border-edge bg-base/40 text-muted hover:border-edgeStrong hover:text-ink"
                      }`}
                    >
                      <span className="block text-[12px] font-medium">{label}</span>
                      <span className="block text-[10px] text-dim">{hint}</span>
                    </button>
                ))}
              </div>
              <div>
                <span className="mb-1 block label">Bahasa subtitle</span>
                <div className="grid grid-cols-3 gap-1">
                  {SUBTITLE_LANGS.map((l) => {
                    const on = subtitleLanguage === l.value;
                    return (
                      <button
                        key={l.value}
                        type="button"
                        onClick={() => setSubtitleLanguage(l.value)}
                        aria-pressed={on}
                        className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                          on
                            ? "border-neon/60 bg-neon/[0.08] text-ink"
                            : "border-edge bg-base/40 text-muted hover:border-edgeStrong hover:text-ink"
                        }`}
                      >
                        {l.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-edge bg-base/40 px-2.5 py-2">
                <span className="text-[12px] text-muted">
                  Word-level (Whisper)
                  <span className="block text-[10px] text-dim">Timing per kata, lebih presisi</span>
                </span>
                <input
                  type="checkbox"
                  checked={wordLevel}
                  onChange={(e) => setWordLevel(e.target.checked)}
                  className="switch"
                  aria-label="Pakai transkripsi word-level faster-whisper"
                />
              </label>
              {wordLevel && (
                <div className="flex flex-col gap-2">
                  <div>
                    <span className="mb-1 block label">Perangkat Whisper</span>
                    <div className="grid grid-cols-2 gap-1.5">
                      {(
                        [
                          { value: "auto" as WhisperDevice, label: "GPU / Otomatis", icon: Zap },
                          { value: "cpu" as WhisperDevice, label: "CPU saja", icon: Cpu },
                        ] as const
                      ).map(({ value, label, icon: Icon }) => {
                        const on = whisperDevice === value;
                        return (
                          <button
                            key={value}
                            type="button"
                            onClick={() => setWhisperDevice(value)}
                            aria-pressed={on}
                            className={`flex items-center justify-center gap-1.5 rounded-md border px-2 py-1.5 text-[11px] font-medium transition ${
                              on
                                ? "border-neon/60 bg-neon/[0.08] text-ink"
                                : "border-edge bg-base/40 text-muted hover:border-edgeStrong hover:text-ink"
                            }`}
                          >
                            <Icon className="h-3 w-3" />
                            {label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <div>
                    <span className="mb-1 block label">Model Whisper</span>
                    <div className="grid grid-cols-2 gap-1.5">
                      {WHISPER_MODELS.map((m) => {
                        const on = whisperModel === m.value;
                        return (
                          <button
                            key={m.value}
                            type="button"
                            onClick={() => setWhisperModel(m.value)}
                            aria-pressed={on}
                            className={`rounded-lg border px-2 py-1.5 text-left transition ${
                              on
                                ? "border-accent/60 bg-accent/[0.09] text-ink"
                                : "border-edge bg-base/40 text-muted hover:border-edgeStrong hover:text-ink"
                            }`}
                          >
                            <span className="block font-mono text-[11px] font-medium">{m.label}</span>
                            <span className="block text-[10px] text-dim">{m.hint}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  {whisperDevice === "cpu" ? (
                    <p className="hint">
                      Mode CPU dipilih — kartu grafis NVIDIA tidak dipakai (0 MB VRAM).
                    </p>
                  ) : whisperInfo?.cuda_ready ? (
                    <p className="rounded-md border border-neon/40 bg-neon/[0.07] px-2.5 py-1.5 text-[10px] leading-relaxed text-neon">
                      GPU CUDA aktif (<span className="font-mono">{whisperInfo.compute_type ?? "int8_float16"}</span>) —
                      VRAM otomatis dikosongkan selesai render.
                    </p>
                  ) : whisperInfo?.cuda_detected ? (
                    <p className="rounded-md border border-warn/40 bg-warn/[0.08] px-2.5 py-1.5 text-[10px] leading-relaxed text-warn">
                      GPU NVIDIA terdeteksi. Untuk akselerasi RTX, jalankan{" "}
                      <span className="font-mono">pip install nvidia-cublas-cu12 nvidia-cudnn-cu12</span> lalu restart
                      backend.
                    </p>
                  ) : (
                    <p className="hint">
                      Berjalan di CPU (<span className="font-mono">int8</span>) — disarankan model{" "}
                      <span className="font-mono">small</span>.
                    </p>
                  )}
                </div>
              )}
              {!wordLevel && !hasTranscript && (
                <p className="rounded-md border border-warn/40 bg-warn/[0.08] px-2.5 py-1.5 text-[11px] leading-relaxed text-warn">
                  Video ini tidak memiliki transkrip YouTube. Aktifkan <strong>Word-level (Whisper)</strong> agar
                  subtitle tetap dibuat.
                </p>
              )}

              <div className="flex flex-col gap-2.5 rounded-lg border border-edge bg-base/40 p-2.5">
                <div>
                  <div className="mb-1 flex items-baseline justify-between">
                    <span className="label">Posisi subtitle</span>
                    <span className="font-mono text-[12px] tnum text-ink">
                      {Math.round(subtitlePosition * 100)}%
                    </span>
                  </div>
                  <div className="mb-2 grid grid-cols-4 gap-1">
                    {SUB_POS_PRESETS.map((p) => {
                      const on = Math.abs(subtitlePosition - p.value) < 0.02;
                      return (
                        <button
                          key={p.label}
                          type="button"
                          onClick={() => setSubtitlePosition(p.value)}
                          aria-pressed={on}
                          className={`rounded-md border px-1.5 py-1 text-[10px] font-medium transition ${
                            on
                              ? "border-accent/60 bg-accent/[0.1] text-ink"
                              : "border-edge bg-panel text-muted hover:border-edgeStrong hover:text-ink"
                          }`}
                        >
                          {p.label}
                        </button>
                      );
                    })}
                  </div>
                  <input
                    type="range"
                    min={2}
                    max={85}
                    value={Math.round(subtitlePosition * 100)}
                    onChange={(e) => setSubtitlePosition(Number(e.target.value) / 100)}
                    className="range"
                    aria-label="Posisi vertikal subtitle"
                  />
                  <div className="flex justify-between text-[10px] text-dim">
                    <span>bawah</span>
                    <span>tengah</span>
                    <span>atas</span>
                  </div>
                  <p className="mt-1 text-[10px] text-dim">
                    Bisa juga geser langsung teks subtitle di pratinjau video.
                  </p>
                </div>

                <div>
                  <span className="mb-1 block label">Perataan</span>
                  <div className="grid grid-cols-3 gap-1">
                    {SUB_ALIGNS.map(({ value, label, icon: Icon }) => {
                      const on = subtitleAlign === value;
                      return (
                        <button
                          key={value}
                          type="button"
                          onClick={() => setSubtitleAlign(value)}
                          aria-pressed={on}
                          className={`flex items-center justify-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                            on
                              ? "border-neon/60 bg-neon/[0.08] text-ink"
                              : "border-edge bg-panel text-muted hover:border-edgeStrong hover:text-ink"
                          }`}
                        >
                          <Icon className="h-3 w-3" />
                          {label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <span className="mb-1 block label">Ukuran teks</span>
                  <div className="grid grid-cols-3 gap-1">
                    {SUB_SCALES.map((sc) => {
                      const on = Math.abs(subtitleScale - sc.value) < 0.05;
                      return (
                        <button
                          key={sc.label}
                          type="button"
                          onClick={() => setSubtitleScale(sc.value)}
                          aria-pressed={on}
                          className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                            on
                              ? "border-neon/60 bg-neon/[0.08] text-ink"
                              : "border-edge bg-panel text-muted hover:border-edgeStrong hover:text-ink"
                          }`}
                        >
                          {sc.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <p className="hint">Tanpa subtitle — video dirender apa adanya.</p>
          )}
        </div>

        <Divider />

        <div>
          <div className="mb-2 flex items-baseline justify-between">
            <span className="label">Resolusi</span>
            <span className="hint">vertikal 9:16</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {RESOLUTIONS.map((r) => {
              const on = resolution === r.value;
              return (
                <button
                  key={r.value}
                  type="button"
                  onClick={() => setResolution(r.value)}
                  aria-pressed={on}
                  className={`rounded-lg border px-2.5 py-2 text-left transition duration-150 ${
                    on
                      ? "border-neon/60 bg-neon/[0.08]"
                      : "border-edge bg-base/40 hover:border-edgeStrong hover:bg-raised/50"
                  }`}
                >
                  <span className={`block text-[12px] font-semibold ${on ? "text-ink" : "text-muted"}`}>
                    {r.label}
                  </span>
                  <span className="mt-0.5 block text-[10px] text-dim">{r.hint}</span>
                </button>
              );
            })}
          </div>
        </div>

        <Divider />

        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 label">
              <Youtube className="h-3.5 w-3.5 text-accent" />
              Otomasi YouTube Shorts
            </span>
          </div>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-edge bg-base/40 px-2.5 py-2">
            <span className="text-[12px] text-muted">
              Siapkan draft otomatis
              <span className="block text-[10px] text-dim">Buat judul, deskripsi & #Shorts ke antrean</span>
            </span>
            <input
              type="checkbox"
              checked={autoPrepare}
              onChange={(e) => setAutoPrepare(e.target.checked)}
              className="switch"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-edge bg-base/40 px-2.5 py-2">
            <span className="text-[12px] text-muted">
              Upload otomatis selesai render
              <span className="block text-[10px] text-dim">Butuh akun YouTube terhubung di sidebar</span>
            </span>
            <input
              type="checkbox"
              checked={autoUpload}
              onChange={(e) => setAutoUpload(e.target.checked)}
              className="switch"
            />
          </label>

          {(autoPrepare || autoUpload) && (
            <div className="flex flex-col gap-2 rounded-lg border border-edge bg-base/40 p-2.5">
              <div>
                <span className="mb-1 block label">Privasi default</span>
                <div className="grid grid-cols-3 gap-1">
                  {(
                    [
                      ["private", "Private"],
                      ["unlisted", "Unlisted"],
                      ["public", "Public"],
                    ] as [PublishPrivacy, string][]
                  ).map(([val, lbl]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setPublishPrivacy(val)}
                      className={`rounded-md border px-2 py-1 text-[10px] font-medium transition ${
                        publishPrivacy === val
                          ? "border-accent/60 bg-accent/[0.1] text-ink"
                          : "border-edge bg-panel text-muted hover:text-ink"
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <span className="mb-1 block label">Hashtag default</span>
                <input
                  value={publishHashtags}
                  onChange={(e) => setPublishHashtags(e.target.value)}
                  className="field h-7 text-[11px]"
                  placeholder="#Shorts #Podcast"
                />
              </div>
              <label className="flex cursor-pointer items-center justify-between text-[11px] text-muted">
                <span>Sertakan link kredit sumber</span>
                <input
                  type="checkbox"
                  checked={publishCredit}
                  onChange={(e) => setPublishCredit(e.target.checked)}
                  className="switch"
                />
              </label>
              <label className="flex cursor-pointer items-center justify-between text-[11px] text-muted">
                <span>Judul AI (Gemini API)</span>
                <input
                  type="checkbox"
                  checked={publishUseAi}
                  onChange={(e) => setPublishUseAi(e.target.checked)}
                  className="switch"
                />
              </label>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}