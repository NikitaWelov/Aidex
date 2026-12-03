"""Сборка частей помощника для голосового режима."""
from .assistant import Assistant
from .config import Config
from .llm import Brain
from .tools import Tools


def run_voice(config: Config, log, stopped) -> None:
    from .bootstrap import Cancelled, ensure_ready, stt_ready
    from .speech import Microphone, Recognizer, Speaker, setup_cache
    setup_cache(offline=stt_ready(config))
    try:
        ensure_ready(config, log, stopped)
    except Cancelled:
        return
    log("Загружаю модели…")
    microphone = Microphone(config)
    assistant = Assistant(config, Brain(config, Tools(config)), Recognizer(config),
                          Speaker(config), log=log, flush=microphone.flush)
    log(f"Готов. Скажи «{config.name}».")
    for phrase in microphone.phrases(stopped):
        try:
            assistant.handle_audio(phrase)
        except Exception as error:
            log(f"Ошибка: {error}")
