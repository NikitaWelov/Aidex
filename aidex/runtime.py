"""Сборка частей помощника для голосового режима."""
import threading
import time

from .assistant import Assistant
from .config import Config
from .llm import Brain
from .tools import Tools


def run_voice(config: Config, log, stopped, state=lambda value: None) -> None:
    from .bootstrap import Cancelled, ensure_ready, stt_ready
    from .speech import Microphone, Recognizer, Speaker, setup_cache
    setup_cache(offline=stt_ready(config))
    try:
        ensure_ready(config, log, stopped)
    except Cancelled:
        return
    log("Загружаю модели…")
    microphone = Microphone(config)
    brain = Brain(config, Tools(config))
    assistant = Assistant(config, brain, Recognizer(config),
                          Speaker(config), log=log, flush=microphone.flush, state=state)
    log(f"Готов. Скажи «{config.name}».")
    state("listening")
    threading.Thread(target=_warm_up, args=(brain, log), daemon=True).start()
    for phrase in microphone.phrases(stopped):
        try:
            assistant.handle_audio(phrase)
        except Exception as error:
            log(f"Ошибка: {error}")


def _warm_up(brain, log) -> None:
    begin = time.monotonic()
    try:
        log("Загружаю языковую модель в память. Простые команды уже работают.")
        brain.warm_up()
        log(f"Модель готова за {time.monotonic() - begin:.0f} с: {brain.placement()}.")
    except Exception as error:
        log(f"Модель не загрузилась: {error}")
