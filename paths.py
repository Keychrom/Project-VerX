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
USER_EXTENSIONS_DIR = os.path.join(APP_DATA_DIR, "extensions")
PROJECT_EXTENSIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERX", "extensions")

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
    'USER_EXTENSIONS_DIR',
    'PROJECT_EXTENSIONS_DIR',
    'LEGACY_JSON_FILES',
    'DATA_KEY_SETTINGS',
    'DATA_KEY_BOOKMARKS',
    'DATA_KEY_HISTORY',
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
]
