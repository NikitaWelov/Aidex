"""Первый запуск: сам скачивает движок и модели. Дальше работает без интернета."""
import atexit
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

from .config import Config, data_dir, models_dir

ENGINE_URL = ("https://github.com/ollama/ollama/releases/latest/download/"
              "ollama-windows-amd64.zip")
NEEDED_FREE = 15 * 1024**3
_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Cancelled(Exception):
    pass


class SetupError(Exception):
    pass


def engine_dir():
    return data_dir() / "engine"


def engine_exe():
    return engine_dir() / "ollama.exe"


def stt_marker(config: Config):
    return models_dir() / f"stt-{config.stt_model}.ok"


def stt_ready(config: Config) -> bool:
    return stt_marker(config).exists()


class Progress:
    """Пишет в журнал не чаще, чем при каждых следующих 5 %."""

    def __init__(self, title, log, stopped):
        self.title, self.log, self.stopped, self.last = title, log, stopped, -5

    def __call__(self, done, total):
        if self.stopped():
            raise Cancelled()
        if total <= 0:
            return
        percent = min(100, int(done * 100 / total))
        if percent >= self.last + 5 or (percent == 100 and self.last != 100) \
                or percent < self.last:
            self.last = percent
            self.log(f"{self.title}: {percent}% из {total / 1024**2:.0f} МБ")

    def reporthook(self, blocks, size, total):
        self(blocks * size, total)


def install_engine(log, stopped, url=ENGINE_URL) -> None:
    if engine_exe().exists():
        return
    archive = data_dir() / "engine.zip.part"
    unpacked = data_dir() / "engine.new"
    progress = Progress("Скачиваю движок моделей", log, stopped)
    urllib.request.urlretrieve(url, archive, progress.reporthook)
    log("Распаковываю движок…")
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(archive) as package:
        package.extractall(unpacked)
    if not (unpacked / "ollama.exe").exists():
        raise SetupError("В скачанном архиве нет ollama.exe")
    shutil.rmtree(engine_dir(), ignore_errors=True)
    unpacked.replace(engine_dir())
    archive.unlink()


class Engine:
    """Собственный экземпляр Ollama на отдельном порту, без установки в систему."""

    def __init__(self):
        self.process = None

    @staticmethod
    def alive(url) -> bool:
        try:
            with _local.open(url.rstrip("/") + "/api/tags", timeout=2):
                return True
        except OSError:
            return False

    def start(self, config: Config, stopped, wait=60) -> None:
        if self.alive(config.ollama_url):
            return
        env = dict(os.environ,
                   OLLAMA_HOST=config.ollama_url.split("://", 1)[-1].rstrip("/"),
                   OLLAMA_MODELS=str(models_dir() / "ollama"),
                   OLLAMA_NO_CLOUD="1")
        with open(data_dir() / "engine.log", "ab") as out:
            self.process = subprocess.Popen(
                [str(engine_exe()), "serve"], env=env, stdout=out, stderr=out,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if stopped():
                raise Cancelled()
            if self.alive(config.ollama_url):
                return
            if self.process.poll() is not None:
                break
            time.sleep(0.5)
        raise SetupError(f"Движок не запустился. Подробности: {data_dir() / 'engine.log'}")

    def stop(self) -> None:
        process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return
        if sys.platform == "win32":     # вместе с дочерними процессами модели
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            process.terminate()


engine = Engine()
atexit.register(engine.stop)


def list_models(config: Config) -> list:
    with _local.open(config.ollama_url.rstrip("/") + "/api/tags", timeout=10) as response:
        return [m.get("name") for m in json.load(response).get("models", [])]


def _full_name(model: str) -> str:
    return model if ":" in model else model + ":latest"


def has_model(config: Config) -> bool:
    return _full_name(config.model) in list_models(config)


def delete_unused_models(config: Config) -> list:
    keep = _full_name(config.model)
    names = list_models(config)
    if keep not in names:
        raise SetupError(f"Сначала дождись, пока скачается {config.model}.")
    removed = []
    for name in names:
        if name != keep:
            request = urllib.request.Request(
                config.ollama_url.rstrip("/") + "/api/delete", method="DELETE",
                data=json.dumps({"model": name}).encode(),
                headers={"Content-Type": "application/json"})
            with _local.open(request, timeout=60):
                removed.append(name)
    return removed


def pull_model(config: Config, log, stopped) -> None:
    if has_model(config):
        return
    request = urllib.request.Request(
        config.ollama_url.rstrip("/") + "/api/pull",
        data=json.dumps({"model": config.model, "stream": True}).encode(),
        headers={"Content-Type": "application/json"})
    progress = Progress("Скачиваю языковую модель", log, stopped)
    success = False
    with _local.open(request, timeout=600) as response:
        for line in response:
            if stopped():
                raise Cancelled()
            event = json.loads(line)
            if "error" in event:
                raise SetupError(f"Модель не скачалась: {event['error']}")
            progress(event.get("completed", 0), event.get("total", 0))
            success = success or event.get("status") == "success"
    if not success:
        raise SetupError("Скачивание модели прервалось. Нажми «Слушать» ещё раз.")


def download_speech(config: Config, log, stopped) -> None:
    from .speech import Recognizer, download_tts, tts_path
    if not tts_path().exists():
        download_tts(Progress("Скачиваю голос", log, stopped).reporthook)
    if not stt_ready(config):
        log("Скачиваю распознавание речи (несколько минут)…")
        Recognizer(config)
        stt_marker(config).write_text("ok", encoding="utf-8")


def ensure_ready(config: Config, log, stopped) -> None:
    from .speech import tts_path
    first = not (engine_exe().exists() and tts_path().exists() and stt_ready(config))
    if first:
        if shutil.disk_usage(data_dir()).free < NEEDED_FREE:
            raise SetupError(f"Нужно хотя бы 15 ГБ свободного места на диске с {data_dir()}")
        log("Первый запуск: скачиваю всё нужное. Интернет понадобится только сейчас.")
    try:
        install_engine(log, stopped)
        engine.start(config, stopped)
        pull_model(config, log, stopped)
        download_speech(config, log, stopped)
    except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
        raise SetupError(f"Не удалось скачать, проверь интернет: {error}") from error
