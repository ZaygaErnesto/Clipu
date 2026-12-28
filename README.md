# 🎬 ClipU – YouTube Shorts AI Video Clipper

**ClipU** adalah **Web Studio** (FastAPI + React) sekaligus CLI untuk memotong video YouTube panjang menjadi klip vertikal pendek (**YouTube Shorts, TikTok, Reels**) secara otomatis — lengkap dengan **subtitle word-level Faster-Whisper**, **editor teks & posisi subtitle interaktif**, dan **otomasi persiapan hingga upload ke YouTube Shorts**.

> ⚠️ **Catatan soal data replay YouTube:** Tidak semua video memiliki kurva *"Most Replayed"*. Jika data tidak tersedia, ClipU otomatis beralih ke **mode fallback** (segmen merata dengan filter intro/outro dan penyelarasan batas kalimat).

---

## ✨ Fitur Utama

### 1. Deteksi Klip Cerdas (Tanpa Batas)
- **Semua Puncak Naik Otomatis:** Menganalisis kurva replay penonton dan memasukkan seluruh bagian yang naik tanpa batas jumlah klip (*anti-overlap*, peringkat berdasarkan skor).
- **Hook-First Windowing & Sentence Snap:** Puncak momen diletakkan di awal klip (~30%) dan titik potong otomatis diselaraskan ke batas kalimat transkrip.
- **Klip Manual & Sortir Fleksibel:** Tambah klip manual langsung dari posisi *playhead*, urutkan berdasarkan **Skor** atau **Urutan waktu**, centang klip tertentu untuk **Render terpilih**, atau **Render semua**.

### 2. Framing Vertikal 9:16 & Audio
- **4 Mode Framing:** `Blur Canvas` (latar blur cepat 1/4 resolusi), `Center Crop` (geser fokus manual + **Smart Crop** deteksi wajah OpenCV), `Split` (podcast atas–bawah), dan `Original` (16:9).
- **Normalisasi Audio EBU R128:** Two-pass `loudnorm` agar volume konsisten (otomatis dilewati pada pratinjau cepat 6 detik).
- **Pratinjau & Safe Zone:** Tombol **Loop** otomatis per klip, overlay **Safe zone** TikTok/Reels/Shorts, dan **Pratinjau 6 detik** langsung di kartu klip.

### 3. Subtitle Akurat (ASS + Faster-Whisper)
- **4 Preset Gaya:** `Karaoke` (sweep crimson), `Clean` (putih bersih), `Bold` (kapital + sweep kuning), dan `Box` (kotak gelap).
- **Word-Level Faster-Whisper:** Pilihan bahasa (`Indonesia`, `Otomatis`, `English`), model (`base`, `small`, `medium`, `large-v3-turbo`), decoding `beam_size=5` dengan `initial_prompt` dari judul video, serta pembersihan tag non-ucapan (`[Musik]`, `[Tertawa]`) dan overlap auto-caption YouTube.
- **Switch GPU CUDA / CPU:** Otomatis mendeteksi GPU NVIDIA (`int8_float16` ramah VRAM 4 GB), bisa dipaksa ke **CPU saja** langsung dari UI, dan **otomatis mengosongkan VRAM** selesai render.
- **Editor Subtitle & Posisi Interaktif:** Modal **Edit teks** (dengan **Cari & Ganti semua** dan edit waktu per baris), preset posisi (**Bawah / TikTok / Tengah / Atas**), **drag langsung teks subtitle di pratinjau**, perataan (**Kiri / Tengah / Kanan**), dan ukuran teks.

### 4. Performa, Cache & Keandalan
- **Stream-copy segment download** dengan batas resolusi, timeout & auto-reconnect FFmpeg, serta dukungan JS runtime (`node`/`deno`/`bun`) untuk `yt-dlp`.
- **Progres FFmpeg Real-Time (SSE)** 0–100% dengan tombol **Batal** untuk render tunggal, batch, maupun upload.
- **Manajemen Output:** Riwayat file output tahan refresh, unduh satuan/ZIP streaming, serta indikator ukuran & tombol **Bersihkan cache** di sidebar.

### 5. Otomasi Upload YouTube Shorts
- **Auto-Prepare Metadata:** Otomatis menyusun judul (`≤ 100` karakter + `#Shorts`), deskripsi, kredit link video sumber beserta timestamp, dan tags (opsional polesan judul AI lewat `GEMINI_API_KEY`).
- **Antrean Persisten SQLite** (`.temp/publish_queue.db`), validasi syarat Shorts (`9:16` & `≤ 180s`), salin metadata 1-klik, dan penjadwalan tayang bertahap (`publishAt`).
- **OAuth 2.0 + Resumable Upload:** Koneksi akun YouTube lokal aman (`.secrets/`), upload chunked dengan progres SSE & pembatalan, serta tautan langsung ke **YouTube Studio**.

