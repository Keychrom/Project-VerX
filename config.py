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

DEFAULT_URL = "https://www.google.com"
DEFAULT_STOCK_SYMBOLS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B"]
APP_VERSION = "0.9.6"
DEFAULT_UPDATE_REPO = "Keychrom/Project-VerX"
DEFAULT_UPDATE_CHECK_INTERVAL_HOURS = 12
DEFAULT_UPDATER_CANDIDATES = (
    "verx_updater.exe",
    "updater.exe",
    "verx_updater.py",
    "updater.py",
)

MAX_HISTORY_ENTRIES = 1000
MAX_SESSION_RESTORE_TABS = 120

DEFAULT_TOOL_FEATURE_FLAGS = {
    'tools_hub': True,
    'tab_manager': True,
    'reader_mode': True,
    'snapshots': True,
    'workspace_tools': True,
    'page_export': True,
    'dev_tools': True,
    'translate': True,
    'bulk_tab_tools': True,
    'url_commands': True,
    'benchmark_tools': True,
    'bulk_url_tools': True,
    'tab_health_tools': True,
    'reading_insight_tools': True,
    'session_insight_tools': True,
    'tab_automation_tools': True,
    'command_palette_tools': True,
    'reading_list_tools': True,
    'home_customize_tools': True,
    'download_sort_tools': True,
    'duplicate_tab_tools': True,
    'stock_tools': True,
}

DEFAULT_HOME_CARD_VISIBILITY = {
    "kpis": True,
    "quick_actions": True,
    "recent_bookmarks": True,
    "recent_history": True,
    "workspaces": True,
    "search_results": True,
    "market_watch": True,
    "tab_insights": True,
    "downloads_overview": True,
    "recent_closed_tabs": True,
}

MOUSE_GESTURE_ACTIONS = {
    "back": {"label": "戻る", "description": "履歴を1つ戻る"},
    "forward": {"label": "進む", "description": "履歴を1つ進む"},
    "reload": {"label": "再読み込み", "description": "現在のページを再読み込み"},
    "new_tab": {"label": "新しいタブ", "description": "ホームを新しいタブで開く"},
    "close_tab": {"label": "タブを閉じる", "description": "現在のタブを閉じる"},
    "reopen_closed_tab": {"label": "閉じたタブを復元", "description": "最後に閉じたタブを復元"},
    "duplicate_tab": {"label": "タブを複製", "description": "現在のタブを複製する"},
    "open_settings": {"label": "設定を開く", "description": "設定ダイアログを開く"},
}

DEFAULT_MOUSE_GESTURE_BINDINGS = [
    {"action": "back", "gesture": "L"},
    {"action": "forward", "gesture": "R"},
    {"action": "reload", "gesture": "UD"},
    {"action": "new_tab", "gesture": "D"},
    {"action": "close_tab", "gesture": "DR"},
    {"action": "reopen_closed_tab", "gesture": "DU"},
    {"action": "duplicate_tab", "gesture": "RL"},
]

SUPPORTED_LANGUAGES = ("ja", "en")
STARTUP_SPLASH_STYLES = (
    "studio_nosa",
    "classic",
    "minimal",
    "neon",
    "sunrise",
    "mono",
    "custom",
    "none",
)

USER_AGENT_PRESETS = {
    "default": ("デフォルト (Chromium)", ""),
    "firefox_147_windows": (
        "Firefox 147 (Windows)",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0",
    ),
    "safari_165_macos": (
        "Safari 16.5 (macOS)",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Safari/605.1.15",
    ),
    "chrome_mobile_android": (
        "Chrome Mobile (Android)",
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36",
    ),
    "safari_mobile_ios": (
        "Safari Mobile (iOS)",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Mobile/15E148 Safari/604.1",
    ),
    "custom": ("カスタム", ""),
}

