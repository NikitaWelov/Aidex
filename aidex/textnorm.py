"""Подготовка текста для озвучки: цифры и латиницу голос сам не читает."""
import re

ONES = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять",
        "десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
        "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
        "восемьдесят", "девяносто"]
HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
            "восемьсот", "девятьсот"]
SCALES = [(10**9, ("миллиард", "миллиарда", "миллиардов"), False),
          (10**6, ("миллион", "миллиона", "миллионов"), False),
          (10**3, ("тысяча", "тысячи", "тысяч"), True)]

WORDS = {"aidex": "айдекс", "google": "гугл", "chrome": "хром", "youtube": "ютуб", "windows": "виндоус",
         "telegram": "телеграм", "steam": "стим", "discord": "дискорд", "word": "ворд",
         "excel": "эксель", "pdf": "пэдээф", "exe": "экзе"}
PAIRS = [("shch", "щ"), ("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("ya", "я"), ("yu", "ю"),
         ("th", "т"), ("ph", "ф"), ("ee", "и"), ("oo", "у"), ("ck", "к")]
LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz",
                   ["а", "б", "к", "д", "е", "ф", "г", "х", "и", "дж", "к", "л", "м", "н",
                    "о", "п", "к", "р", "с", "т", "у", "в", "в", "кс", "и", "з"]))


def _triple(n: int, feminine: bool) -> list:
    out = [HUNDREDS[n // 100]]
    rest = n % 100
    if rest >= 20:
        out.append(TENS[rest // 10])
        rest %= 10
    word = ONES[rest]
    if feminine:
        word = {"один": "одна", "два": "две"}.get(word, word)
    out.append(word)
    return [w for w in out if w]


def _plural(n: int, forms) -> str:
    if 11 <= n % 100 <= 14:
        return forms[2]
    if n % 10 == 1:
        return forms[0]
    if 2 <= n % 10 <= 4:
        return forms[1]
    return forms[2]


def number_to_words(n: int) -> str:
    if n == 0:
        return "ноль"
    parts = []
    for value, forms, feminine in SCALES:
        count, n = divmod(n, value)
        if count:
            parts += _triple(count, feminine) + [_plural(count, forms)]
    parts += _triple(n, False)
    return " ".join(parts)


def _number(match) -> str:
    digits = match.group()
    # длинные и начинающиеся с нуля последовательности читаем по цифрам
    if len(digits) > 12 or (len(digits) > 1 and digits[0] == "0"):
        return " ".join(number_to_words(int(d)) for d in digits)
    return number_to_words(int(digits))


def _latin(match) -> str:
    word = match.group().lower()
    if word in WORDS:
        return WORDS[word]
    for src, dst in PAIRS:
        word = word.replace(src, dst)
    return "".join(LETTERS.get(c, c) for c in word)


def for_speech(text: str) -> str:
    text = re.sub(r"https?://\S+", "ссылка", text)
    text = re.sub(r"[*_#`|<>\[\]{}]", " ", text)
    text = re.sub(r"[A-Za-z]+", _latin, text)
    text = re.sub(r"\d+", _number, text)
    text = text.replace("%", " процентов")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" ([,.!?:;…])", r"\1", text).strip()


def split_chunks(text: str, limit: int = 600) -> list:
    chunks, current = [], ""
    for sentence in re.split(r"(?<=[.!?…])\s+", text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        if current and len(current) + len(sentence) + 1 > limit:
            chunks.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks
