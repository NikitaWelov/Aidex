"""Что за компьютер и какая модель ему по силам."""
import subprocess
import sys

# (имя в Ollama, описание для списка)
MODELS = [
    ("gemma4:e2b", "самая лёгкая, ≈5 ГБ"),
    ("qwen3.5:4b", "лёгкая, ≈4 ГБ"),
    ("gemma4:e4b", "лёгкая, ≈7 ГБ"),
    ("qwen3.5:9b", "средняя, ≈7 ГБ, видеокарта от 8 ГБ"),
    ("gemma4:12b", "умная, ≈8 ГБ, видеокарта от 12 ГБ"),
    ("gpt-oss:20b", "самая умная из списка, ≈14 ГБ, видеокарта от 16 ГБ"),
]


def _run(command) -> str:
    try:
        done = subprocess.run(command, capture_output=True, timeout=15,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    encoding = "oem" if sys.platform == "win32" else "utf-8"
    return done.stdout.decode(encoding, "replace").strip() if done.returncode == 0 else ""


def ram_gb() -> float:
    if sys.platform != "win32":
        return 0.0
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in
            ("total", "free", "page", "page_free", "virtual", "virtual_free", "extended")]

    status = Status()
    status.length = ctypes.sizeof(status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.total / 1024**3


def parse_nvidia(output: str):
    """Строки «название, МБ» → (название, ГБ) самой большой карты."""
    cards = []
    for line in output.splitlines():
        name, _, memory = line.rpartition(",")
        if name and memory.strip().isdigit():
            cards.append((name.strip(), int(memory) / 1024))
    return max(cards, key=lambda c: c[1], default=("", 0.0))


def recommend(video_gb: float) -> str:
    if video_gb >= 15:
        return "gpt-oss:20b"
    if video_gb >= 11:
        return "gemma4:12b"
    if video_gb >= 7.5:
        return "qwen3.5:9b"
    return "qwen3.5:4b"


def describe() -> str:
    name, video = parse_nvidia(_run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]))
    memory = f"ОЗУ {ram_gb():.0f} ГБ"
    if video:
        return f"{memory}, {name} ({video:.0f} ГБ).\nСоветую модель: {recommend(video)}."
    other = ""
    if sys.platform == "win32":
        other = ", ".join(_run(["powershell", "-NoProfile", "-Command",
                                "(Get-CimInstance Win32_VideoController).Name"]).splitlines())
    return (f"{memory}, видеокарта: {other or 'не определена'}. Карты NVIDIA не вижу.\n"
            "Без неё крупные модели будут отвечать очень долго: советую лёгкую.")