USER_AGENT_MODE_ALIASES = {
    "default": "default",
    "chromium": "default",
    "firefox": "firefox_147_windows",
    "firefox_147": "firefox_147_windows",
    "firefox_windows": "firefox_147_windows",
    "safari": "safari_165_macos",
    "safari_macos": "safari_165_macos",
    "chrome_mobile": "chrome_mobile_android",
    "android": "chrome_mobile_android",
    "chrome_android": "chrome_mobile_android",
    "safari_mobile": "safari_mobile_ios",
    "ios": "safari_mobile_ios",
    "safari_ios": "safari_mobile_ios",
    "custom": "custom",
}

SITE_PERMISSION_FEATURES = {
    "notifications_enabled": (QWebEnginePage.Feature.Notifications, "通知"),
    "geolocation_enabled": (QWebEnginePage.Feature.Geolocation, "位置情報"),
    "mic_enabled": (QWebEnginePage.Feature.MediaAudioCapture, "マイク"),
    "camera_enabled": (QWebEnginePage.Feature.MediaVideoCapture, "カメラ"),
    "media_av_enabled": (QWebEnginePage.Feature.MediaAudioVideoCapture, "カメラ+マイク"),
}

FEATURE_TO_SITE_PERMISSION_KEY = {}
for _perm_key, _perm_info in SITE_PERMISSION_FEATURES.items():
    try:
        _feature_enum = _perm_info[0]
        FEATURE_TO_SITE_PERMISSION_KEY[_feature_enum] = _perm_key
    except Exception:
        pass


def normalize_user_agent_mode(value):
    key = str(value or "default").strip().lower()
    legacy_map = {
        "chrome_windows": "default",
        "edge_windows": "default",
        "firefox_windows": "firefox_147_windows",
        "safari_macos": "safari_165_macos",
    }
    key = legacy_map.get(key, key)
    if key in USER_AGENT_PRESETS:
        return key
    return "default"


def sanitize_custom_user_agent(value):
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    return text[:512]


def _version_tuple(value):
    nums = re.findall(r"\d+", str(value or ""))
    if not nums:
        return ()
    return tuple(int(x) for x in nums[:4])


def _is_newer_version(latest, current):
    latest_key = _version_tuple(latest)
    current_key = _version_tuple(current)
    if not latest_key or not current_key:
        return False
    size = max(len(latest_key), len(current_key), 3)
    latest_key += (0,) * (size - len(latest_key))
    current_key += (0,) * (size - len(current_key))
    return latest_key > current_key


def normalize_startup_splash_style(value):
    key = str(value or "").strip().lower().replace("-", "_")
    if key in STARTUP_SPLASH_STYLES:
        return key
    return "studio_nosa"


