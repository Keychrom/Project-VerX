import sys
import json
import os
import copy
import ast
import importlib.util
import random
import string
import base64
import hashlib
import uuid
import html
import time
import re
import sqlite3
import zlib
import tempfile
import threading
import statistics
import platform
import math
import difflib
import subprocess
import shutil
import shlex
from collections import Counter
from functools import partial
from datetime import datetime
from urllib.parse import quote_plus, unquote_plus, quote, urlencode
from urllib.request import Request, urlopen

import qtawesome as qta
from PySide6 import __version__ as PySide6Version
from PySide6.QtCore import QUrl, QSize, Qt, QStandardPaths, Signal, QTimer, QPropertyAnimation, QRect, QEvent, QThread, QPoint
from PySide6.QtWidgets import (QApplication, QMainWindow, QToolBar,
                               QLineEdit, QTabWidget, QVBoxLayout, QWidget,
                               QDialog, QDialogButtonBox, QFormLayout, QMenu, QFileDialog,
                               QHBoxLayout, QPushButton, QLabel, QTextEdit, QTableWidget,
                               QTableWidgetItem, QHeaderView, QMessageBox, QSizePolicy, QToolButton,
                               QCheckBox, QGroupBox, QScrollArea, QFrame, QSplitter,
                               QSpinBox, QComboBox, QProgressBar, QListWidget, QListWidgetItem,
                               QDockWidget, QSlider, QStatusBar, QRadioButton, QButtonGroup, QStackedWidget,
                               QAbstractItemView,
                               QInputDialog, QColorDialog, QTabBar, QStylePainter, QStyleOptionTab, QStyle)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtGui import QAction, QKeySequence, QColor, QPalette, QFont, QIcon, QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from theme import *  # noqa: F401,F403
from paths import *  # noqa: F401,F403
from datastore import *  # noqa: F401,F403
from config import *  # noqa: F401,F403
from i18n import *  # noqa: F401,F403
from widgets import *  # noqa: F401,F403
from extensions import *  # noqa: F401,F403
from main_window import *  # noqa: F401,F403

