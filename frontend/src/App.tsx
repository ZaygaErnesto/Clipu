import TopBar from "./components/TopBar";
import Sidebar from "./components/Sidebar";
import PreviewPlayer from "./components/PreviewPlayer";
import ConfigPanel from "./components/ConfigPanel";
import ClipList from "./components/ClipList";
import TrimBar from "./components/TrimBar";
import { useStudio } from "./store";
import { ClipboardPaste, Info, RotateCw, Scissors, TrendingUp, TriangleAlert, X } from "lucide-react";

const STEPS = [
  { n: "01", icon: ClipboardPaste, title: "Tempel URL", body: "Video YouTube panjang, live recap, atau podcast." },
  { n: "02", icon: TrendingUp, title: "Deteksi otomatis", body: "Semua bagian dengan grafik replay naik jadi kandidat klip." },
  { n: "03", icon: Scissors, title: "Rapikan & render", body: "Potong, atur framing 9:16, lalu ekspor MP4." },
];

function StartState() {
  return (
    <div className="flex flex-1 items-center justify-center overflow-y-auto px-6 py-10">
      <div className="w-full max-w-2xl animate-fade-up">
        <h2 className="max-w-[24ch] text-[24px] font-semibold leading-tight tracking-[-0.03em] text-ink">
          Satu video panjang, semua momen terbaik jadi klip.
        </h2>
        <p className="mt-2.5 max-w-[52ch] text-[13px] leading-relaxed text-muted">
          ClipU mendeteksi semua bagian yang ramai ditonton ulang tanpa batas jumlah klip, lalu memotongnya jadi
          klip vertikal. Tempel URL di bar atas untuk mulai.
        </p>

        <ol className="mt-9 grid gap-px overflow-hidden rounded-lg border border-edge bg-edge sm:grid-cols-3">
          {STEPS.map(({ n, icon: Icon, title, body }) => (
            <li key={n} className="flex flex-col gap-2 bg-panel px-4 py-3.5">
              <div className="flex items-center gap-2">
                <Icon className="h-3.5 w-3.5 text-accentSoft" />
                <span className="font-mono text-[10px] tnum text-dim">{n}</span>
                <span className="text-[12px] font-semibold text-ink">{title}</span>
              </div>
              <p className="text-[11px] leading-relaxed text-dim">{body}</p>
            </li>
          ))}
        </ol>

        <p className="mt-5 flex items-start gap-2 text-[11px] leading-relaxed text-dim">
          <Info className="mt-px h-3.5 w-3.5 shrink-0" />
          Butuh backend FastAPI, <span className="font-mono text-muted">yt-dlp</span>, dan FFmpeg aktif — status
          kesiapan ada di rail kiri.
        </p>
      </div>
    </div>
  );
}

function StudioSkeleton() {
  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 overflow-y-auto p-3 lg:grid-cols-[minmax(0,1fr)_360px]" aria-busy="true">
      <div className="flex min-h-0 flex-col gap-3">
        <div className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-edge/80 px-3.5 py-2.5">
            <div className="skeleton h-3.5 w-32" />
            <div className="skeleton h-4 w-20" />
          </div>
          <div className="skeleton aspect-video w-full rounded-none" />
          <div className="flex items-center gap-2 border-t border-edge/80 px-3.5 py-3">
            <div className="skeleton h-7 w-7 rounded-full" />
            <div className="skeleton h-3 w-24" />
          </div>
        </div>
        <div className="card flex flex-col gap-3 p-4">
          <div className="skeleton h-3.5 w-40" />
          <div className="grid grid-cols-2 gap-3">
            <div className="skeleton h-24" />
            <div className="skeleton h-24" />
          </div>
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <div className="card flex flex-col gap-3 p-4">
          <div className="skeleton h-3.5 w-28" />
          <div className="grid grid-cols-2 gap-1.5">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="skeleton h-14" />
            ))}
          </div>
          <div className="skeleton h-9" />
        </div>
        <div className="card flex-1 p-3">
          <div className="skeleton mb-3 h-3.5 w-32" />
          {[0, 1, 2].map((i) => (
            <div key={i} className="skeleton mb-2 h-20" />
          ))}
        </div>
      </div>
      <div className="card col-span-full p-3">
        <div className="skeleton mb-3 h-3.5 w-40" />
        <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="skeleton h-56" />
          ))}
        </div>
      </div>
      <p className="sr-only">Menganalisis video, mohon tunggu.</p>
    </div>
  );
}

export default function App() {
  const result = useStudio((s) => s.result);
  const error = useStudio((s) => s.error);
  const loading = useStudio((s) => s.loading);
  const clearError = useStudio((s) => s.clearError);
  const analyze = useStudio((s) => s.analyze);

  return (
    <div className="flex h-full min-h-0 flex-col bg-base lg:flex-row">
      <a
        href="#workspace"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2 focus:text-[12px] focus:text-ink focus:shadow-pop"
      >
        Lewati ke area kerja
      </a>

      <Sidebar />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <TopBar />

        {error && (
          <div
            role="alert"
            className="mx-3 mt-3 flex items-start gap-2.5 rounded-lg border border-danger/35 bg-danger/[0.07] px-3.5 py-2.5"
          >
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
            <p className="min-w-0 flex-1 text-[12px] leading-relaxed text-danger">{error}</p>
            <div className="flex shrink-0 items-center gap-1">
              <button
                type="button"
                onClick={() => void analyze()}
                disabled={loading}
                className="btn btn-ghost btn-sm border-danger/30 text-danger hover:border-danger/60 hover:bg-danger/10 hover:text-danger"
              >
                <RotateCw className="h-3 w-3" /> Coba lagi
              </button>
              <button
                type="button"
                onClick={clearError}
                className="btn btn-quiet btn-icon h-7 w-7 text-danger/70 hover:bg-danger/10 hover:text-danger"
                aria-label="Tutup pesan galat"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {!result ? (
          loading ? (
            <StudioSkeleton />
          ) : (
            <StartState />
          )
        ) : (
          <main
            id="workspace"
            className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-3"
          >
            <section className="grid shrink-0 items-start gap-3 xl:grid-cols-[minmax(0,1fr)_360px]">
              <div className="flex flex-col gap-3">
                <PreviewPlayer />
                <TrimBar />
              </div>
              <ConfigPanel />
            </section>

            <ClipList />
          </main>
        )}
      </div>
    </div>
  );
}