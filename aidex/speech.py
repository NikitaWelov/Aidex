"""Микрофон, нарезка на фразы, распознавание и озвучка. Всё локально."""
import collections
import os
import queue
import urllib.request

import numpy as np

from .config import Config, models_dir
from .textnorm import for_speech, split_chunks

RATE = 16000
BLOCK = 512                      # столько отсчётов ждёт Silero VAD при 16 кГц
TTS_URL = "https://models.silero.ai/models/tts/ru/v5_ru.pt"
TTS_RATE = 48000


def setup_cache(offline: bool) -> None:
    """Вызывать до импорта onnx_asr: он читает эти переменные при загрузке."""
    os.environ["HF_HOME"] = str(models_dir() / "huggingface")
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"


class Segmenter:
    """Собирает фразу по вероятности речи в каждом блоке."""

    def __init__(self, probability, threshold=0.5, silence=0.8, max_seconds=20.0):
        self.probability = probability
        self.threshold = threshold
        self.silence_blocks = int(silence * RATE / BLOCK)
        self.max_blocks = int(max_seconds * RATE / BLOCK)
        self.before = collections.deque(maxlen=10)
        self.reset()

    def reset(self):
        self.blocks, self.quiet, self.voiced = [], 0, 0
        self.before.clear()

    def feed(self, block):
        speech = self.probability(block) >= self.threshold
        if not self.blocks:
            if not speech:
                self.before.append(block)
                return None
            self.blocks = list(self.before)
        self.blocks.append(block)
        self.voiced += int(speech)
        self.quiet = 0 if speech else self.quiet + 1
        if self.quiet < self.silence_blocks and len(self.blocks) < self.max_blocks:
            return None
        phrase = np.concatenate(self.blocks) if self.voiced >= 5 else None
        self.reset()
        return phrase


class Microphone:
    def __init__(self, config: Config):
        import torch
        from silero_vad import load_silero_vad
        self.config = config
        model = load_silero_vad()

        def probability(block):
            return model(torch.from_numpy(block), RATE).item()

        self.vad = model
        self.segmenter = Segmenter(probability)
        self.queue = queue.Queue()

    def phrases(self, stopped):
        import sounddevice as sd

        def callback(data, frames, time_info, status):
            self.queue.put(data[:, 0].copy())

        with sd.InputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="float32",
                            device=self.config.microphone or None, callback=callback):
            while not stopped():
                try:
                    block = self.queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                phrase = self.segmenter.feed(block)
                if phrase is not None:
                    yield phrase

    def flush(self):
        """Выбросить всё, что записалось, пока помощник думал и говорил."""
        with self.queue.mutex:
            self.queue.queue.clear()
        self.segmenter.reset()
        self.vad.reset_states()


class Recognizer:
    def __init__(self, config: Config):
        import onnx_asr
        self.model = onnx_asr.load_model(config.stt_model)

    def __call__(self, audio) -> str:
        return str(self.model.recognize(audio, sample_rate=RATE)).strip()


def tts_path():
    return models_dir() / "silero_tts_v5_ru.pt"


def download_tts(reporthook=None) -> None:
    target = tts_path()
    if target.exists():
        return
    partial = target.with_suffix(".part")
    urllib.request.urlretrieve(TTS_URL, partial, reporthook)
    partial.replace(target)


class Speaker:
    def __init__(self, config: Config):
        import torch
        if not tts_path().exists():
            raise FileNotFoundError("Модель голоса не скачана.")
        self.config = config
        self.model = torch.package.PackageImporter(str(tts_path())).load_pickle(
            "tts_models", "model")
        self.model.to(torch.device("cpu"))

    def __call__(self, text: str) -> None:
        import sounddevice as sd
        for chunk in split_chunks(for_speech(text)):
            if not any(c.isalpha() for c in chunk):
                continue
            audio = self.model.apply_tts(text=chunk, speaker=self.config.voice,
                                         sample_rate=TTS_RATE)
            sd.play(audio.numpy(), TTS_RATE)
            sd.wait()
