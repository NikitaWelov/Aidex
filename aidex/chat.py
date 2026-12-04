"""Оформление строк журнала для окна."""
import html
import re

PROGRESS = re.compile(r"^(.*): (\d+)% из (\d+) МБ$")


def parse_progress(line: str):
    match = PROGRESS.match(line)
    return (match[1], int(match[2]), int(match[3])) if match else None


def _bubble(text, background, align, title, color):
    return (f'<table align="{align}" cellpadding="9" cellspacing="0" bgcolor="{background}">'
            f'<tr><td><span style="color:{color};font-size:11px"><b>{title}</b></span><br>'
            f'<span style="color:#eef0ff">{text}</span></td></tr></table><br>')


def to_html(line: str, name: str) -> str:
    # в строках бывают имена файлов и темы писем: только как текст
    safe = html.escape(line).replace("\n", "<br>")
    if line.startswith("Ты: "):
        return _bubble(safe[4:], "#241a55", "right", "Ты", "#c58bff")
    prefix = f"{name}: "
    if line.startswith(prefix):
        body = html.escape(line[len(prefix):]).replace("\n", "<br>")
        return _bubble(body, "#0d2a48", "left", html.escape(name), "#19e6ff")
    error = line.startswith(("Ошибка", "Не удалось", "Модель не"))
    color = "#ff7a9c" if error else "#7d83b3"
    return f'<p align="center" style="color:{color};font-size:11px">{safe}</p>'
