"""Чтение непрочитанных писем по IMAP. Письма не помечаются прочитанными."""
import email
import imaplib
from email.header import decode_header, make_header

from .config import Config

SERVICE = "AIDEX-IMAP"


def save_password(user: str, password: str) -> None:
    import keyring
    keyring.set_password(SERVICE, user, password)


def _header(message, name: str) -> str:
    try:
        return str(make_header(decode_header(message.get(name, ""))))
    except (ValueError, LookupError):
        return str(message.get(name, ""))


def unread_summary(config: Config, limit: int = 5) -> str:
    import keyring
    password = keyring.get_password(SERVICE, config.imap_user)
    if not password:
        return "Ошибка: пароль приложения для почты не задан в настройках."
    with imaplib.IMAP4_SSL(config.imap_host, timeout=20) as box:
        box.login(config.imap_user, password)
        box.select("INBOX", readonly=True)
        _, data = box.search(None, "UNSEEN")
        ids = data[0].split()
        if not ids:
            return "Непрочитанных писем нет."
        lines = [f"Непрочитанных писем: {len(ids)}. Последние:"]
        for number in reversed(ids[-limit:]):
            _, parts = box.fetch(number, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
            message = email.message_from_bytes(parts[0][1])
            lines.append(f"- от {_header(message, 'From')}: {_header(message, 'Subject')}")
        return "\n".join(lines)
