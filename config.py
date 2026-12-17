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
APP_VERSION = "0.9.7"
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

# 強化トラッキング防止: 代表的な既知トラッカー/解析/広告配信ドメイン。
# サブドメイン一致でブロックされる(should_block が末尾一致を見る)。
# 外部ブロックリストを取得できない環境でも最低限効くよう内蔵している。
BUILTIN_TRACKER_DOMAINS = (
    "doubleclick.net",
    "google-analytics.com",
    "googletagmanager.com",
    "googletagservices.com",
    "googlesyndication.com",
    "googleadservices.com",
    "adservice.google.com",
    "pagead2.googlesyndication.com",
    "scorecardresearch.com",
    "quantserve.com",
    "adnxs.com",
    "rubiconproject.com",
    "pubmatic.com",
    "openx.net",
    "criteo.com",
    "criteo.net",
    "taboola.com",
    "outbrain.com",
    "moatads.com",
    "adsrvr.org",
    "amazon-adsystem.com",
    "facebook.net",
    "connect.facebook.net",
    "ads-twitter.com",
    "analytics.twitter.com",
    "bat.bing.com",
    "hotjar.com",
    "mixpanel.com",
    "segment.com",
    "segment.io",
    "fullstory.com",
    "mouseflow.com",
    "crazyegg.com",
    "optimizely.com",
    "branch.io",
    "appsflyer.com",
    "adjust.com",
    "kochava.com",
    "chartbeat.com",
    "newrelic.com",
    "nr-data.net",
    "sentry.io",
    "amplitude.com",
    "heapanalytics.com",
    "yandex.ru",
    "mc.yandex.ru",
)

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
TRANSLATE_TARGET_LANGUAGES = {
    "ja": "日本語",
    "en": "English",
    "zh-CN": "中文（簡体）",
    "zh-TW": "中文（繁体）",
    "ko": "한국어",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "pt": "Português",
    "ru": "Русский",
    "ar": "العربية",
}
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


# ============================================================
# 設定スキーマ + 部分復旧
# ============================================================
# 各設定キーに「デフォルト値」と「強制(コアース)関数」を定義する。
# coerce(raw_value) は常に妥当な値を返すか、例外を投げる。
# 一つのキーが壊れていても他のキーには影響させない(部分復旧)のが狙い。


def _coerce_bool(default):
    def fn(v):
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float)):
            return bool(v)
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        raise ValueError("not a bool")
    return fn


def _coerce_int(default, lo=None, hi=None):
    def fn(v):
        n = int(v)
        if lo is not None:
            n = max(lo, n)
        if hi is not None:
            n = min(hi, n)
        return n
    return fn


def _coerce_float(default, lo=None, hi=None):
    def fn(v):
        n = float(v)
        if lo is not None:
            n = max(lo, n)
        if hi is not None:
            n = min(hi, n)
        return n
    return fn


def _coerce_str(default, allowed=None, strip=True):
    def fn(v):
        s = str(v)
        if strip:
            s = s.strip()
        if allowed is not None and s not in allowed:
            raise ValueError("not in allowed set")
        return s
    return fn


def _coerce_str_list(default):
    def fn(v):
        if not isinstance(v, list):
            raise ValueError("not a list")
        return [str(x).strip() for x in v if str(x).strip()]
    return fn


def _coerce_passthrough_dict(default):
    def fn(v):
        if not isinstance(v, dict):
            raise ValueError("not a dict")
        return v
    return fn


