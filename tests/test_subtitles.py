from clipu.subtitles import _wrap_text, build_ass, expand_cues_to_words, group_units_to_cues, slice_units


def test_wrap_text_respects_max_chars():
    lines = _wrap_text("satu dua tiga empat lima enam tujuh", max_chars=12)
    assert len(lines) > 1
    assert all(len(line) <= 12 for line in lines)
    assert " ".join(lines) == "satu dua tiga empat lima enam tujuh"


def test_build_ass_uses_requested_canvas():
    units = [{"start": 0.0, "end": 1.0, "text": "halo dunia"}]
    ass = build_ass(units, 1920, 1080, style="clean")
    assert "PlayResX: 1920" in ass
    assert "PlayResY: 1080" in ass
    assert "Dialogue:" in ass
    assert "halo dunia" in ass


def test_build_ass_wraps_long_cue_into_multiple_lines():
    text = "ini kalimat yang sangat panjang sekali sampai harus dibungkus menjadi beberapa baris"
    ass = build_ass([{"start": 0.0, "end": 4.0, "text": text}], 720, 1280)
    dialogues = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogues) > 1


def test_build_ass_position_moves_margin():
    units = [{"start": 0.0, "end": 1.0, "text": "halo"}]
    low = build_ass(units, 1080, 1920, position=0.05)
    high = build_ass(units, 1080, 1920, position=0.40)
    # MarginV is the field before Encoding, so 0.05*1920=96 and 0.40*1920=768.
    assert ",60,60,96,1" in low
    assert ",60,60,768,1" in high


def test_build_ass_bold_preset_uppercases_and_sweeps():
    units = [{"start": 0.0, "end": 1.0, "text": "halo dunia"}]
    ass = build_ass(units, 1080, 1920, style="bold")
    assert "Style: Bold," in ass
    assert "HALO" in ass
    assert "\\kf" in ass


def test_build_ass_box_preset_uses_opaque_box_and_uppercase():
    units = [{"start": 0.0, "end": 1.0, "text": "halo"}]
    ass = build_ass(units, 1080, 1920, style="box")
    assert "Style: Box," in ass
    assert ",0,0,3,10,0,2," in ass
    assert "Dialogue: 0,0:00:00.00,0:00:01.00,Box," in ass
    assert "HALO" in ass
    assert "\\kf" not in ass


def test_slice_units_shifts_times_relative_to_clip():
    cues = [
        {"start": 100.0, "duration": 2.0, "text": "sebelum"},
        {"start": 105.0, "duration": 3.0, "text": "masuk"},
        {"start": 110.0, "duration": 2.0, "text": "sesudah"},
    ]
    units = slice_units(cues, start=104.0, end=109.0, offset=104.0)
    assert len(units) == 1
    assert units[0]["start"] == 1.0
    assert units[0]["end"] == 4.0
    assert units[0]["text"] == "masuk"


def test_build_ass_escapes_newlines_and_override_delimiters():
    units = [{"start": 0.0, "end": 2.0, "text": "halo\ndunia {tag} \\slash"}]
    clean = build_ass(units, 1920, 1080, style="clean")
    dialogues = [line for line in clean.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogues) == 1
    assert "halo dunia \\{tag\\} \\\\slash" in dialogues[0]

    karaoke = build_ass(units, 1920, 1080, style="karaoke")
    assert "\\{tag\\}" in karaoke
    assert "\\\\slash" in karaoke


def test_slice_units_strips_non_speech_and_clamps_overlap():
    cues = [
        {"start": 10.0, "duration": 5.0, "text": "halo dunia [Musik]"},
        {"start": 12.0, "duration": 3.0, "text": "[Tertawa]"},
        {"start": 12.5, "duration": 2.5, "text": "lanjut ngobrol"},
    ]
    units = slice_units(cues, start=10.0, end=16.0, offset=10.0)
    assert len(units) == 2
    assert units[0]["text"] == "halo dunia"
    assert units[0]["end"] == 2.5
    assert units[1]["text"] == "lanjut ngobrol"


def test_group_units_and_expand_cues_round_trip():
    words = [
        {"start": 0.0, "end": 0.5, "text": "halo"},
        {"start": 0.5, "end": 1.0, "text": "semuanya"},
        {"start": 2.5, "end": 3.0, "text": "oke"},
    ]
    cues = group_units_to_cues(words, max_chars=24, max_gap=0.8)
    assert len(cues) == 2
    assert cues[0]["text"] == "halo semuanya"
    assert cues[1]["text"] == "oke"

    expanded = expand_cues_to_words(cues)
    assert [w["text"] for w in expanded] == ["halo", "semuanya", "oke"]
    assert expanded[0]["start"] == 0.0
    assert expanded[1]["end"] == 1.0


def test_build_ass_supports_align_scale_and_top_position():
    units = [{"start": 0.0, "end": 1.0, "text": "tes posisi"}]
    base = build_ass(units, 1080, 1920, style="clean", position=0.10, align="center", font_scale=1.0)
    left_top = build_ass(units, 1080, 1920, style="clean", position=0.80, align="left", font_scale=1.2)
    right_mid = build_ass(units, 1080, 1920, style="clean", position=0.50, align="right", font_scale=0.85)

    # MarginV 0.80 * 1920 = 1536, Alignment=1 for left, 3 for right
    assert ",1,60,60,1536,1" in left_top
    assert ",3,60,60,960,1" in right_mid

    def _font_size(ass_text):
        for line in ass_text.splitlines():
            if line.startswith("Style: Clean,"):
                return int(line.split(",")[2])
        raise AssertionError("Clean style not found")

    assert _font_size(left_top) > _font_size(base) > _font_size(right_mid)