def normalize_mouse_gesture_sequence(value):
    text = str(value or "").upper()
    replacements = {
        "LEFT": "L",
        "RIGHT": "R",
        "UP": "U",
        "DOWN": "D",
        "HIDARI": "L",
        "MIGI": "R",
        "UE": "U",
        "SHITA": "D",
        "←": "L",
        "→": "R",
        "↑": "U",
        "↓": "D",
        "左": "L",
        "右": "R",
        "上": "U",
        "下": "D",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = text.replace(",", "").replace(" ", "").replace("-", "").replace(">", "")
    return "".join(ch for ch in text if ch in "LRUD")[:12]


def sanitize_mouse_gesture_action(value):
    key = str(value or "").strip()
    return key if key in MOUSE_GESTURE_ACTIONS else ""


def sanitize_mouse_gesture_bindings(value):
    if isinstance(value, list):
        items = value
        fallback_to_default = False
    else:
        items = DEFAULT_MOUSE_GESTURE_BINDINGS
        fallback_to_default = True
    cleaned = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        action = sanitize_mouse_gesture_action(item.get("action"))
        gesture = normalize_mouse_gesture_sequence(item.get("gesture"))
        if not action or not gesture or gesture in seen:
            continue
        seen.add(gesture)
        cleaned.append({"action": action, "gesture": gesture})
    if cleaned or not fallback_to_default:
        return cleaned
    return [dict(item) for item in DEFAULT_MOUSE_GESTURE_BINDINGS]


def load_startup_splash_style_from_file():
    try:
        data = _data_load(DATA_KEY_SETTINGS, default={}, legacy_path=SETTINGS_FILE)
        if isinstance(data, dict):
            return normalize_startup_splash_style(data.get("startup_splash_style", "studio_nosa"))
    except Exception:
        pass
    return "studio_nosa"


def default_startup_splash_custom():
    return {
        "header_text": "CUSTOM BOOT",
        "title_text": "VERX",
        "bg_color": "#10131a",
        "border_color": "#2c3440",
        "title_color": "#e9f0f6",
        "message_color": "#9fb0bf",
        "progress_bg_color": "#171d25",
        "progress_chunk_color": "#7fc8ff",
        "header_font_size": 9,
        "title_font_size": 24,
        "message_font_size": 9,
    }


def sanitize_startup_splash_custom(value):
    base = default_startup_splash_custom()
    if not isinstance(value, dict):
        return base.copy()
    out = base.copy()
    for key in (
        "bg_color",
        "border_color",
        "title_color",
        "message_color",
        "progress_bg_color",
        "progress_chunk_color",
    ):
        out[key] = _normalize_hex_color(value.get(key, out[key]))
    for key in ("header_text", "title_text"):
        text = str(value.get(key, out[key]) if isinstance(value, dict) else out[key]).replace("\r", " ").replace("\n", " ").strip()
        if not text:
            text = out[key]
        out[key] = text[:36]
    for key, lo, hi in (
        ("header_font_size", 7, 24),
        ("title_font_size", 12, 48),
        ("message_font_size", 7, 24),
    ):
        try:
            out[key] = max(lo, min(hi, int(value.get(key, out[key]))))
        except Exception:
            pass
    return out


def load_startup_splash_custom_from_file():
    try:
        data = _data_load(DATA_KEY_SETTINGS, default={}, legacy_path=SETTINGS_FILE)
        if isinstance(data, dict):
            return sanitize_startup_splash_custom(data.get("startup_splash_custom", {}))
    except Exception:
        pass
    return default_startup_splash_custom()


def load_startup_theme_from_file():
    theme = "dark"
    accent = "#af52de"
    try:
        data = _data_load(DATA_KEY_SETTINGS, default={}, legacy_path=SETTINGS_FILE)
        if isinstance(data, dict):
            if str(data.get("theme", "dark")).strip().lower() == "light":
                theme = "light"
            accent = _normalize_hex_color(data.get("accent_color", accent))
    except Exception:
        pass
    return theme, accent


__all__ = [
    'DEFAULT_URL',
    'DEFAULT_STOCK_SYMBOLS',
    'APP_VERSION',
    'DEFAULT_UPDATE_REPO',
    'DEFAULT_UPDATE_CHECK_INTERVAL_HOURS',
    'DEFAULT_UPDATER_CANDIDATES',
    'MAX_HISTORY_ENTRIES',
    'MAX_SESSION_RESTORE_TABS',
    'DEFAULT_TOOL_FEATURE_FLAGS',
    'DEFAULT_HOME_CARD_VISIBILITY',
    'MOUSE_GESTURE_ACTIONS',
    'DEFAULT_MOUSE_GESTURE_BINDINGS',
    'SUPPORTED_LANGUAGES',
    'STARTUP_SPLASH_STYLES',
    'USER_AGENT_PRESETS',
    'USER_AGENT_MODE_ALIASES',
    'SITE_PERMISSION_FEATURES',
    'FEATURE_TO_SITE_PERMISSION_KEY',
    '_perm_key',
    '_perm_info',
    'normalize_user_agent_mode',
    'sanitize_custom_user_agent',
    '_version_tuple',
    '_is_newer_version',
    'normalize_startup_splash_style',
    'normalize_mouse_gesture_sequence',
    'sanitize_mouse_gesture_action',
    'sanitize_mouse_gesture_bindings',
    'load_startup_splash_style_from_file',
    'default_startup_splash_custom',
    'sanitize_startup_splash_custom',
    'load_startup_splash_custom_from_file',
    'load_startup_theme_from_file',
]
