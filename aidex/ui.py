"""Иконка в трее и окно настроек."""
import sys
import threading

from PySide6.QtCore import QLockFile, QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QLineEdit,
                               QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from . import __version__
from .bootstrap import engine
from .config import Config, data_dir
from .mail import save_password
from .runtime import run_voice

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "main.py"
    python = Path(sys.executable).with_name("pythonw.exe")
    return f'"{python}" "{script}"'


def autostart(value=None) -> bool:
    """Без аргумента — узнать состояние, с аргументом — изменить."""
    if sys.platform != "win32":
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as key:
        if value is True:
            winreg.SetValueEx(key, "AIDEX", 0, winreg.REG_SZ, autostart_command())
        elif value is False:
            try:
                winreg.DeleteValue(key, "AIDEX")
            except FileNotFoundError:
                pass
        try:
            winreg.QueryValueEx(key, "AIDEX")
            return True
        except FileNotFoundError:
            return False


class Signals(QObject):
    line = Signal(str)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.config = Config.load()
        self.worker = None
        self.stop_event = threading.Event()
        self.signals = Signals()
        self.setWindowTitle(f"AIDEX {__version__}")
        self.resize(560, 640)

        self.name = QLineEdit(self.config.name)
        self.microphone = QComboBox()
        self.microphone.addItem("По умолчанию", "")
        for title in self._microphones():
            self.microphone.addItem(title, title)
        self.microphone.setCurrentIndex(
            max(0, self.microphone.findData(self.config.microphone)))
        self.voice = QComboBox()
        self.voice.addItems(["eugene", "aidar", "baya", "kseniya", "xenia"])
        self.voice.setCurrentText(self.config.voice)
        self.model = QLineEdit(self.config.model)
        self.folders = QPlainTextEdit("\n".join(self.config.search_folders))
        self.folders.setMaximumHeight(110)
        self.imap_host = QLineEdit(self.config.imap_host)
        self.imap_host.setPlaceholderText("imap.yandex.ru, imap.gmail.com …")
        self.imap_user = QLineEdit(self.config.imap_user)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("оставь пустым, чтобы не менять")
        self.startup = QCheckBox("Запускать вместе с Windows")
        self.startup.setChecked(autostart())

        form = QFormLayout()
        self.aliases = QLineEdit(self.config.aliases)
        self.aliases.setPlaceholderText("через запятую, например: алекс, индекс")
        self.heard = QCheckBox("Показывать в журнале всё услышанное")
        self.heard.setChecked(self.config.show_heard)
        form.addRow("Имя", self.name)
        form.addRow("Ещё варианты имени", self.aliases)
        form.addRow(self.heard)
        form.addRow("Микрофон", self.microphone)
        form.addRow("Голос", self.voice)
        form.addRow("Модель", self.model)
        form.addRow("Папки для поиска", self.folders)
        form.addRow("Почта: сервер IMAP", self.imap_host)
        form.addRow("Почта: адрес", self.imap_user)
        form.addRow("Пароль приложения", self.password)
        form.addRow(self.startup)

        apply = QPushButton("Сохранить и перезапустить")
        apply.clicked.connect(self.apply)
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setMaximumBlockCount(500)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(apply)
        layout.addWidget(self.journal)
        self.signals.line.connect(self.journal.appendPlainText)
        self.journal.appendPlainText(f"Модели и настройки: {data_dir()}")

    def _microphones(self):
        try:
            import sounddevice as sd
            names = [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
            return list(dict.fromkeys(names))
        except Exception:
            return []

    def apply(self):
        self.config.name = self.name.text().strip() or "AIDEX"
        self.config.aliases = self.aliases.text().strip()
        self.config.show_heard = self.heard.isChecked()
        self.config.microphone = self.microphone.currentData()
        self.config.voice = self.voice.currentText()
        self.config.model = self.model.text().strip()
        self.config.search_folders = [
            l.strip() for l in self.folders.toPlainText().splitlines() if l.strip()]
        self.config.imap_host = self.imap_host.text().strip()
        self.config.imap_user = self.imap_user.text().strip()
        try:
            if self.password.text() and self.config.imap_user:
                save_password(self.config.imap_user, self.password.text())
                self.password.clear()
            self.config.save()
            autostart(self.startup.isChecked())
        except Exception as error:
            self.signals.line.emit(f"Не удалось сохранить: {error}")
            return
        self.start()

    def stop(self) -> bool:
        if self.worker and self.worker.is_alive():
            self.stop_event.set()
            self.worker.join(timeout=5)
            return not self.worker.is_alive()
        return True

    def start(self):
        if not self.stop():
            self.signals.line.emit("Помощник ещё заканчивает ответ, повтори через минуту.")
            return
        self.stop_event = threading.Event()
        config, event = Config.load(), self.stop_event

        def work():
            try:
                run_voice(config, self.signals.line.emit, event.is_set)
            except Exception as error:
                self.signals.line.emit(f"Не удалось запуститься: {error}")

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def closeEvent(self, event):
        event.ignore()
        self.hide()


def _icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(40, 130, 240))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(4, 4, 56, 56)
    painter.end()
    return QIcon(pixmap)


def run() -> int:
    app = QApplication(sys.argv)
    lock = QLockFile(str(data_dir() / "aidex.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "AIDEX", "AIDEX уже запущен: смотри значок возле часов.")
        return 0
    app.aboutToQuit.connect(engine.stop)
    app.setQuitOnLastWindowClosed(False)
    window = Window()
    tray = QSystemTrayIcon(_icon())
    menu = QMenu()
    for title, handler in (("Настройки", window.show), ("Пауза", window.stop),
                           ("Слушать", window.start), ("Выход", app.quit)):
        action = QAction(title, menu)
        action.triggered.connect(lambda checked=False, h=handler: h())
        menu.addAction(action)
    tray.setContextMenu(menu)
    tray.setToolTip("AIDEX")
    tray.activated.connect(
        lambda reason: window.show() if reason == QSystemTrayIcon.Trigger else None)
    tray.show()
    window.show()
    window.start()
    return app.exec()
