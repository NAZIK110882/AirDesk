from air_desk.voice import command_from_text


def test_voice_recognizes_only_fixed_ukrainian_phrases():
    assert command_from_text("  РЕЖИМ   ПОЛОТНО ") == "canvas"
    assert command_from_text("очистити полотно") == "clear"
    assert command_from_text("включи пожалуйста полотно") is None

