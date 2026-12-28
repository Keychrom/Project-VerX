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

def _resolve_app_data_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "VERX")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "VERX")
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return os.path.join(xdg, "verx")
    return os.path.join(os.path.expanduser("~"), ".local", "share", "verx")


APP_DATA_DIR = _resolve_app_data_dir()
APP_DB_FILE = os.path.join(APP_DATA_DIR, "verx_data.db")
SETTINGS_FILE = os.path.join(APP_DATA_DIR, "settings.json")
BOOKMARKS_FILE = os.path.join(APP_DATA_DIR, "bookmarks.json")
HISTORY_FILE = os.path.join(APP_DATA_DIR, "history.json")
SESSION_FILE = os.path.join(APP_DATA_DIR, "session.json")
SESSION_STATE_FILE = os.path.join(APP_DATA_DIR, "session_state.json")
NOTES_FILE = os.path.join(APP_DATA_DIR, "notes.json")
SNAPSHOTS_FILE = os.path.join(APP_DATA_DIR, "snapshots.json")
WORKSPACES_FILE = os.path.join(APP_DATA_DIR, "workspaces.json")
READING_LIST_FILE = os.path.join(APP_DATA_DIR, "reading_list.json")
BENCHMARK_HISTORY_FILE = os.path.join(APP_DATA_DIR, "benchmark_history.json")
FRESH_START_MARKER_FILE = os.path.join(APP_DATA_DIR, "fresh_start_v1.done")
LOG_FILE = os.path.join(APP_DATA_DIR, "verx.log")
USER_EXTENSIONS_DIR = os.path.join(APP_DATA_DIR, "extensions")
if getattr(sys, "frozen", False):
    PROJECT_ROOT_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    PROJECT_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_EXTENSIONS_DIR = os.path.join(PROJECT_ROOT_DIR, "VERX", "extensions")

LEGACY_JSON_FILES = [
    SETTINGS_FILE,
    BOOKMARKS_FILE,
    HISTORY_FILE,
    SESSION_FILE,
    SESSION_STATE_FILE,
    NOTES_FILE,
    SNAPSHOTS_FILE,
    WORKSPACES_FILE,
    READING_LIST_FILE,
    BENCHMARK_HISTORY_FILE,
]

DATA_KEY_SETTINGS = "settings"
DATA_KEY_BOOKMARKS = "bookmarks"
DATA_KEY_HISTORY = "history"
DATA_KEY_DOWNLOAD_HISTORY = "download_history"
DATA_KEY_SESSION_URLS = "session_urls"
DATA_KEY_SESSION_STATE = "session_state"
DATA_KEY_NOTES = "notes"
DATA_KEY_SNAPSHOTS = "snapshots"
DATA_KEY_WORKSPACES = "workspaces"
DATA_KEY_READING_LIST = "reading_list"
DATA_KEY_BENCHMARK_HISTORY = "benchmark_history"
DATA_KEY_EXTENSION_STORAGE = "extension_storage"
DATA_KEY_EXTENSION_SETTINGS = "extension_settings"
DATA_KEY_EXTENSION_LOGS = "extension_logs"

DEFAULT_PROFILE_NAME = "default"
PROFILE_META_KEY_ACTIVE = "active_profile"
PROFILE_META_KEY_NAMES = "profile_names"
CURRENT_PROFILE_NAME = DEFAULT_PROFILE_NAME


def sanitize_profile_name(value):
    name = str(value or "").strip().lower()
    name = re.sub(r"[^a-z0-9_-]+", "-", name)
    name = name.strip("-_")
    if not name:
        return DEFAULT_PROFILE_NAME
    return name[:32]


def _profile_data_key(base_key, profile_name=None):
    key = str(base_key or "").strip()
    profile = sanitize_profile_name(profile_name if profile_name is not None else CURRENT_PROFILE_NAME)
    return f"profile:{profile}:{key}"


def _ensure_data_paths_and_migrate():
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
    except Exception:
        return


# ============================================================
# ログ出力
# ============================================================
# 配布(exe)時はコンソールが無く print() が見えないため、
# 標準出力/標準エラーをログファイルにもミラーする。既存の print() は
# 一切変更せず、そのままログにも残るようにするのが狙い。

_LOGGING_READY = False
_LOG_STREAM = None


