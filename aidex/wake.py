"""Поиск имени помощника в начале распознанной фразы."""
import re
from difflib import SequenceMatcher
from typing import Optional

from .textnorm import for_speech

FILLERS = {"эй", "а", "ну", "слушай", "так", "окей", "ок", "привет"}


def _norm(word: str) -> str:
    word = word.lower()
    if re.search(r"[a-z]", word):
        word = for_speech(word)
    return re.sub(r"[^а-я0-9]", "", word.replace("ё", "е").replace("й", "и"))


def match_wake(text: str, name: str, threshold: float = 0.75) -> Optional[str]:
    """Вернуть команду после имени ('' если названо только имя) или None.

    Имя ищется только в первых словах фразы (перед ним допускаются «эй», «слушай»),
    чтобы разговор, где имя упомянуто в середине, не будил помощника.
    """
    target = "".join(_norm(w) for w in name.split())
    if not target:
        return None
    words = text.split()
    start = 0
    while start < len(words) and start < 2 and _norm(words[start]) in FILLERS \
            and _norm(words[start]) != target:
        start += 1
    size = max(1, len(name.split()))
    best = None
    # распознавание может разбить имя на части: «брат уха»
    for count in (size, size + 1):
        chunk = words[start:start + count]
        if len(chunk) < count:
            continue
        heard = "".join(_norm(w) for w in chunk)
        score = SequenceMatcher(None, heard, target).ratio()
        limit = 1.0 if len(target) <= 3 else threshold
        if score >= limit and (best is None or score > best[0]):
            best = (score, start + count)
    if best is None:
        return None
    return " ".join(words[best[1]:]).lstrip(" ,.!?:;—-").strip()