---

## 📋 Persyaratan Sistem

- **Python 3.10+** *(disarankan Python 3.11+ untuk dukungan `yt-dlp` jangka panjang)*
- **Node.js 18+** (untuk Web Studio React/Vite)
- **FFmpeg** *(otomatis disiapkan via `imageio-ffmpeg` di folder `bin/` saat pertama kali dijalankan)*
- *(Opsional)* **GPU NVIDIA (CUDA)** untuk mempercepat transkripsi Faster-Whisper

---

## 🚀 Instalasi

### 1. Clone & Siapkan Virtual Environment (`.venv`)

```bash
git clone https://github.com/ZaygaErnesto/Clipu.git
cd Clipu
python -m venv .venv
```

Aktifkan `.venv` lalu install dependensi:

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt faster-whisper google-api-python-client google-auth-oauthlib google-auth-httplib2
```

**macOS / Linux:**
```bash
source .venv/bin/activate
pip install -r requirements.txt faster-whisper google-api-python-client google-auth-oauthlib google-auth-httplib2
```

> *(Opsional — Akselerasi GPU NVIDIA untuk Whisper):*
> ```bash
> pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
> ```

### 2. Install Dependensi Frontend

```bash
cd frontend
npm install
cd ..
```

### 3. *(Opsional)* Konfigurasi Environment Variables

Salin `.env.example` menjadi `.env` (atau set langsung di shell) bila ingin mengubah preset, cookies YouTube, atau `GEMINI_API_KEY`:

```bash
cp .env.example .env
```

---

## 🖥️ Cara Mengoperasikan Web Studio

### Menjalankan Server (Backend + Frontend)

**Windows (PowerShell):**
```powershell
.\run_dev.ps1
```

**macOS / Linux:**
```bash
chmod +x run_dev.sh
./run_dev.sh
```

> Script otomatis mendeteksi `.venv` bila tersedia.

Buka di browser:
- **Web Studio:** http://localhost:5173
- **API Docs (Swagger):** http://127.0.0.1:8000/docs

### Alur Kerja Cepat di Browser
1. Tempel URL YouTube di bar atas, atur **Durasi** target (15–90s) dan **Snap kalimat**, lalu klik **Analisis video**.
2. Pilih klip yang diinginkan (putar otomatis *loop* di pratinjau), rapikan *in/out cut* di panel **Rapikan klip** atau tambah **+ Klip manual**.
3. Di panel **Setelan ekspor**:
   - Pilih mode framing (`Blur`, `Center crop` + **Smart crop**, `Split`, `Original`) dan resolusi (`1080p` / `720p`).
   - Aktifkan **Subtitle** → pilih gaya, bahasa (`Indonesia`), **Word-level (Whisper)**, model (`small` / `large-v3-turbo`), dan perangkat (**GPU / Otomatis** atau **CPU saja**).
   - Aktifkan **Safe zone** di pratinjau lalu **geser teks subtitle** ke posisi yang diinginkan.
4. *(Opsional)* Klik **Edit teks** pada kartu klip untuk mengoreksi kata/nama tokoh dengan cepat sebelum render.
5. Centang beberapa klip lalu klik **Render terpilih**, atau klik **Render semua** / **Render klip**.
6. Klik **Siapkan YT** pada klip yang selesai dirender (atau aktifkan **Siapkan draft otomatis** / **Upload otomatis** di Setelan ekspor), lalu buka **Antrean YT** untuk mengedit metadata, salin, atau upload ke YouTube Shorts.

---

## 🔐 Setup Otomasi Upload YouTube Shorts (Opsional)

Mode **Draft & Antrean lokal** bisa langsung digunakan tanpa konfigurasi apa pun. Untuk mengaktifkan **upload langsung ke YouTube**:

1. Buka [Google Cloud Console](https://console.cloud.google.com/) dan buat project baru.
2. Masuk ke **APIs & Services → Library**, aktifkan **YouTube Data API v3**.
3. Konfigurasi **OAuth consent screen / Google Auth Platform**:
   - User type: **External** (Publishing status: **Testing**).
   - Pada tab **Audience → Test users**, tambahkan alamat email akun YouTube Anda.
4. Di **Clients / Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized redirect URIs: `http://127.0.0.1:8000/api/youtube/callback`
5. Unduh file JSON kredensial dan simpan ke:
   ```text
   .secrets/youtube_client_secret.json
   ```