class _TeeStream:
    """元のストリーム(あれば)とログファイルの両方へ書き込む薄いラッパー。"""

    def __init__(self, original, log_stream):
        self._original = original
        self._log = log_stream

    def write(self, text):
        try:
            if self._original is not None:
                self._original.write(text)
        except Exception:
            pass
        try:
            if self._log is not None:
                self._log.write(text)
                self._log.flush()
        except Exception:
            pass

    def flush(self):
        for s in (self._original, self._log):
            try:
                if s is not None:
                    s.flush()
            except Exception:
                pass

    def isatty(self):
        try:
            return bool(self._original and self._original.isatty())
        except Exception:
            return False


def _rotate_log_if_large(path, max_bytes=1_000_000):
    """ログが肥大化したら 1 世代だけ退避する(verx.log -> verx.log.1)。"""
    try:
        if os.path.exists(path) and os.path.getsize(path) > max_bytes:
            backup = path + ".1"
            try:
                if os.path.exists(backup):
                    os.remove(backup)
            except Exception:
                pass
            os.replace(path, backup)
    except Exception:
        pass


def setup_logging():
    """ログファイルへの出力を初期化する。失敗しても起動は止めない。"""
    global _LOGGING_READY, _LOG_STREAM
    if _LOGGING_READY:
        return
    _LOGGING_READY = True
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
        _rotate_log_if_large(LOG_FILE)
        _LOG_STREAM = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
        from datetime import datetime as _dt
        _LOG_STREAM.write(f"\n===== VERX session start {_dt.now().isoformat()} =====\n")
        _LOG_STREAM.flush()
    except Exception:
        _LOG_STREAM = None
        return

    try:
        sys.stdout = _TeeStream(getattr(sys, "stdout", None), _LOG_STREAM)
        sys.stderr = _TeeStream(getattr(sys, "stderr", None), _LOG_STREAM)
    except Exception:
        pass

    # 未捕捉例外(クラッシュ)もログに残す
    try:
        import traceback as _tb

        def _excepthook(exc_type, exc_value, exc_tb):
            try:
                if _LOG_STREAM is not None:
                    _LOG_STREAM.write("===== UNCAUGHT EXCEPTION =====\n")
                    _tb.print_exception(exc_type, exc_value, exc_tb, file=_LOG_STREAM)
                    _LOG_STREAM.flush()
            except Exception:
                pass
            # 元のフックにも渡す(開発時のコンソール表示を維持)
            try:
                sys.__excepthook__(exc_type, exc_value, exc_tb)
            except Exception:
                pass

        sys.excepthook = _excepthook
    except Exception:
        pass


def log_file_path():
    return LOG_FILE


__all__ = [
    '_resolve_app_data_dir',
    'APP_DATA_DIR',
    'APP_DB_FILE',
    'SETTINGS_FILE',
    'BOOKMARKS_FILE',
    'HISTORY_FILE',
    'SESSION_FILE',
    'SESSION_STATE_FILE',
    'NOTES_FILE',
    'SNAPSHOTS_FILE',
    'WORKSPACES_FILE',
    'READING_LIST_FILE',
    'BENCHMARK_HISTORY_FILE',
    'FRESH_START_MARKER_FILE',
    'LOG_FILE',
    'USER_EXTENSIONS_DIR',
    'PROJECT_EXTENSIONS_DIR',
    'LEGACY_JSON_FILES',
    'DATA_KEY_SETTINGS',
    'DATA_KEY_BOOKMARKS',
    'DATA_KEY_HISTORY',
    'DATA_KEY_DOWNLOAD_HISTORY',
    'DATA_KEY_SESSION_URLS',
    'DATA_KEY_SESSION_STATE',
    'DATA_KEY_NOTES',
    'DATA_KEY_SNAPSHOTS',
    'DATA_KEY_WORKSPACES',
    'DATA_KEY_READING_LIST',
    'DATA_KEY_BENCHMARK_HISTORY',
    'DATA_KEY_EXTENSION_STORAGE',
    'DATA_KEY_EXTENSION_SETTINGS',
    'DATA_KEY_EXTENSION_LOGS',
    'DEFAULT_PROFILE_NAME',
    'PROFILE_META_KEY_ACTIVE',
    'PROFILE_META_KEY_NAMES',
    'CURRENT_PROFILE_NAME',
    'sanitize_profile_name',
    '_profile_data_key',
    '_ensure_data_paths_and_migrate',
    'setup_logging',
    'log_file_path',
]
