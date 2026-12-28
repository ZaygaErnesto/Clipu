from clipu import transcribe


def test_missing_media_returns_empty():
    assert transcribe.transcribe_words("does/not/exist.mp4") == []


def test_empty_path_returns_empty():
    assert transcribe.transcribe_words("") == []


def test_cache_path_varies_with_model(tmp_path, monkeypatch):
    monkeypatch.setattr(transcribe, "WORDS_DIR", tmp_path)
    assert transcribe.cache_path("vid:1:2", "base", "id") != transcribe.cache_path("vid:1:2", "small", "id")


def test_transcribe_reuses_disk_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(transcribe, "WORDS_DIR", tmp_path)
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"not-a-real-video")

    key = "vid:1.00:2.00"
    words = [{"start": 0.0, "end": 0.5, "text": "halo"}]
    path = transcribe.cache_path(key, transcribe.DEFAULT_MODEL, transcribe.DEFAULT_LANGUAGE)
    transcribe._write_cache(path, key, transcribe.DEFAULT_MODEL, transcribe.DEFAULT_LANGUAGE, words)

    # Cache hit must short-circuit before faster-whisper is ever imported.
    assert transcribe.transcribe_words(str(media), cache_key=key) == words


def test_build_initial_prompt_indonesian_includes_title():
    prompt = transcribe.build_initial_prompt("id", "Podcast Seru Banget")
    assert prompt is not None
    assert "bahasa Indonesia" in prompt
    assert "Podcast Seru Banget" in prompt


def test_runtime_info_reports_expected_keys():
    info = transcribe.runtime_info()
    assert {"available", "cuda_detected", "cuda_ready", "device", "compute_type", "default_model", "loaded_models"} <= set(info)
    assert info["device"] in ("cuda", "cpu") or isinstance(info["device"], str)


def test_preferred_cpu_overrides_cuda_ready(monkeypatch):
    monkeypatch.setattr(transcribe, "_check_cuda", lambda: (True, True))
    dev_auto, comp_auto, _, _ = transcribe._resolve_device_and_compute("auto")
    assert dev_auto == "cuda"
    assert comp_auto == "int8_float16"

    dev_cpu, comp_cpu, _, _ = transcribe._resolve_device_and_compute("cpu")
    assert dev_cpu == "cpu"
    assert comp_cpu == "int8"


def test_unload_models_respects_active_jobs_and_cuda_only():
    transcribe._models.clear()
    transcribe._models[("small", "cuda")] = object()
    transcribe._models[("small", "cpu")] = object()

    transcribe._active_jobs = 1
    assert transcribe.unload_models(cuda_only=True) == 0
    assert len(transcribe._models) == 2

    transcribe._active_jobs = 0
    assert transcribe.unload_models(cuda_only=True) == 1
    assert ("small", "cuda") not in transcribe._models
    assert ("small", "cpu") in transcribe._models

    assert transcribe.unload_models(cuda_only=False) == 1
    assert len(transcribe._models) == 0