# キー -> (デフォルト, コアース関数)
SETTINGS_SCHEMA = {
    "new_tab_url": (DEFAULT_URL, _coerce_str(DEFAULT_URL)),
    "search_engine": ("Google", _coerce_str("Google")),
    "language": ("ja", _coerce_str("ja", allowed=set(SUPPORTED_LANGUAGES))),
    "translate_target_language": (
        "ja",
        _coerce_str("ja", allowed=set(TRANSLATE_TARGET_LANGUAGES.keys())),
    ),
    "theme": ("dark", _coerce_str("dark", allowed={"dark", "light"})),
    "accent_color": ("#af52de", _normalize_hex_color),
    "font_size": (10, _coerce_int(10, 8, 24)),
    "max_tab_width": (200, _coerce_int(200, 80, 400)),
    "tab_bar_position": ("top", _coerce_str("top", allowed={"top", "left", "right", "bottom"})),
    "restore_session": (True, _coerce_bool(True)),
    "show_status_bar": (True, _coerce_bool(True)),
    "tab_sleep_enabled": (True, _coerce_bool(True)),
    "tab_sleep_minutes": (25, _coerce_int(25, 2, 240)),
    "tab_sleep_exclude_pinned": (True, _coerce_bool(True)),
    "tab_sleep_show_thumbnail": (True, _coerce_bool(True)),
    "startup_splash_style": ("studio_nosa", normalize_startup_splash_style),
    "startup_splash_custom": (None, sanitize_startup_splash_custom),
    "do_not_track": (False, _coerce_bool(False)),
    "javascript_enabled": (True, _coerce_bool(True)),
    "adblock_enabled": (True, _coerce_bool(True)),
    "adblock_lists": (
        ["https://easylist.to/easylist/easylist.txt"],
        _coerce_str_list(["https://easylist.to/easylist/easylist.txt"]),
    ),
    # 新規: 強化トラッキング防止
    "enhanced_tracking_protection": (True, _coerce_bool(True)),
    "mouse_gestures_enabled": (True, _coerce_bool(True)),
    "mouse_gesture_bindings": (None, sanitize_mouse_gesture_bindings),
    "user_agent_mode": ("default", normalize_user_agent_mode),
    "user_agent_custom": ("", sanitize_custom_user_agent),
    "auto_check_updates": (True, _coerce_bool(True)),
    "update_repo": (DEFAULT_UPDATE_REPO, _coerce_str(DEFAULT_UPDATE_REPO)),
    "update_check_interval_hours": (
        DEFAULT_UPDATE_CHECK_INTERVAL_HOURS,
        _coerce_int(DEFAULT_UPDATE_CHECK_INTERVAL_HOURS, 1, None),
    ),
    "last_update_check_ts": (0.0, _coerce_float(0.0, 0.0, None)),
    "updater_path": ("", _coerce_str("")),
    "download_auto_sort_enabled": (False, _coerce_bool(False)),
    "split_view_orientation": (
        "vertical",
        _coerce_str("vertical", allowed={"vertical", "horizontal"}),
    ),
    "onboarding_completed": (False, _coerce_bool(False)),
    "last_workspace_name": ("", _coerce_str("")),
    # 構造が複雑なものは passthrough にして MainWindow 側で従来どおり精査する
    "tool_feature_flags": (None, _coerce_passthrough_dict({})),
    "download_auto_sort_rules": ({}, _coerce_passthrough_dict({})),
    "site_preferences": ({}, _coerce_passthrough_dict({})),
    "site_automation_rules": ({}, _coerce_passthrough_dict({})),
    "home_card_visibility": (None, _coerce_passthrough_dict({})),
    "home_pinned_links": ([], lambda v: v if isinstance(v, list) else []),
    "stock_favorites": (None, lambda v: v if isinstance(v, list) else []),
    "tab_group_collapsed": ({}, _coerce_passthrough_dict({})),
}


def _schema_default(key):
    spec = SETTINGS_SCHEMA.get(key)
    if not spec:
        return None
    default = spec[0]
    # None を「動的デフォルト」のマーカーに使っているキーを解決する
    if default is None:
        if key == "startup_splash_custom":
            return default_startup_splash_custom()
        if key == "mouse_gesture_bindings":
            return [dict(item) for item in DEFAULT_MOUSE_GESTURE_BINDINGS]
        if key == "tool_feature_flags":
            return DEFAULT_TOOL_FEATURE_FLAGS.copy()
        if key == "home_card_visibility":
            return DEFAULT_HOME_CARD_VISIBILITY.copy()
        if key == "stock_favorites":
            return list(DEFAULT_STOCK_SYMBOLS[:6])
    return default


def apply_settings_schema(raw):
    """生の設定 dict を検証し、(復旧済み設定, 壊れていたキー一覧) を返す。

    壊れているキーだけをデフォルトに戻し、他は保持する。これにより
    1 つのキーの破損で全設定がデフォルトに落ちる事故を防ぐ。
    """
    result = {}
    broken = []
    if not isinstance(raw, dict):
        raw = {}
    for key, spec in SETTINGS_SCHEMA.items():
        _default, coerce = spec
        if key in raw:
            try:
                result[key] = coerce(raw[key])
            except Exception:
                result[key] = _schema_default(key)
                broken.append(key)
        else:
            result[key] = _schema_default(key)
    # スキーマ外のキー(将来用・拡張用)はそのまま温存する
    for key, value in raw.items():
        if key not in SETTINGS_SCHEMA:
            result[key] = value
    return result, broken


__all__ = [
    'DEFAULT_URL',
    'DEFAULT_STOCK_SYMBOLS',
    'APP_VERSION',
    'DEFAULT_UPDATE_REPO',
    'DEFAULT_UPDATE_CHECK_INTERVAL_HOURS',
    'DEFAULT_UPDATER_CANDIDATES',
    'MAX_HISTORY_ENTRIES',
    'MAX_SESSION_RESTORE_TABS',
    'BUILTIN_TRACKER_DOMAINS',
    'DEFAULT_TOOL_FEATURE_FLAGS',
    'DEFAULT_HOME_CARD_VISIBILITY',
    'MOUSE_GESTURE_ACTIONS',
    'DEFAULT_MOUSE_GESTURE_BINDINGS',
    'SUPPORTED_LANGUAGES',
    'TRANSLATE_TARGET_LANGUAGES',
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
    'SETTINGS_SCHEMA',
    'apply_settings_schema',
]
