from clipu.processor import VideoProcessor, build_blur_filter, parse_loudnorm_stats

LOUDNORM_STDERR = """
[Parsed_loudnorm_0 @ 000] 
{
\t"input_i" : "-27.61",
\t"input_tp" : "-11.20",
\t"input_lra" : "7.30",
\t"input_thresh" : "-37.90",
\t"output_i" : "-13.99",
\t"output_tp" : "-1.50",
\t"output_lra" : "7.30",
\t"output_thresh" : "-24.28",
\t"normalization_type" : "linear",
\t"target_offset" : "0.01"
}
"""


def test_audio_args_skip_loudnorm_without_audio_stream():
    processor = VideoProcessor.__new__(VideoProcessor)
    processor.loudness_lufs = -14.0

    assert processor._audio_args(has_audio=False) == ["-an"]

    args = processor._audio_args(has_audio=True)
    assert "-an" not in args
    assert "loudnorm=I=-14.0:TP=-1.5:LRA=11" in args


def test_audio_args_second_pass_uses_measured_values():
    processor = VideoProcessor.__new__(VideoProcessor)
    processor.loudness_lufs = -14.0
    measured = parse_loudnorm_stats(LOUDNORM_STDERR)

    args = processor._audio_args(has_audio=True, measured=measured)
    chain = args[args.index("-af") + 1]

    assert "measured_I=-27.61" in chain
    assert "measured_TP=-11.20" in chain
    assert "measured_thresh=-37.90" in chain
    assert "offset=0.01" in chain
    assert "linear=true" in chain


def test_parse_loudnorm_stats_ignores_silence_and_garbage():
    assert parse_loudnorm_stats("no json here") is None
    assert parse_loudnorm_stats('{"input_i": "-inf"}') is None
    assert parse_loudnorm_stats("{broken") is None


def test_measure_loudness_uses_same_segment_and_parses(monkeypatch):
    calls = []

    def fake_run_ffmpeg(cmd, cancel_event=None, cwd=None, total_duration=None, on_progress=None):
        calls.append(cmd)
        return 0, "", LOUDNORM_STDERR

    processor = VideoProcessor.__new__(VideoProcessor)
    processor.ffmpeg_path = "ffmpeg"
    processor.loudness_lufs = -14.0
    monkeypatch.setattr(processor, "_run_ffmpeg", fake_run_ffmpeg)

    measured = processor.measure_loudness("video.mp4", start_time=12.5, duration=30)

    assert measured["input_i"] == "-27.61"
    cmd = calls[0]
    assert cmd[cmd.index("-ss") + 1] == "12.500"
    assert cmd[cmd.index("-t") + 1] == "30.000"
    assert "print_format=json" in cmd[cmd.index("-af") + 1]


def test_audio_args_skip_loudnorm_when_normalize_disabled():
    processor = VideoProcessor.__new__(VideoProcessor)
    processor.loudness_lufs = -14.0

    args = processor._audio_args(has_audio=True, normalize_audio=False)
    assert "-af" not in args
    assert "aac" in args


def test_run_ffmpeg_reports_progress(monkeypatch):
    import io
    import clipu.processor as processor_module

    class FakeProc:
        def __init__(self, *args, **kwargs):
            self.stdout = io.StringIO(
                "out_time_us=5000000\nprogress=continue\nout_time_us=10000000\nprogress=end\n"
            )
            self.stderr = io.StringIO("")
            self.returncode = 0

        def poll(self):
            return self.returncode

    monkeypatch.setattr(processor_module.subprocess, "Popen", FakeProc)
    processor = VideoProcessor.__new__(VideoProcessor)
    updates = []

    code, _, _ = processor._run_ffmpeg(
        ["ffmpeg"],
        total_duration=20.0,
        on_progress=updates.append,
    )

    assert code == 0
    assert any(abs(p - 25.0) < 0.1 for p in updates)
    assert any(abs(p - 50.0) < 0.1 for p in updates)


def test_run_ffmpeg_cancels_active_process(monkeypatch):
    import io
    import threading
    import pytest
    import clipu.processor as processor_module
    from clipu.errors import JobCancelled

    class HangingProc:
        def __init__(self, *args, **kwargs):
            self.stdout = io.StringIO("")
            self.stderr = io.StringIO("")
            self.killed = False
            self.returncode = None

        def poll(self):
            return self.returncode

        def kill(self):
            self.killed = True
            self.returncode = -9

        def wait(self, timeout=None):
            return self.returncode

    holder = {}

    def make_proc(*args, **kwargs):
        proc = HangingProc()
        holder["proc"] = proc
        return proc

    monkeypatch.setattr(processor_module.subprocess, "Popen", make_proc)
    ev = threading.Event()
    ev.set()

    processor = VideoProcessor.__new__(VideoProcessor)
    with pytest.raises(JobCancelled):
        processor._run_ffmpeg(["ffmpeg"], cancel_event=ev)
    assert holder["proc"].killed is True



def test_has_audio_reads_ffmpeg_banner(monkeypatch):
    import clipu.processor as processor_module

    class Result:
        stderr = "Stream #0:1: Audio: aac (LC), 44100 Hz, stereo"

    processor = VideoProcessor.__new__(VideoProcessor)
    processor.ffmpeg_path = "ffmpeg"
    monkeypatch.setattr(processor_module.subprocess, "run", lambda *a, **k: Result())

    assert processor.has_audio("video.mp4")



def test_blur_filter_uses_quarter_resolution_background():
    chain = build_blur_filter(1080, 1920, blur_strength=25)
    assert "scale=270:480:force_original_aspect_ratio=increase" in chain
    assert "crop=270:480,boxblur=6:2,scale=1080:1920[bg]" in chain
    assert "scale=1080:-2[fg]" in chain


def test_blur_filter_clamps_tiny_canvases():
    chain = build_blur_filter(100, 100, blur_strength=25)
    assert "scale=64:64" in chain
    assert "boxblur=6:2" in chain