# ============================================================
# エントリポイント
# ============================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    setup_logging()
    startup_theme, startup_accent = load_startup_theme_from_file()
    splash_style = load_startup_splash_style_from_file()
    splash_custom = load_startup_splash_custom_from_file()

    splash = None
    splash_log = None
    boot_log_lines = []
    update_startup_progress = None

    if splash_style != "none":
        splash = QWidget(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        splash.setObjectName("startupSplash")
        if splash_style == "studio_nosa":
            splash.setFixedSize(560, 280)
        elif splash_style in ("classic", "sunrise"):
            splash.setFixedSize(500, 180)
        elif splash_style == "custom":
            splash.setFixedSize(520, 220)
        else:
            splash.setFixedSize(460, 140)
        splash_layout = QVBoxLayout(splash)
        if splash_style == "studio_nosa":
            splash_layout.setContentsMargins(18, 16, 18, 16)
            splash_layout.setSpacing(8)
        else:
            splash_layout.setContentsMargins(18, 14, 18, 14)
            splash_layout.setSpacing(10)

        splash_header = QLabel("VERX STARTUP")
        splash_title = QLabel("VERX")
        splash_message = QLabel("起動準備中...")
        splash_progress = QProgressBar()
        splash_progress.setRange(0, 100)
        splash_progress.setValue(0)
        splash_progress.setTextVisible(True)

        if splash_style == "studio_nosa":
            splash_header.setText("STUDIO-NOSA STYLE BOOT")
            splash_header.setStyleSheet("font-size: 9pt; letter-spacing: 1px; color: #86e3ff;")
            splash_title.setStyleSheet("font-size: 28px; font-weight: 700; color: #f5fbff; letter-spacing: 2px;")
            splash_message.setStyleSheet("font-size: 9pt; color: #9fc3cf;")
            splash_progress.setFormat("LOADING %p%")
            splash_log = QTextEdit()
            splash_log.setReadOnly(True)
            splash_log.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            splash_log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            splash_log.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size: 8.5pt;")
        elif splash_style == "classic":
            splash_header.setText("VERX BOOT")
            splash_header.setStyleSheet("font-size: 10pt; color: #d8d8d8;")
            splash_title.setStyleSheet("font-size: 24px; font-weight: 700; color: #ffffff;")
            splash_message.setStyleSheet("font-size: 9pt; color: #d0d0d0;")
            splash_progress.setFormat("%p%")
        elif splash_style == "neon":
            splash_header.setText("NEON BOOT")
            splash_header.setStyleSheet("font-size: 10pt; color: #ff6ad5;")
            splash_title.setStyleSheet("font-size: 22px; font-weight: 700; color: #5ef2ff;")
            splash_message.setStyleSheet("font-size: 9pt; color: #d7f7ff;")
            splash_progress.setFormat("NEON %p%")
        elif splash_style == "sunrise":
            splash_header.setText("SUNRISE BOOT")
            splash_header.setStyleSheet("font-size: 10pt; color: #ffbf69;")
            splash_title.setStyleSheet("font-size: 24px; font-weight: 700; color: #fff7e6;")
            splash_message.setStyleSheet("font-size: 9pt; color: #ffe0b0;")
            splash_progress.setFormat("START %p%")
        elif splash_style == "custom":
            splash_header.setText(str(splash_custom.get("header_text", "CUSTOM BOOT")))
            splash_title.setText(str(splash_custom.get("title_text", "VERX")))
            splash_header.setStyleSheet(
                f"font-size: {int(splash_custom['header_font_size'])}pt; color: {splash_custom['message_color']};"
            )
            splash_title.setStyleSheet(
                f"font-size: {int(splash_custom['title_font_size'])}px; font-weight: 700; color: {splash_custom['title_color']};"
            )
            splash_message.setStyleSheet(
                f"font-size: {int(splash_custom['message_font_size'])}pt; color: {splash_custom['message_color']};"
            )
            splash_progress.setFormat("%p%")
        elif splash_style == "mono":
            splash_header.setText("MONO BOOT")
            splash_header.setStyleSheet("font-size: 9pt; color: #bbbbbb;")
            splash_title.setStyleSheet("font-size: 21px; font-weight: 700; color: #f2f2f2;")
            splash_message.setStyleSheet("font-size: 9pt; color: #c8c8c8;")
            splash_progress.setFormat("%p%")
        else:
            splash_header.setText("STARTING")
            splash_header.setStyleSheet("font-size: 9pt; color: #8ea4b5;")
            splash_title.setStyleSheet("font-size: 20px; font-weight: 700; color: #e9f0f6;")
            splash_message.setStyleSheet("font-size: 9pt; color: #9fb0bf;")
            splash_progress.setFormat("%p%")

        splash_layout.addWidget(splash_header)
        splash_layout.addWidget(splash_title)
        splash_layout.addWidget(splash_message)
        splash_layout.addWidget(splash_progress)
        if splash_log is not None:
            splash_layout.addWidget(splash_log, 1)

        if splash_style == "studio_nosa":
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #05080d; border: 1px solid #1d4f63; border-radius: 10px; }
                QProgressBar { border: 1px solid #1d4f63; border-radius: 4px; background-color: #0c131a; color: #b7ecff; text-align: center; height: 15px; }
                QProgressBar::chunk { background-color: #1dc6ff; border-radius: 3px; }
                QTextEdit { background-color: #071017; color: #8fd4ea; border: 1px solid #173e4e; border-radius: 6px; padding: 6px; }
                """
            )
        elif splash_style == "classic":
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #161616; border: 1px solid #3f3f3f; border-radius: 8px; }
                QProgressBar { border: 1px solid #444444; border-radius: 5px; background-color: #242424; color: #f0f0f0; text-align: center; height: 16px; }
                QProgressBar::chunk { background-color: #4da3ff; border-radius: 4px; }
                """
            )
        elif splash_style == "neon":
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #0b0510; border: 1px solid #7b2cbf; border-radius: 8px; }
                QProgressBar { border: 1px solid #9d4edd; border-radius: 5px; background-color: #170923; color: #f5ddff; text-align: center; height: 14px; }
                QProgressBar::chunk { background-color: #00f5ff; border-radius: 4px; }
                """
            )
        elif splash_style == "sunrise":
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #2a1200; border: 1px solid #cc7a00; border-radius: 8px; }
                QProgressBar { border: 1px solid #e09f3e; border-radius: 5px; background-color: #4a2306; color: #fff2dd; text-align: center; height: 15px; }
                QProgressBar::chunk { background-color: #ffd166; border-radius: 4px; }
                """
            )
        elif splash_style == "custom":
            splash.setStyleSheet(
                f"""
                QWidget#startupSplash {{ background-color: {splash_custom['bg_color']}; border: 1px solid {splash_custom['border_color']}; border-radius: 8px; }}
                QProgressBar {{ border: 1px solid {splash_custom['border_color']}; border-radius: 4px; background-color: {splash_custom['progress_bg_color']}; color: {splash_custom['title_color']}; text-align: center; height: 13px; }}
                QProgressBar::chunk {{ background-color: {splash_custom['progress_chunk_color']}; border-radius: 3px; }}
                """
            )
        elif splash_style == "mono":
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #111111; border: 1px solid #4a4a4a; border-radius: 6px; }
                QProgressBar { border: 1px solid #595959; border-radius: 3px; background-color: #1a1a1a; color: #e6e6e6; text-align: center; height: 12px; }
                QProgressBar::chunk { background-color: #cfcfcf; border-radius: 2px; }
                """
            )
        else:
            splash.setStyleSheet(
                """
                QWidget#startupSplash { background-color: #10131a; border: 1px solid #2c3440; border-radius: 6px; }
                QProgressBar { border: 1px solid #37414d; border-radius: 3px; background-color: #171d25; color: #c8d8e4; text-align: center; height: 12px; }
                QProgressBar::chunk { background-color: #7fc8ff; border-radius: 2px; }
                """
            )

        screen = app.primaryScreen()
        if screen:
            geometry = screen.availableGeometry()
            splash.move(
                geometry.x() + (geometry.width() - splash.width()) // 2,
                geometry.y() + (geometry.height() - splash.height()) // 2,
            )
        splash.show()
        app.processEvents()

        def update_startup_progress(value, message):
            progress = max(0, min(100, int(value)))
            splash_progress.setValue(progress)
            if splash_style == "studio_nosa" and splash_log is not None:
                splash_message.setText(message)
                stamp = datetime.now().strftime("%H:%M:%S")
                boot_log_lines.append(f"[{stamp}] {progress:>3}%  {message}")
                if len(boot_log_lines) > 9:
                    del boot_log_lines[:len(boot_log_lines) - 9]
                splash_log.setPlainText("\n".join(boot_log_lines))
            elif splash_style == "classic":
                splash_message.setText(f"{message} ({progress}%)")
            else:
                splash_message.setText(message)
            app.processEvents()

    window = MainWindow(startup_progress_callback=update_startup_progress)
    if splash is not None:
        splash.close()
    if startup_theme == "light":
        app.setStyleSheet(themed_stylesheet(LIGHT_STYLESHEET, startup_accent))
    else:
        app.setStyleSheet(themed_stylesheet(DARK_STYLESHEET, startup_accent))
    window.show()
    sys.exit(app.exec())
