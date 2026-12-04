"""Простые команды выполняются сразу, без языковой модели."""
import re
import time
from pathlib import Path
from typing import Optional

from .textnorm import _plural, _triple
from .tools import Tools

SITES = {"ютуб": "youtube.com", "youtube": "youtube.com", "гугл": "google.com",
         "яндекс": "ya.ru", "вконтакте": "vk.com", "вк": "vk.com", "гитхаб": "github.com"}
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]


def _clean(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[,!?…;:]|\.(?!\w)", " ", text)
    text = re.sub(r"\b(пожалуйста|плиз)\b", " ", text)
    return " ".join(text.split())


def spoken_time(hour: int, minute: int) -> str:
    hours = " ".join(_triple(hour, False)) or "ноль"
    result = f"{hours} {_plural(hour, ('час', 'часа', 'часов'))}"
    if minute:
        words = " ".join(_triple(minute, True))
        result += f" {words} {_plural(minute, ('минута', 'минуты', 'минут'))}"
    return result


def quick_answer(command: str, tools: Tools, now=None) -> Optional[str]:
    """Ответ на простую команду или None, если нужна модель."""
    text = _clean(command)
    now = now or time.localtime()
    if re.fullmatch(r"(привет|здравствуй|здравствуйте|ты тут|ты здесь|ты меня слышишь)", text):
        return "Привет! Слушаю."
    if re.fullmatch(r"((а )?(который|какой) (сейчас )?час( сейчас)?|"
                    r"(скажи )?(сколько|скока) (сейчас )?времени( сейчас)?|"
                    r"сколько (сейчас )?время( сейчас)?|(скажи )?время)", text):
        return f"Сейчас {spoken_time(now.tm_hour, now.tm_min)}."
    if re.fullmatch(r"(какое сегодня число|какая сегодня дата|какое число сегодня)", text):
        return f"Сегодня {now.tm_mday} {MONTHS[now.tm_mon - 1]}."
    volume = [(r"(сделай )?(по)?громче", "up"), (r"(сделай )?(по)?тише", "down"),
              (r"(выключи|отключи|включи) звук", "mute")]
    for pattern, action in volume:
        if re.fullmatch(pattern, text):
            return tools.run("change_volume", {"action": action})
    match = re.fullmatch(r"найди(?: мне)?(?: на (?:компе|компьютере))? файлы? (.+)", text)
    if match:
        result = tools.run("find_files", {"query": match.group(1)})
        if not tools.last_files:
            return result
        count = len(tools.last_files)
        word = _plural(count, ("файл", "файла", "файлов"))
        return f"Нашёл {count} {word}. Первый: {Path(tools.last_files[0]).name}."
    noun = r"(?:ярлык |игру |игры |программу |программы |приложение |приложения )"
    match = re.fullmatch(rf"найди(?: мне)?(?: на (?:компе|компьютере))? {noun}{{1,2}}(.+)", text)
    if match:
        result = tools.run("find_app", {"name": match.group(1)})
        return f"{result} Скажи «открой его»." if result.startswith("Нашёл") else result
    if re.fullmatch(r"(открой|запусти) (его|ее|эту игру|эту программу)", text):
        return tools.run("open_app", {"name": tools.last_app}) if tools.last_app else None
    match = re.fullmatch(rf"(?:открой|запусти)(?: мне)? {noun}{{0,2}}(.+)", text)
    if match and " и " not in f" {match.group(1)} ":
        target = match.group(1)
        site = SITES.get(target.removeprefix("сайт "))
        if site or re.fullmatch(r"[\w-]+(\.[\w-]+)*\.[a-zа-я]{2,}", target):
            return tools.run("open_url", {"url": site or target})
        result = tools.run("open_app", {"name": target})
        if result.startswith("Открыл") or "запрещено" in result:
            return result
    return None
