"""Цикл помощника: услышал имя → понял команду → сделал → ответил."""
import time

from .config import Config
from .llm import LLMError
from .quick import quick_answer
from .wake import match_wake

FOLLOW_UP_SECONDS = 8.0


class Assistant:
    def __init__(self, config: Config, brain, recognize, speak,
                 log=print, flush=lambda: None, clock=time.monotonic,
                 state=lambda value: None):
        self.config = config
        self.brain = brain
        self.recognize = recognize
        self.speak = speak
        self.log = log
        self.flush = flush
        self.clock = clock
        self.state = state
        self.awake_until = 0.0

    def handle_audio(self, audio) -> None:
        heard_at = self.clock() - len(audio) / 16000
        text = self.recognize(audio)
        if text:
            self.handle_text(text, heard_at)

    def handle_text(self, text: str, started=None) -> None:
        started = self.clock() if started is None else started
        command = self._wake(text)
        if command is None:
            if started > self.awake_until:
                if self.config.show_heard:      # чтобы было видно, как слышится имя
                    self.log(f"Услышал без имени: «{text}»")
                return
            command = text.strip()
        self.log(f"Ты: {text}")
        if not command:
            self._say("Слушаю.")
            self.awake_until = self.clock() + FOLLOW_UP_SECONDS
            return
        self.awake_until = 0.0
        answer = self._quick(command)
        if answer is None:
            self.state("thinking")
            self.log("Думаю…")
            begin = self.clock()
            try:
                answer = self.brain.ask(command)
            except LLMError as error:
                answer = str(error)
            self.log(f"(модель думала {self.clock() - begin:.0f} с)")
        self._say(answer)

    def _wake(self, text: str):
        names = [self.config.name, *self.config.aliases.split(",")]
        for name in filter(None, (n.strip() for n in names)):
            command = match_wake(text, name)
            if command is not None:
                return command
        return None

    def _quick(self, command: str):
        tools = getattr(self.brain, "tools", None)
        if tools is None:
            return None
        answer = quick_answer(command, tools)
        if answer is not None:
            self.brain.remember(command, answer)
        return answer

    def _say(self, text: str) -> None:
        self.log(f"{self.config.name}: {text}")
        self.state("speaking")
        try:
            self.speak(text)
        except Exception as error:
            self.log(f"Ошибка озвучки: {error}")
        finally:
            self.flush()
            self.state("listening")
            self.log("— слушаю дальше —")
