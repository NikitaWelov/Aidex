"""Настройки и папки приложения."""
import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def _default_dir() -> Path:
    """Установленный AIDEX хранит всё в data рядом с exe.

    Если модели уже скачаны прежней версией в LOCALAPPDATA, берём их оттуда.
    """
    old = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "AIDEX"
    if not getattr(sys, "frozen", False):
        return old
    local = Path(sys.executable).parent / "data"
    if not local.exists() and any((old / name).exists() for name in ("engine", "models")):
        return old
    return local


def data_dir() -> Path:
    base = os.environ.get("AIDEX_HOME")
    path = Path(base) if base else _default_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_folders() -> list:
    home = Path.home()
    names = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")
    return [str(home / n) for n in names]


@dataclass
class Config:
    name: str = "AIDEX"
    microphone: str = ""            # пусто = микрофон по умолчанию
    aliases: str = ""               # как ещё распознаётся имя, через запятую
    show_heard: bool = True         # писать в журнал услышанное без имени
    voice: str = "eugene"           # aidar, baya, kseniya, xenia, eugene
    model: str = "qwen3.5:4b"
    ollama_url: str = "http://127.0.0.1:11435"
    context_length: int = 4096
    stt_model: str = "gigaam-v3-e2e-ctc"
    search_folders: list = field(default_factory=default_folders)
    imap_host: str = ""             # например imap.yandex.ru
    imap_user: str = ""             # пароль приложения хранится в Windows

    @staticmethod
    def path() -> Path:
        return data_dir() / "config.json"

    @classmethod
    def load(cls) -> "Config":
        try:
            raw = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        default = cls()
        known = {
            f.name: raw[f.name]
            for f in fields(cls)
            if f.name in raw and isinstance(raw[f.name], type(getattr(default, f.name)))
        }
        return cls(**known)

    def save(self) -> None:
        self.path().write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8"
        )
