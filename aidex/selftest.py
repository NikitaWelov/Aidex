"""Проверка собранного exe: все библиотеки внутри и загружаются."""
import traceback

from .config import data_dir


def run() -> int:
    report = data_dir() / "selftest.log"
    try:
        import keyring  # noqa: F401
        import numpy as np
        import onnx_asr  # noqa: F401
        import onnxruntime  # noqa: F401
        import sounddevice  # noqa: F401
        import torch
        from silero_vad import load_silero_vad

        from . import ui  # noqa: F401
        load_silero_vad()(torch.from_numpy(np.zeros(512, "float32")), 16000)
    except BaseException:
        report.write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    report.write_text("OK", encoding="utf-8")
    return 0