6. Restart backend, lalu klik tombol **Hubungkan** pada panel **YouTube Shorts** di sidebar kiri.

---

## 🛠️ Penggunaan via CLI

```bash
# Potong klip otomatis
python main.py --url "https://www.youtube.com/watch?v=VIDEO_ID" --duration 45

# Mode crop + smart crop (deteksi wajah) + subtitle karaoke word-level
python main.py --url "https://www.youtube.com/watch?v=VIDEO_ID" \
  --mode crop --smart-crop --subtitles --subtitle-style karaoke --word-level

# Mode split-screen podcast dengan posisi subtitle 25% dari bawah
python main.py --url "https://www.youtube.com/watch?v=VIDEO_ID" \
  --mode split --subtitles --subtitle-position 0.25

# Strategi unduh: auto | segment | full
python main.py --url "https://www.youtube.com/watch?v=VIDEO_ID" --download segment
```

---

## ⚙️ Variabel Lingkungan Opsional

| Variabel | Default | Fungsi |
|---|---|---|
| `CLIPU_WHISPER_MODEL` | `small` | Model Whisper default (`base`, `small`, `medium`, `large-v3-turbo`) |
| `CLIPU_WHISPER_DEVICE` | `auto` | Perangkat Whisper (`auto` untuk GPU bila tersedia, atau `cpu`) |
| `CLIPU_WHISPER_COMPUTE_TYPE` | *(otomatis)* | `int8_float16` di CUDA, `int8` di CPU |
| `CLIPU_WHISPER_LANGUAGE` | *(dari UI)* | Paksa bahasa default (`id`, `en`, dll.) |
| `CLIPU_X264_PRESET` | `veryfast` | Preset kecepatan/kualitas `libx264` |
| `CLIPU_VIDEO_ENCODER` | `libx264` | Encoder video (`libx264`, `nvenc`, `qsv`, `amf`) |
| `CLIPU_RENDER_CONCURRENCY` | `2` | Batas job render paralel di backend |
| `CLIPU_SEGMENT_MAX_HEIGHT` | `1080` | Batas resolusi maksimal unduhan segmen |
| `CLIPU_SOURCE_MAX_HEIGHT` | `720` | Batas resolusi maksimal unduhan video penuh |
| `CLIPU_SOCKET_TIMEOUT` | `20` | Timeout jaringan `yt-dlp`/FFmpeg (detik) |
| `CLIPU_COOKIES_FILE` | *(kosong)* | Path ke file `cookies.txt` untuk `yt-dlp` |
| `CLIPU_COOKIES_FROM_BROWSER` | *(kosong)* | Ambil cookies langsung dari browser (mis. `chrome`) |
| `CLIPU_YT_REDIRECT_URI` | `http://127.0.0.1:8000/api/youtube/callback` | Redirect URI OAuth 2.0 YouTube |
| `CLIPU_FRONTEND_URL` | `http://localhost:5173` | URL redirect setelah OAuth selesai |
| `GEMINI_API_KEY` | *(kosong)* | API key opsional untuk polesan judul/deskripsi AI |

---

## 📁 Struktur Proyek

```text
clipu/
├── analyzer.py       # Deteksi puncak replay tanpa batas & fallback
├── aligner.py        # Penyelarasan batas kalimat dari transkrip
├── cli.py            # Entrypoint CLI
├── config.py         # Konfigurasi path & FFmpeg bundled
├── engine.py         # Orchestrator analyze, extract_subtitles, render_clip
├── extractor.py      # Ekstraksi metadata, transkrip, & unduhan yt-dlp
├── processor.py      # Reformat 9:16, blur/crop/split, loudnorm, progress FFmpeg
├── subtitles.py      # Generator ASS, escaping, anti-overlap, & alignment
├── transcribe.py     # Faster-Whisper word-level + CUDA/CPU + auto-free VRAM
├── urls.py           # Validasi URL YouTube
├── vision.py         # Smart crop deteksi wajah (OpenCV)
└── publisher/        # Metadata Shorts, SQLite queue, OAuth 2.0, resumable upload
backend/
├── main.py           # FastAPI endpoints & SSE progress stream
└── task_manager.py   # Manajemen task background & pembatalan
frontend/             # React + TypeScript + Vite + Tailwind + Zustand
tests/                # Unit & API tests (pytest)
tools/validate.py     # Harness validasi ketersediaan heatmap
```

---

## 🧪 Menjalankan Pengujian

```bash
# Backend & engine tests
pytest -v

# Frontend typecheck & production build
cd frontend && npm run build
```

---

## 📄 Lisensi

Didistribusikan di bawah lisensi **MIT** — lihat file [LICENSE](LICENSE) untuk detailnya.
