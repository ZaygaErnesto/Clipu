"""
ClipU Web Interface - Streamlit Dashboard
Run with: streamlit run app.py
"""
import os
import sys
from pathlib import Path
import streamlit as st
import numpy as np
import matplotlib.pyplot as plt

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Ensure MPLCONFIGDIR is in temp directory
os.environ["MPLCONFIGDIR"] = str(BASE_DIR / ".temp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from clipu.config import OUTPUT_DIR, get_ffmpeg_path
from clipu.extractor import VideoExtractor
from clipu.analyzer import HeatmapAnalyzer
from clipu.aligner import BoundaryAligner
from clipu.processor import VideoProcessor

st.set_page_config(
    page_title="ClipU - YouTube Heatmap Clipper",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-title {
        font-size: 2.3rem;
        font-weight: 700;
        color: #FF0055;
        margin-bottom: 0px;
    }
    .sub-title {
        font-size: 1.05rem;
        color: #888888;
        margin-bottom: 25px;
    }
    .metric-box {
        background-color: #1a1a24;
        padding: 15px;
        border-radius: 10px;
        border-left: 4px solid #FF0055;
    }
</style>
""", unsafe_allow_html=True)

def format_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

# Title Header
st.markdown('<div class="main-title">🎬 ClipU AI Studio</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">Potong klip YouTube otomatis berdasarkan bagian paling sering di-rewind penonton (Heatmap)</div>', unsafe_allow_html=True)

# Sidebar Configuration
with st.sidebar:
    st.header("⚙️ Pengaturan Klip")
    num_clips = st.slider("Jumlah Klip Terbaik", min_value=1, max_value=6, value=3, step=1)
    duration = st.slider("Target Durasi per Klip (detik)", min_value=15, max_value=90, value=45, step=5)
    mode = st.selectbox(
        "Format & Aspek Rasio",
        options=["blur", "crop", "original"],
        format_func=lambda x: {
            "blur": "📱 9:16 Shorts/TikTok (Blurred Background)",
            "crop": "📐 9:16 Center Crop",
            "original": "🖥️ 16:9 Rasio Asli"
        }[x]
    )
    align_speech = st.checkbox("Smart Sentence Boundary Alignment", value=True, help="Menyelaraskan potongan dengan jeda kalimat agar tidak terpotong di tengah kata.")
    
    st.divider()
    try:
        ffmpeg_bin = get_ffmpeg_path()
        st.success("FFmpeg Engine Ready")
    except Exception as e:
        st.error(f"FFmpeg Error: {e}")

# Main Content - Input Form
col1, col2 = st.columns([4, 1])
with col1:
    youtube_url = st.text_input(
        "Masukkan URL Video YouTube:",
        placeholder="https://www.youtube.com/watch?v=..."
    )
with col2:
    st.write("")
    st.write("")
    analyze_btn = st.button("🔍 Analisis Heatmap", use_container_width=True, type="primary")

# Session state initialization
if "video_info" not in st.session_state:
    st.session_state.video_info = None
if "heatmap" not in st.session_state:
    st.session_state.heatmap = None
if "candidates" not in st.session_state:
    st.session_state.candidates = None
if "transcripts" not in st.session_state:
    st.session_state.transcripts = None

if analyze_btn and youtube_url:
    with st.spinner("Mengambil metadata YouTube dan kurva Most Replayed..."):
        try:
            extractor = VideoExtractor(youtube_url)
            info = extractor.fetch_metadata()
            heatmap = extractor.get_heatmap_data()
            transcripts = extractor.fetch_transcripts() if align_speech else []
            
            st.session_state.video_info = info
            st.session_state.heatmap = heatmap
            st.session_state.transcripts = transcripts
            
            # Analyze peaks
            analyzer = HeatmapAnalyzer(
                heatmap_data=heatmap,
                video_duration=info.get("duration", 0),
                target_clip_duration=duration
            )
            candidates = analyzer.find_best_clips(top_k=num_clips)
            
            # Sentence Alignment if enabled
            if align_speech and transcripts:
                aligner = BoundaryAligner(transcripts)
                for c in candidates:
                    res = aligner.align_window(c['start_time'], c['end_time'], info.get("duration", 0))
                    if res['aligned']:
                        c['start_time'] = res['start_time']
                        c['end_time'] = res['end_time']
                        c['duration'] = round(res['end_time'] - res['start_time'], 2)
                        c['is_aligned'] = True
                    else:
                        c['is_aligned'] = False
                        
            st.session_state.candidates = candidates
            st.success("Analisis grafik penonton berhasil!")
        except Exception as e:
            st.error(f"Gagal memproses video: {e}")

# Display Results if Analysis Exists
if st.session_state.video_info and st.session_state.candidates:
    info = st.session_state.video_info
    heatmap = st.session_state.heatmap
    candidates = st.session_state.candidates
    
    # Video Card
    st.markdown("---")
    v_col1, v_col2 = st.columns([1, 3])
    with v_col1:
        thumbnail = info.get("thumbnail")
        if thumbnail:
            st.image(thumbnail, use_container_width=True)
    with v_col2:
        st.subheader(info.get("title", "Judul Video"))
        st.write(f"**Channel:** {info.get('uploader')} | **Total Durasi:** {format_time(info.get('duration', 0))}")
        if heatmap:
            st.info(f"📊 Ditemukan **{len(heatmap)}** titik data heatmap 'Most Replayed' dari penonton asli.")
        else:
            st.warning("⚠️ Data heatmap tidak ditemukan pada video ini, sistem menggunakan estimasi segmen merata.")

    # Visualization of Heatmap Graph
    if heatmap:
        st.markdown("### 📈 Visualisasi Grafik 'Most Replayed' & Titik Potongan")
        times = [(p['start_time'] + p['end_time']) / 2.0 for p in heatmap]
        values = [p.get('value', 0.0) for p in heatmap]
        
        fig, ax = plt.subplots(figsize=(12, 3.2))
        ax.plot(times, values, color="#FF0055", linewidth=2.2, label="Intensitas Replay Penonton")
        ax.fill_between(times, values, color="#FF0055", alpha=0.25)
        
        # Highlight candidates
        colors = ["#00FFAA", "#FFAA00", "#00BFFF", "#FF00FF", "#FFFF00", "#7FFF00"]
        for idx, c in enumerate(candidates):
            c_color = colors[idx % len(colors)]
            ax.axvspan(c['start_time'], c['end_time'], color=c_color, alpha=0.35, label=f"Klip #{c['rank']} ({format_time(c['start_time'])}-{format_time(c['end_time'])})")
            ax.axvline(c['peak_time'], color=c_color, linestyle="--", linewidth=1.5)
            
        ax.set_facecolor("#0E1117")
        fig.patch.set_facecolor("#0E1117")
        ax.tick_params(colors="#CCCCCC")
        ax.spines['bottom'].set_color('#444444')
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_color('#444444')
        ax.set_xlabel("Waktu Video (detik)", color="#CCCCCC")
        ax.set_ylabel("Skor Replay", color="#CCCCCC")
        ax.legend(facecolor="#1A1A24", edgecolor="#444444", labelcolor="#FFFFFF", loc="upper right")
        
        st.pyplot(fig)

    # Candidate Clips List
    st.markdown("### ✂️ Daftar Kandidat Klip Terdeteksi")
    
    cols = st.columns(len(candidates))
    for idx, c in enumerate(candidates):
        with cols[idx]:
            st.markdown(f"""
            <div style="background-color: #1A1A24; border: 1px solid #333344; border-radius: 10px; padding: 15px; margin-bottom: 10px;">
                <h4 style="color: #00FFAA; margin-top:0;">Klip #{c['rank']}</h4>
                <p style="margin: 4px 0;"><b>Puncak Replay:</b> {format_time(c['peak_time'])}</p>
                <p style="margin: 4px 0;"><b>Rentang Waktu:</b> {format_time(c['start_time'])} - {format_time(c['end_time'])}</p>
                <p style="margin: 4px 0;"><b>Durasi:</b> {c['duration']} detik</p>
                <p style="margin: 4px 0;"><b>Status:</b> {'✅ Terselaraskan Ucapan' if c.get('is_aligned') else '⏱️ Waktu Presisi'}</p>
            </div>
            """, unsafe_allow_html=True)
            
            # Action button to render this specific clip
            clip_key = f"render_{c['rank']}"
            if st.button(f"🎬 Render Klip #{c['rank']}", key=clip_key, use_container_width=True):
                with st.spinner(f"Sedang mengunduh segmen & merender ke vertikal 9:16..."):
                    extractor = VideoExtractor(youtube_url)
                    processor = VideoProcessor(ffmpeg_bin)
                    
                    import re
                    clean_title = re.sub(r'[\\/*?:"<>|]', "", info.get("title", "clip")).strip()[:35]
                    temp_name = f"temp_{clean_title}_{c['rank']}.mp4"
                    out_name = f"{clean_title}_clip{c['rank']}_{int(c['start_time'])}s_to_{int(c['end_time'])}s_{mode}.mp4"
                    out_path = str(OUTPUT_DIR / out_name)
                    
                    try:
                        raw_seg = extractor.download_segment(c['start_time'], c['end_time'], temp_name)
                        final_clip = processor.convert_to_vertical(raw_seg, out_path, mode=mode)
                        if os.path.exists(raw_seg):
                            os.remove(raw_seg)
                        st.session_state[f"video_path_{c['rank']}"] = final_clip
                        st.success(f"Klip #{c['rank']} berhasil dirender!")
                    except Exception as err:
                        st.error(f"Gagal merender: {err}")
            
            # Video Player Preview if rendered
            if f"video_path_{c['rank']}" in st.session_state:
                v_path = st.session_state[f"video_path_{c['rank']}"]
                if os.path.exists(v_path):
                    st.video(v_path)
                    with open(v_path, "rb") as file_bytes:
                        st.download_button(
                            label=f"⬇️ Download Klip #{c['rank']}",
                            data=file_bytes,
                            file_name=os.path.basename(v_path),
                            mime="video/mp4",
                            key=f"dl_{c['rank']}",
                            use_container_width=True
                        )

    # Render All Button
    st.markdown("---")
    if st.button("🚀 Render Semua Klip Sekaligus", type="primary", use_container_width=True):
        progress_bar = st.progress(0)
        status_text = st.empty()
        extractor = VideoExtractor(youtube_url)
        processor = VideoProcessor(ffmpeg_bin)
        
        import re
        clean_title = re.sub(r'[\\/*?:"<>|]', "", info.get("title", "clip")).strip()[:35]
        
        for idx, c in enumerate(candidates):
            status_text.text(f"Merender Klip #{c['rank']} ({idx+1}/{len(candidates)})...")
            temp_name = f"temp_{clean_title}_{c['rank']}.mp4"
            out_name = f"{clean_title}_clip{c['rank']}_{int(c['start_time'])}s_to_{int(c['end_time'])}s_{mode}.mp4"
            out_path = str(OUTPUT_DIR / out_name)
            
            try:
                raw_seg = extractor.download_segment(c['start_time'], c['end_time'], temp_name)
                final_clip = processor.convert_to_vertical(raw_seg, out_path, mode=mode)
                if os.path.exists(raw_seg):
                    os.remove(raw_seg)
                st.session_state[f"video_path_{c['rank']}"] = final_clip
            except Exception as e:
                st.error(f"Klip #{c['rank']} gagal: {e}")
                
            progress_bar.progress((idx + 1) / len(candidates))
            
        status_text.text("Semua klip selesai dirender!")
        st.rerun()
