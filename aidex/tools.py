"""Действия, которые модель может выполнять. Произвольных команд здесь нет."""
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from . import apps
from .config import Config

SKIP_DIRS = {"node_modules", ".git", "__pycache__", "venv", ".venv", "AppData", "$RECYCLE.BIN"}
# открывать голосом можно только документы и медиа, но не то, что запускает код
SAFE_EXTENSIONS = {
    ".txt", ".md", ".pdf", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".csv",
    ".ppt", ".pptx", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".mp3", ".wav",
    ".flac", ".ogg", ".mp4", ".mkv", ".avi", ".mov",
}
BLOCKED_APPS = ("powershell", "cmd", "command prompt", "командная строка", "terminal",
                "терминал", "regedit", "редактор реестра", "uninstall", "удал", "деинстал")
ALIASES = {
    "хром": "google chrome", "гугл хром": "google chrome", "браузер": "google chrome",
    "телеграм": "telegram", "стим": "steam", "дискорд": "discord", "ворд": "word",
    "эксель": "excel",
}
BUILTIN = {
    "блокнот": "notepad.exe", "калькулятор": "calc.exe", "проводник": "explorer.exe",
    "пэйнт": "mspaint.exe", "paint": "mspaint.exe", "диспетчер задач": "taskmgr.exe",
}


def _schema(name, description, properties=None, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {},
                       "required": list(required)}}}


class Tools:
    # после этих инструментов в ответе чужой текст: дальше действовать нельзя
    UNTRUSTED = {"check_mail"}

    def __init__(self, config: Config):
        self.config = config
        self.last_files = []
        self.last_app = ""

    def schemas(self) -> list:
        text = {"type": "string"}
        result = [
            _schema("find_files", "Найти файлы на компьютере по части имени.",
                    {"query": {**text, "description": "слова из имени файла"}}, ["query"]),
            _schema("open_found_file", "Открыть файл из последнего поиска по его номеру.",
                    {"number": {"type": "integer"}}, ["number"]),
            _schema("open_app", "Открыть программу или игру на компьютере.",
                    {"name": text}, ["name"]),
            _schema("find_app", "Найти ярлык программы или игры, не открывая.",
                    {"name": text}, ["name"]),
            _schema("open_url", "Открыть сайт в браузере.",
                    {"url": {**text, "description": "адрес, например youtube.com"}}, ["url"]),
            _schema("change_volume", "Изменить громкость.",
                    {"action": {**text, "enum": ["up", "down", "mute"]}}, ["action"]),
            _schema("current_time", "Узнать текущие дату и время."),
        ]
        if self.config.imap_host and self.config.imap_user:
            result.append(_schema("check_mail", "Посмотреть непрочитанные письма."))
        return result

    def run(self, name: str, args: dict) -> str:
        allowed = {s["function"]["name"] for s in self.schemas()}
        if name not in allowed:
            return f"Ошибка: инструмента {name} нет."
        try:
            return getattr(self, name)(**(args or {}))
        except TypeError:
            return "Ошибка: неверные параметры инструмента."
        except Exception as error:  # помощник не должен падать из-за одного действия
            return f"Ошибка: {error}"

    # --- файлы ---
    def find_files(self, query: str) -> str:
        words = str(query).lower().split()
        if not words:
            return "Ошибка: пустой запрос."
        found = self._everything(words) if shutil.which("es") else None
        if found is None:
            found = self._walk(words)
        self.last_files = found[:10]
        if not self.last_files:
            return "Ничего не найдено."
        return "\n".join(f"{i}. {p}" for i, p in enumerate(self.last_files, 1))

    def _everything(self, words):
        # слова с «-» и «/» es принял бы за свои ключи
        safe = [w.lstrip("-/") for w in words if w.lstrip("-/")]
        try:
            run = subprocess.run(["es", "-n", "10", *safe], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if run.returncode != 0:
            return None
        encoding = "oem" if sys.platform == "win32" else "utf-8"
        return [l for l in run.stdout.decode(encoding, "replace").splitlines() if l.strip()]

    def _walk(self, words, seconds: float = 15.0):
        deadline = time.monotonic() + seconds
        found = []
        for folder in self.config.search_folders:
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for file in files:
                    if all(w in file.lower() for w in words):
                        found.append(os.path.join(root, file))
                        if len(found) >= 10:
                            return found
                if time.monotonic() > deadline:
                    return found
        return found

    def open_found_file(self, number: int) -> str:
        number = int(number)
        if not 1 <= number <= len(self.last_files):
            return "Ошибка: файла с таким номером нет, сначала нужен поиск."
        path = Path(self.last_files[number - 1])
        if path.suffix.lower() not in SAFE_EXTENSIONS:
            return f"Открывать голосом файлы типа {path.suffix or 'без расширения'} запрещено."
        self._launch(str(path))
        return f"Открыл {path.name}."

    # --- программы и сайты ---
    def _shortcuts(self) -> dict:
        return apps.installed()

    def _match_app(self, name: str):
        """(название, что запустить, None) или (None, None, объяснение)."""
        wanted = str(name).lower().strip()
        wanted = ALIASES.get(wanted, wanted)
        if not wanted:
            return None, None, "Ошибка: не указана программа."
        if any(b in wanted for b in BLOCKED_APPS):
            return None, None, "Эту программу открывать голосом запрещено."
        if wanted in BUILTIN:
            return wanted, BUILTIN[wanted], None
        found = {k: v for k, v in self._shortcuts().items()
                 if not any(b in k for b in BLOCKED_APPS)}
        ranked = apps.ranked(wanted, found)
        if ranked and ranked[0][0] >= 0.75:
            title = ranked[0][1]
            return title, found[title], None
        close = [t for value, t in ranked[:3] if value >= 0.5]
        hint = f" Похожие: {', '.join(close)}." if close else ""
        return None, None, f"Программа «{name}» не найдена.{hint}"

    def open_app(self, name: str) -> str:
        title, target, problem = self._match_app(name)
        if problem:
            return problem
        self.last_app = title
        self._launch(target)
        return f"Открыл: {title}."

    def find_app(self, name: str) -> str:
        title, _, problem = self._match_app(name)
        if problem:
            return problem
        self.last_app = title
        return f"Нашёл: {title}."

    def open_url(self, url: str) -> str:
        url = str(url).strip()
        if "://" not in url:
            url = "https://" + url
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or "." not in parsed.netloc or " " in url:
            return "Ошибка: это не похоже на адрес сайта."
        webbrowser.open(url)
        return f"Открыл {parsed.netloc} в браузере."

    def _launch(self, target: str) -> None:
        if sys.platform == "win32":
            os.startfile(target)  # noqa: S606 - цель выбрана из белого списка
        else:
            raise OSError("запуск программ поддерживается только в Windows")

    # --- система ---
    def change_volume(self, action: str) -> str:
        keys = {"up": (0xAF, 5), "down": (0xAE, 5), "mute": (0xAD, 1)}
        if action not in keys:
            return "Ошибка: действие должно быть up, down или mute."
        if sys.platform != "win32":
            return "Ошибка: громкость меняется только в Windows."
        import ctypes
        code, times = keys[action]
        for _ in range(times):
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)
        return "Готово."

    def current_time(self) -> str:
        return time.strftime("%d.%m.%Y, %H:%M")

    def check_mail(self) -> str:
        from .mail import unread_summary
        return unread_summary(self.config)
