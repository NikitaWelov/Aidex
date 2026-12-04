"""Окно AIDEX и значок в трее."""
import base64
import math
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSystemTrayIcon, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import __version__
from .bootstrap import delete_unused_models, engine
from .chat import parse_progress, to_html
from .config import Config, data_dir
from .hardware import MODELS, describe
from .logo_data import LOGO_PNG
from .mail import save_password
from .runtime import run_voice

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

STYLE = """
QWidget { background: #080a1c; color: #e8eaff; font-family: "Segoe UI"; font-size: 13px; }
QLabel, QCheckBox { background: transparent; }
#title { font-size: 24px; font-weight: 700; letter-spacing: 4px; color: #19e6ff; }
#status { color: #aab0e6; }
#hint { color: #8b91c4; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: transparent; color: #8b91c4; padding: 9px 22px;
  border-bottom: 2px solid #1b1f45; }
QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #19e6ff; }
QTextBrowser { background: #0c0f28; border: 1px solid #232a63; border-radius: 14px;
  padding: 8px; }
QGroupBox { background: #0e1130; border: 1px solid #232a63; border-radius: 12px;
  margin-top: 18px; padding: 12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #19e6ff; }
QLineEdit, QComboBox, QPlainTextEdit { background: #080a1c; border: 1px solid #2c3478;
  border-radius: 8px; padding: 7px 9px; selection-background-color: #6a2cf5; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border: 1px solid #19e6ff; }
QComboBox QAbstractItemView { background: #0e1130; selection-background-color: #3b2a9e; }
QPushButton { background: #151947; border: 1px solid #343c8c; border-radius: 10px;
  padding: 9px 18px; }
QPushButton:hover { border: 1px solid #19e6ff; }
QPushButton#primary { border: 0; font-weight: 600; color: white;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00bfe6, stop:0.5 #2f6bff,
  stop:1 #9b30ff); }
QProgressBar { background: #0c0f28; border: 1px solid #232a63; border-radius: 8px;
  height: 18px; text-align: center; }
QProgressBar::chunk { border-radius: 7px;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #19e6ff, stop:1 #9b30ff); }
QScrollArea { border: 0; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: #343c8c; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QMenu { background: #0e1130; border: 1px solid #232a63; }
QMenu::item:selected { background: #3b2a9e; }
"""

STATES = {"loading": ("Запускаюсь…", 0.18, 0.12), "listening": ("Слушаю", 0.35, 0.16),
          "thinking": ("Думаю…", 0.55, 0.32), "speaking": ("Отвечаю", 1.0, 0.45),
          "paused": ("Пауза", 0.05, 0.0), "error": ("Ошибка запуска", 0.05, 0.0)}


def logo() -> QPixmap:
    pixmap = QPixmap()
    pixmap.loadFromData(base64.b64decode(LOGO_PNG))
    return pixmap


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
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
    state = Signal(str)
    hardware = Signal(str)


