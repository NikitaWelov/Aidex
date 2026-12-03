"""Настройки и папки приложения."""
import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("AIDEX_HOME")
    if base:
        path = Path(base)
    else:
        path = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "AIDEX"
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
    voice: str = "eugene"           # aidar, baya, kseniya, xenia, eugene
    model: str = "qwen3.5:4b"
    ollama_url: str = "http://127.0.0.1:11435"
    context_length: int = 8192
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
