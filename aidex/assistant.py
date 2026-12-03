"""Цикл помощника: услышал имя → понял команду → сделал → ответил."""
import time

from .config import Config
from .llm import LLMError
from .wake import match_wake

FOLLOW_UP_SECONDS = 8.0


class Assistant:
    def __init__(self, config: Config, brain, recognize, speak,
                 log=print, flush=lambda: None, clock=time.monotonic):
        self.config = config
        self.brain = brain
        self.recognize = recognize
        self.speak = speak
        self.log = log
        self.flush = flush
        self.clock = clock
        self.awake_until = 0.0

    def handle_audio(self, audio) -> None:
        heard_at = self.clock() - len(audio) / 16000
        text = self.recognize(audio)
        if text:
            self.handle_text(text, heard_at)

    def handle_text(self, text: str, started=None) -> None:
        started = self.clock() if started is None else started
        command = match_wake(text, self.config.name)
        if command is None:
            if started > self.awake_until:
                return              # обращались не к нам: не пишем даже в журнал
            command = text.strip()
        self.log(f"Ты: {text}")
        if not command:
            self._say("Слушаю.")
            self.awake_until = self.clock() + FOLLOW_UP_SECONDS
            return
        self.awake_until = 0.0
        try:
            answer = self.brain.ask(command)
        except LLMError as error:
            answer = str(error)
        self._say(answer)

    def _say(self, text: str) -> None:
        self.log(f"{self.config.name}: {text}")
        try:
            self.speak(text)
        except Exception as error:
            self.log(f"Ошибка озвучки: {error}")
        finally:
            self.flush()
