"""Проверка собранного exe: библиотеки внутри, голос и распознавание работают."""
import traceback

from .config import Config, data_dir


def run() -> int:
    report = data_dir() / "selftest.log"
    try:
        from .speech import Recognizer, Speaker, download_tts, setup_cache
        setup_cache(offline=False)      # до импорта onnx_asr

        import keyring  # noqa: F401
        import numpy as np
        import sounddevice  # noqa: F401
        import torch
        from silero_vad import load_silero_vad

        from PySide6.QtWidgets import QApplication

        from . import ui
        app = QApplication.instance() or QApplication([])
        window = ui.Window()
        for line in ("Ты: проверка", "AIDEX: работает", "Голос: 50% из 100 МБ"):
            window.on_line(line)
        for value in ui.STATES:
            window.set_state(value)
        assert not ui.logo().isNull(), "логотип не читается"
        assert window.selected_model() == Config.load().model
        assert window.grab().save(str(data_dir() / "ui.png")), "окно не отрисовалось"
        config = Config()
        load_silero_vad()(torch.from_numpy(np.zeros(512, "float32")), 16000)
        download_tts()
        speaker = Speaker(config)
        audio = speaker.model.apply_tts(text="проверка голоса", speaker=config.voice,
                                        sample_rate=48000)
        assert len(audio) > 0, "голос не синтезировался"
        Recognizer(config)(np.zeros(16000, "float32"))
    except BaseException:
        report.write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    report.write_text("OK", encoding="utf-8")
    return 0