class Wave(QWidget):
    """Звуковые полоски из логотипа; высота зависит от того, чем занят помощник."""

    HEIGHTS = (0.3, 0.65, 1.0, 0.65, 0.3)

    def __init__(self):
        super().__init__()
        self.setFixedSize(78, 52)
        self.state, self.phase = "loading", 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)

    def tick(self):
        if self.isVisible():
            self.phase += STATES[self.state][2]
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        gradient = QLinearGradient(QPointF(0, 0), QPointF(self.width(), self.height()))
        gradient.setColorAt(0, QColor("#12f6ff"))
        gradient.setColorAt(1, QColor("#9b30ff"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        strength = STATES[self.state][1]
        for index, base in enumerate(self.HEIGHTS):
            swing = 0.55 + 0.45 * math.sin(self.phase + index * 1.1)
            height = max(8.0, 50 * base * strength * swing + 8 * base)
            painter.drawRoundedRect(
                QRectF(6 + index * 15, (self.height() - height) / 2, 8, height), 4, 4)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.config = Config.load()
        self.worker = None
        self.stop_event = threading.Event()
        self.signals = Signals()
        self.setWindowTitle(f"AIDEX {__version__}")
        self.setWindowIcon(QIcon(logo()))
        self.setStyleSheet(STYLE)
        self.resize(620, 720)
        self.setMinimumSize(520, 560)

        image = QLabel()
        image.setPixmap(logo().scaled(58, 58, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        title = QLabel("AIDEX")
        title.setObjectName("title")
        self.status = QLabel()
        self.status.setObjectName("status")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(title)
        names.addWidget(self.status)
        self.wave = Wave()
        header = QHBoxLayout()
        header.addWidget(image)
        header.addSpacing(8)
        header.addLayout(names)
        header.addStretch()
        header.addWidget(self.wave)

        tabs = QTabWidget()
        tabs.addTab(self._dialog_tab(), "Диалог")
        tabs.addTab(self._settings_tab(), "Настройки")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.addLayout(header)
        layout.addWidget(tabs)

        self.signals.line.connect(self.on_line)
        self.signals.state.connect(self.set_state)
        self.signals.hardware.connect(self.hardware.setText)
        self.set_state("loading")
        self.on_line(f"Версия {__version__}. Модели и настройки: {data_dir()}")
        QTimer.singleShot(0, lambda: threading.Thread(
            target=lambda: self.signals.hardware.emit(describe()), daemon=True).start())

    # --- вкладки ---
    def _dialog_tab(self):
        page = QWidget()
        self.journal = QTextBrowser()
        self.journal.document().setMaximumBlockCount(1500)
        self.progress = QProgressBar()
        self.progress.hide()
        listen = QPushButton("Слушать")
        listen.setObjectName("primary")
        listen.clicked.connect(lambda: self.start())
        pause = QPushButton("Пауза")
        pause.clicked.connect(lambda: self.pause())
        buttons = QHBoxLayout()
        buttons.addWidget(listen, 2)
        buttons.addWidget(pause, 1)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.addWidget(self.journal)
        layout.addWidget(self.progress)
        layout.addLayout(buttons)
        return page

    def _group(self, title):
        box = QGroupBox(title)
        form = QFormLayout(box)
        form.setVerticalSpacing(9)
        return box, form

    def _hint(self, text):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        return label

    def _settings_tab(self):
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 8, 0)

        box, form = self._group("Помощник")
        self.name = QLineEdit(self.config.name)
        self.aliases = QLineEdit(self.config.aliases)
        self.aliases.setPlaceholderText("через запятую, например: алекс, индекс")
        self.microphone = QComboBox()
        self.microphone.addItem("По умолчанию", "")
        for title in self._microphones():
            self.microphone.addItem(title, title)
        self.microphone.setCurrentIndex(max(0, self.microphone.findData(self.config.microphone)))
        self.voice = QComboBox()
        self.voice.addItems(["eugene", "aidar", "baya", "kseniya", "xenia"])
        self.voice.setCurrentText(self.config.voice)
        self.heard = QCheckBox("Показывать всё услышанное")
        self.heard.setChecked(self.config.show_heard)
        self.startup = QCheckBox("Запускать вместе с Windows")
        self.startup.setChecked(autostart())
        form.addRow("Имя", self.name)
        form.addRow("Варианты имени", self.aliases)
        form.addRow("Микрофон", self.microphone)
        form.addRow("Голос", self.voice)
        form.addRow(self.heard)
        form.addRow(self.startup)
        column.addWidget(box)

        box, form = self._group("Нейросеть")
        self.hardware = self._hint("Определяю железо…")
        self.model = QComboBox()
        self.model.setEditable(True)
        for tag, about in MODELS:
            self.model.addItem(f"{tag} — {about}", tag)
        index = self.model.findData(self.config.model)
        if index >= 0:
            self.model.setCurrentIndex(index)
        else:
            self.model.setEditText(self.config.model)
        clean = QPushButton("Удалить остальные скачанные модели")
        clean.clicked.connect(lambda: self.clean_models())
        form.addRow(self.hardware)
        form.addRow("Модель", self.model)
        form.addRow(self._hint("Новая модель скачается после «Сохранить». Можно вписать "
                               "любое имя из каталога Ollama. Чем больше модель, тем "
                               "умнее и медленнее."))
        form.addRow(clean)
        column.addWidget(box)

        box, form = self._group("Поиск файлов")
        self.folders = QPlainTextEdit("\n".join(self.config.search_folders))
        self.folders.setFixedHeight(110)
        form.addRow(self.folders)
        column.addWidget(box)

        box, form = self._group("Почта")
        self.imap_host = QLineEdit(self.config.imap_host)
        self.imap_host.setPlaceholderText("imap.yandex.ru, imap.gmail.com …")
        self.imap_user = QLineEdit(self.config.imap_user)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("оставь пустым, чтобы не менять")
        form.addRow("Сервер IMAP", self.imap_host)
        form.addRow("Адрес", self.imap_user)
        form.addRow("Пароль приложения", self.password)
        column.addWidget(box)
        column.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        save = QPushButton("Сохранить и перезапустить")
        save.setObjectName("primary")
        save.clicked.connect(lambda: self.apply())
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addWidget(scroll)
        layout.addWidget(save)
        return page

    # --- события ---
    def on_line(self, line):
        progress = parse_progress(line)
        if progress:
            title, percent, size = progress
            self.progress.setValue(percent)
            self.progress.setFormat(f"{title}: {percent}% из {size} МБ")
            self.progress.setVisible(percent < 100)
            return
        self.journal.append(to_html(line, self.config.name))
        bar = self.journal.verticalScrollBar()
        bar.setValue(bar.maximum())

    def set_state(self, state):
        self.wave.state = state
        text = STATES[state][0]
        if state == "listening":
            text += f" — скажи «{self.config.name}»"
        self.status.setText(text)

    def _microphones(self):
        try:
            import sounddevice as sd
            names = [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
            return list(dict.fromkeys(names))
        except Exception:
            return []

    def selected_model(self) -> str:
        index = self.model.currentIndex()
        text = self.model.currentText().strip()
        if index >= 0 and text == self.model.itemText(index):
            return self.model.itemData(index)
        return text

    def apply(self):
        self.config.name = self.name.text().strip() or "AIDEX"
        self.config.aliases = self.aliases.text().strip()
        self.config.show_heard = self.heard.isChecked()
        self.config.microphone = self.microphone.currentData()
        self.config.voice = self.voice.currentText()
        self.config.model = self.selected_model() or Config().model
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
        self.signals.line.emit(f"Настройки сохранены. Модель: {self.config.model}")
        self.start()

    def clean_models(self):
        config = Config.load()
        question = f"Удалить все скачанные модели, кроме {config.model}?"
        if QMessageBox.question(self, "AIDEX", question) != QMessageBox.Yes:
            return

        def work():
            try:
                names = delete_unused_models(config)
                self.signals.line.emit(
                    "Удалены модели: " + ", ".join(names) if names else "Лишних моделей нет.")
            except Exception as error:
                self.signals.line.emit(f"Не удалось удалить: {error}")

        threading.Thread(target=work, daemon=True).start()

    def stop(self) -> bool:
        if self.worker and self.worker.is_alive():
            self.stop_event.set()
            self.worker.join(timeout=5)
            return not self.worker.is_alive()
        return True

    def pause(self):
        if self.stop():
            self.set_state("paused")

    def start(self):
        if not self.stop():
            self.signals.line.emit("Помощник ещё заканчивает ответ, повтори через минуту.")
            return
        self.stop_event = threading.Event()
        config, event = Config.load(), self.stop_event
        self.config = config
        self.set_state("loading")

        def state(value):
            if not event.is_set():
                self.signals.state.emit(value)

        def work():
            try:
                run_voice(config, self.signals.line.emit, event.is_set, state)
            except Exception as error:
                self.signals.line.emit(f"Не удалось запуститься: {error}")
                state("error")

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def closeEvent(self, event):
        event.ignore()
        self.hide()


def run() -> int:
    if sys.platform == "win32":     # чтобы на панели задач был значок AIDEX
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AIDEX")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(logo()))
    lock = QLockFile(str(data_dir() / "aidex.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "AIDEX", "AIDEX уже запущен: смотри значок возле часов.")
        return 0
    app.aboutToQuit.connect(engine.stop)
    app.setQuitOnLastWindowClosed(False)
    window = Window()
    tray = QSystemTrayIcon(QIcon(logo()))
    menu = QMenu()
    menu.setStyleSheet(STYLE)
    for title, handler in (("Открыть", window.show), ("Пауза", window.pause),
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
