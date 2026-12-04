"""Установленные программы и игры, поиск по названию «на слух»."""
import os
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from .textnorm import WORDS, for_speech


def _desktops() -> list:
    result = []
    for variable, names in (("USERPROFILE", ("Desktop",)), ("PUBLIC", ("Desktop",)),
                            ("OneDrive", ("Desktop", "Рабочий стол"))):
        base = os.environ.get(variable)
        if base:
            result += [Path(base) / name for name in names]
    if sys.platform == "win32":     # рабочий стол мог быть перенесён на другой диск
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value = winreg.QueryValueEx(handle, "Desktop")[0]
            result.append(Path(os.path.expandvars(value)))
        except OSError:
            pass
    return result


def _steam_root():
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as handle:
            return Path(winreg.QueryValueEx(handle, "SteamPath")[0])
    except OSError:
        return None


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def steam_games(root) -> dict:
    """Игры Steam, даже если для них нет ярлыка."""
    if root is None:
        return {}
    libraries = {root}
    for found in re.findall(r'"path"\s+"([^"]+)"', _read(root / "steamapps" / "libraryfolders.vdf")):
        libraries.add(Path(found.replace("\\\\", "\\")))
    games = {}
    for library in libraries:
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            text = _read(manifest)
            number = re.search(r'"appid"\s+"(\d+)"', text)
            name = re.search(r'"name"\s+"([^"]+)"', text)
            if number and name and "redistributable" not in name.group(1).lower():
                games[name.group(1).lower()] = f"steam://rungameid/{number.group(1)}"
    return games


def installed() -> dict:
    """{название: что запустить}."""
    result = steam_games(_steam_root())
    for variable in ("ProgramData", "APPDATA"):
        base = os.environ.get(variable)
        if base:
            menu = Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            for pattern in ("*.lnk", "*.url"):
                for link in menu.rglob(pattern):
                    result[link.stem.lower()] = str(link)
    for desktop in _desktops():
        for pattern in ("*.lnk", "*.url", "*/*.lnk", "*/*.url"):
            for link in desktop.glob(pattern):
                result[link.stem.lower()] = str(link)
    return result


def _latin(word: str) -> str:
    if word in WORDS:
        return WORDS[word]
    word = re.sub(r"([ai])([b-df-hj-np-tv-z])e$",
                  lambda m: ("ей" if m[1] == "a" else "ай") + m[2], word)
    for source, target in (("mine", "майн"), ("ay", "ей"), ("ey", "ей"), ("chr", "хр"), ("ou", "ау")):
        word = word.replace(source, target)
    word = re.sub(r"c(?=[eiy])", "s", word)
    return for_speech(word)


def sound_words(text: str) -> list:
    """Грубая запись звучания: «DayZ», «days» и «дэйс» дают одно и то же."""
    result = []
    for word in re.findall(r"[a-z]+|[а-яё]+|\d+", text.lower()):
        if re.match(r"[a-z]", word):
            word = _latin(word)
        elif word.isdigit():
            word = for_speech(word)
        word = word.translate(str.maketrans("ёэйызо", "ееииса", "ьъ "))
        result.append(re.sub(r"(.)\1+", r"\1", word))
    return result


def score(wanted: str, title: str) -> float:
    heard = "".join(sound_words(wanted))
    words = sound_words(title)
    full = "".join(words)
    if not heard or not full:
        return 0.0
    if heard == full:
        return 1.0
    if heard in words:
        return 0.92
    if len(heard) <= 3:             # короткие названия только точно
        return 0.0
    value = SequenceMatcher(None, heard, full).ratio()
    if len(heard) >= 6:             # длинное слово из названия, услышанное с ошибкой
        value = max([value, *(0.9 * SequenceMatcher(None, heard, w).ratio() for w in words)])
    if full.startswith(heard):
        value = max(value, 0.9)
    elif wanted in title:
        value = max(value, 0.85)
    return value


def ranked(wanted: str, apps: dict) -> list:
    """[(оценка, название)] — лучшие первыми, при равенстве короче."""
    return sorted(((score(wanted, t), t) for t in apps), key=lambda p: (-p[0], len(p[1])))
