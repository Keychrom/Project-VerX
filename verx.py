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


def _apply_fresh_storage_policy_once():
    # New policy:
    # - do not migrate from JSON
    # - remove legacy JSON
    # - reset DB once so user can configure from scratch
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
    except Exception:
        return
    marker_exists = os.path.exists(FRESH_START_MARKER_FILE)
    for path in LEGACY_JSON_FILES:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass
    # Also remove legacy JSON that may exist in current/app script directories.
    app_dir = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
    legacy_dirs = [os.getcwd(), app_dir]
    legacy_names = (
        "settings.json",
        "bookmarks.json",
        "history.json",
        "session.json",
        "session_state.json",
        "notes.json",
        "snapshots.json",
        "workspaces.json",
        "reading_list.json",
        "benchmark_history.json",
    )
    for folder in legacy_dirs:
        for name in legacy_names:
            try:
                p = os.path.join(folder, name)
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass
    if marker_exists:
        return
    # If DB already exists, keep it to avoid accidental reset loops.
    if os.path.exists(APP_DB_FILE):
        try:
            with open(FRESH_START_MARKER_FILE, "w", encoding="utf-8") as f:
                f.write(datetime.now().isoformat())
        except Exception:
            pass
        return
    try:
        if os.path.exists(APP_DB_FILE):
            os.remove(APP_DB_FILE)
    except Exception:
        pass
    try:
        with open(FRESH_START_MARKER_FILE, "w", encoding="utf-8") as f:
            f.write(datetime.now().isoformat())
    except Exception:
        pass


_ensure_data_paths_and_migrate()
_apply_fresh_storage_policy_once()


class VerxDataStore:
    def __init__(self, db_path):
        self.db_path = db_path
        self.available = False
        try:
            self._ensure_db()
            self.available = True
        except Exception as e:
            print(f"DB初期化失敗: {e}")

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=5)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA temp_store=MEMORY")
        return conn

    def _ensure_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kv_store (
                    key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def has_key(self, key):
        if not self.available:
            return False
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT 1 FROM kv_store WHERE key = ?", (str(key),)).fetchone()
                return bool(row)
        except Exception:
            return False

    def load(self, key, default=None):
        if not self.available:
            return copy.deepcopy(default)
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT payload FROM kv_store WHERE key = ?", (str(key),)).fetchone()
            if not row:
                return copy.deepcopy(default)
            return json.loads(row[0])
        except Exception:
            return copy.deepcopy(default)

    def save(self, key, payload):
        if not self.available:
            return False
        try:
            text = json.dumps(payload, ensure_ascii=False)
            now = datetime.now().isoformat()
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO kv_store(key, payload, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        payload = excluded.payload,
                        updated_at = excluded.updated_at
                    """,
                    (str(key), text, now),
                )
            return True
        except Exception as e:
            print(f"DB保存失敗({key}): {e}")
            return False

    def set_meta(self, key, value):
        if not self.available:
            return False
        try:
            now = datetime.now().isoformat()
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO meta(key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at
                    """,
                    (str(key), str(value), now),
                )
            return True
        except Exception:
            return False

    def get_meta(self, key, default=""):
        if not self.available:
            return default
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT value FROM meta WHERE key = ?", (str(key),)).fetchone()
            if not row:
                return default
            return row[0]
        except Exception:
            return default

    def list_profile_names(self):
        if not self.available:
            return []
        names = set()
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT key FROM kv_store WHERE key LIKE 'profile:%:%'"
                ).fetchall()
            for row in rows:
                key = str(row[0] if row else "")
                if not key.startswith("profile:"):
                    continue
                parts = key.split(":", 2)
                if len(parts) < 3:
                    continue
                names.add(sanitize_profile_name(parts[1]))
        except Exception:
            return []
        return sorted(names)


DATA_STORE = VerxDataStore(APP_DB_FILE)
LEGACY_JSON_DATASETS = {
    DATA_KEY_SETTINGS: SETTINGS_FILE,
    DATA_KEY_BOOKMARKS: BOOKMARKS_FILE,
    DATA_KEY_HISTORY: HISTORY_FILE,
    DATA_KEY_SESSION_URLS: SESSION_FILE,
    DATA_KEY_SESSION_STATE: SESSION_STATE_FILE,
    DATA_KEY_NOTES: NOTES_FILE,
    DATA_KEY_SNAPSHOTS: SNAPSHOTS_FILE,
    DATA_KEY_WORKSPACES: WORKSPACES_FILE,
    DATA_KEY_READING_LIST: READING_LIST_FILE,
    DATA_KEY_BENCHMARK_HISTORY: BENCHMARK_HISTORY_FILE,
}


def load_profile_names():
    names = {DEFAULT_PROFILE_NAME}
    try:
        raw = DATA_STORE.get_meta(PROFILE_META_KEY_NAMES, "[]")
        parsed = json.loads(raw) if raw else []
        if isinstance(parsed, list):
            for item in parsed:
                names.add(sanitize_profile_name(item))
    except Exception:
        pass
    try:
        for name in DATA_STORE.list_profile_names():
            names.add(sanitize_profile_name(name))
    except Exception:
        pass
    cleaned = sorted(x for x in names if x)
    return cleaned or [DEFAULT_PROFILE_NAME]


def save_profile_names(names):
    clean = sorted({sanitize_profile_name(x) for x in (names or []) if str(x or "").strip()})
    if DEFAULT_PROFILE_NAME not in clean:
        clean.insert(0, DEFAULT_PROFILE_NAME)
    try:
        DATA_STORE.set_meta(PROFILE_META_KEY_NAMES, json.dumps(clean, ensure_ascii=False))
    except Exception:
        pass
    return clean


def load_active_profile_name():
    names = load_profile_names()
    current = DEFAULT_PROFILE_NAME
    try:
        current = sanitize_profile_name(DATA_STORE.get_meta(PROFILE_META_KEY_ACTIVE, DEFAULT_PROFILE_NAME))
    except Exception:
        current = DEFAULT_PROFILE_NAME
    if current not in names:
        current = DEFAULT_PROFILE_NAME
    return current


def set_active_profile_name(name):
    global CURRENT_PROFILE_NAME
    active = sanitize_profile_name(name)
    CURRENT_PROFILE_NAME = active
    try:
        DATA_STORE.set_meta(PROFILE_META_KEY_ACTIVE, active)
    except Exception:
        pass
    return active


def _deepcopy_default(default):
    return copy.deepcopy(default)


def _read_json_file(path, default=None):
    # Legacy JSON may be saved with locale encoding (e.g. cp932 on Windows).
    for enc in ("utf-8", "utf-8-sig", "cp932"):
        try:
            with open(path, "r", encoding=enc) as f:
                return json.load(f)
        except Exception:
            continue
    return _deepcopy_default(default)


def _write_json_file(path, payload):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
        return True
    except Exception:
        return False


def _data_load(key, default=None, legacy_path=None):
    if DATA_STORE.available:
        scoped_key = _profile_data_key(key)
        data = DATA_STORE.load(scoped_key, default=None)
        # Backward compatibility: old global keys are treated as default profile.
        if data is None and sanitize_profile_name(CURRENT_PROFILE_NAME) == DEFAULT_PROFILE_NAME:
            data = DATA_STORE.load(key, default=None)
            if data is not None:
                DATA_STORE.save(scoped_key, data)
        if data is not None:
            # If DB payload type is invalid, allow legacy fallback for recovery.
            if key == DATA_KEY_SETTINGS and not isinstance(data, dict):
                data = None
            if key in (DATA_KEY_BOOKMARKS, DATA_KEY_HISTORY, DATA_KEY_SESSION_URLS, DATA_KEY_READING_LIST, DATA_KEY_BENCHMARK_HISTORY) and not isinstance(data, list):
                data = None
            if key in (DATA_KEY_SESSION_STATE, DATA_KEY_NOTES, DATA_KEY_WORKSPACES) and not isinstance(data, dict):
                data = None
            if key == DATA_KEY_SNAPSHOTS and not isinstance(data, list):
                data = None
        if data is not None:
            return data
    return _deepcopy_default(default)


def _data_save(key, payload, legacy_path=None):
    if DATA_STORE.available:
        scoped_key = _profile_data_key(key)
        return DATA_STORE.save(scoped_key, payload)
    return False


def _payload_is_valid_for_key(key, payload):
    if key == DATA_KEY_SETTINGS:
        return isinstance(payload, dict)
    if key in (DATA_KEY_BOOKMARKS, DATA_KEY_HISTORY, DATA_KEY_SESSION_URLS, DATA_KEY_SNAPSHOTS, DATA_KEY_READING_LIST, DATA_KEY_BENCHMARK_HISTORY):
        return isinstance(payload, list)
    if key in (DATA_KEY_SESSION_STATE, DATA_KEY_NOTES, DATA_KEY_WORKSPACES):
        return isinstance(payload, dict)
    return payload is not None


def _payload_is_effectively_empty(payload):
    if payload is None:
        return True
    if isinstance(payload, (list, tuple, set, dict, str)):
        return len(payload) == 0
    return False


def migrate_legacy_json_to_db(force=False):
    _ = force
    return {"migrated": 0, "skipped": len(LEGACY_JSON_DATASETS), "migrated_keys": [], "skipped_keys": list(LEGACY_JSON_DATASETS.keys())}


LAST_JSON_DB_MIGRATION_SUMMARY = migrate_legacy_json_to_db(force=False)
CURRENT_PROFILE_NAME = load_active_profile_name()

DEFAULT_URL = "https://www.google.com"
DEFAULT_STOCK_SYMBOLS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B"]
APP_VERSION = "5.0.0"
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

I18N = {
    "ja": {
        "settings_title": "設定",
        "tab_general": "一般",
        "tab_appearance": "表示",
        "tab_adblock": "広告ブロック",
        "tab_privacy": "プライバシー",
        "tab_tools": "ツール",
        "tab_about": "VERXについて",
        "label_new_tab_url": "新規タブURL:",
        "label_search_engine": "検索エンジン:",
        "label_language": "表示言語:",
        "label_language_note": "※言語変更は再起動後に完全反映されます。",
        "label_restore_session": "起動時に前回セッションを復元する",
        "label_show_status": "ステータスバーを表示する",
        "label_theme_group": "テーマ",
        "label_dark_mode": "ダークモード",
        "label_light_mode": "ライトモード",
        "btn_pick_accent": "アクセントカラーを選択",
        "label_accent_note": "※アクセントカラーの変更は再起動後に完全反映されます。",
        "label_font_group": "フォントサイズ",
        "label_ui_font_size": "UIフォントサイズ:",
        "label_tab_group": "タブ設定",
        "label_tab_width": "タブ最大幅:",
        "label_tab_position": "タブバー位置:",
        "tab_pos_top": "上",
        "tab_pos_left": "左",
        "tab_pos_right": "右",
        "tab_pos_bottom": "下",
        "msg_cookie_deleted_title": "Cookie削除",
        "msg_cookie_deleted_body": "すべてのCookieを削除しました。",
        "dialog_pick_accent": "アクセントカラーを選択",
        "onb_title": "VERXへようこそ",
        "onb_headline": "VERXにようこそ！",
        "onb_subtitle": "初回設定をガイドします。下の「次へ」「戻る」で進んでください。",
        "onb_btn_later": "後で",
        "onb_btn_back": "戻る",
        "onb_btn_next": "次へ",
        "onb_btn_finish": "完了",
        "onb_intro": "このウィザードで、よく使う設定をまとめて決められます。",
        "onb_done": "これで初期設定は完了です。",
        "onb_done_sub": "「完了」を押すと設定が保存されます。後からでも設定画面で変更できます。",
        "msg_onboarding_done": "初期設定が完了しました",
        "url_placeholder": "URLまたは検索語を入力して Enter",
    },
    "en": {
        "settings_title": "Settings",
        "tab_general": "General",
        "tab_appearance": "Appearance",
        "tab_adblock": "Ad Block",
        "tab_privacy": "Privacy",
        "tab_tools": "Tools",
        "tab_about": "About VERX",
        "label_new_tab_url": "New Tab URL:",
        "label_search_engine": "Search Engine:",
        "label_language": "Language:",
        "label_language_note": "*Language changes are fully applied after restart.",
        "label_restore_session": "Restore previous session on startup",
        "label_show_status": "Show status bar",
        "label_theme_group": "Theme",
        "label_dark_mode": "Dark Mode",
        "label_light_mode": "Light Mode",
        "btn_pick_accent": "Choose Accent Color",
        "label_accent_note": "*Accent color changes are fully applied after restart.",
        "label_font_group": "Font Size",
        "label_ui_font_size": "UI Font Size:",
        "label_tab_group": "Tab Settings",
        "label_tab_width": "Max Tab Width:",
        "label_tab_position": "Tab Bar Position:",
        "tab_pos_top": "Top",
        "tab_pos_left": "Left",
        "tab_pos_right": "Right",
        "tab_pos_bottom": "Bottom",
        "msg_cookie_deleted_title": "Cookies Cleared",
        "msg_cookie_deleted_body": "All cookies have been deleted.",
        "dialog_pick_accent": "Choose Accent Color",
        "onb_title": "Welcome to VERX",
        "onb_headline": "Welcome to VERX!",
        "onb_subtitle": "This wizard guides your first-time setup. Use Next/Back to continue.",
        "onb_btn_later": "Later",
        "onb_btn_back": "Back",
        "onb_btn_next": "Next",
        "onb_btn_finish": "Finish",
        "onb_intro": "Use this wizard to configure the most important settings quickly.",
        "onb_done": "Initial setup is complete.",
        "onb_done_sub": "Press Finish to save. You can change these settings later anytime.",
        "msg_onboarding_done": "Initial setup completed",
        "url_placeholder": "Type URL or search term and press Enter",
    },
}

def i18n_text(lang, key, default_text=""):
    lang_key = lang if lang in SUPPORTED_LANGUAGES else "ja"
    if key in I18N.get(lang_key, {}):
        return I18N[lang_key][key]
    if key in I18N.get("ja", {}):
        return I18N["ja"][key]
    return default_text

UI_TEXT_PAIRS = [
    ("設定", "Settings"),
    ("一般", "General"),
    ("表示", "Appearance"),
    ("広告ブロック", "Ad Block"),
    ("プライバシー", "Privacy"),
    ("ツール", "Tools"),
    ("VERXについて", "About VERX"),
    ("新規タブURL:", "New Tab URL:"),
    ("検索エンジン:", "Search Engine:"),
    ("表示言語:", "Language:"),
    ("起動時に前回セッションを復元する", "Restore previous session on startup"),
    ("ステータスバーを表示する", "Show status bar"),
    ("テーマ", "Theme"),
    ("ダークモード", "Dark Mode"),
    ("ライトモード", "Light Mode"),
    ("アクセントカラーを選択", "Choose Accent Color"),
    ("フォントサイズ", "Font Size"),
    ("UIフォントサイズ:", "UI Font Size:"),
    ("タブ設定", "Tab Settings"),
    ("タブ最大幅:", "Max Tab Width:"),
    ("タブバー位置:", "Tab Bar Position:"),
    ("上", "Top"),
    ("左", "Left"),
    ("右", "Right"),
    ("下", "Bottom"),
    ("ブロックリストURL（1行に1つ）", "Blocklist URLs (one per line)"),
    ("広告ブロッカーを有効化", "Enable ad blocker"),
    ("閲覧データの削除", "Clear browsing data"),
    ("Cookieを削除", "Delete cookies"),
    ("Tools Hubを有効化", "Enable Tools Hub"),
    ("タブマネージャーを有効化", "Enable Tab Manager"),
    ("リーダーモードを有効化", "Enable Reader Mode"),
    ("スナップショットを有効化", "Enable Snapshots"),
    ("ワークスペース機能を有効化", "Enable Workspace Tools"),
    ("開発者ツールを有効化", "Enable Developer Tools"),
    ("翻訳機能を有効化", "Enable Translation"),
    ("URLコマンドを有効化（:command）", "Enable URL Commands (:command)"),
    ("VERXへようこそ", "Welcome to VERX"),
    ("VERXにようこそ！", "Welcome to VERX!"),
    ("後で", "Later"),
    ("戻る", "Back"),
    ("次へ", "Next"),
    ("完了", "Finish"),
    ("履歴", "History"),
    ("履歴を検索...", "Search history..."),
    ("タイトル", "Title"),
    ("日時", "Date/Time"),
    ("新しいタブ", "New Tab"),
    ("ホーム", "Home"),
    ("ブックマーク", "Bookmarks"),
    ("ワークスペース", "Workspace"),
    ("ワークスペース一覧", "Workspaces"),
    ("ページ翻訳", "Translate Page"),
    ("スクリーンショット", "Screenshot"),
    ("ページソース表示", "View Page Source"),
    ("タブを閉じる", "Close Tab"),
    ("他のタブを閉じる", "Close Other Tabs"),
    ("右側のタブを閉じる", "Close Tabs to the Right"),
    ("プライベートタブで開く", "Open in Private Tab"),
    ("ダッシュボード", "Dashboard"),
    ("ダウンロード", "Downloads"),
    ("URLまたは検索語を入力して Enter", "Type URL or search term and press Enter"),
    ("ページ内検索...", "Find in Page..."),
    ("開発者ツール", "Developer Tools"),
    ("ページURLをコピー", "Copy Page URL"),
    ("タイトル + URLをコピー", "Copy Title + URL"),
    ("HTMLとして保存", "Save as HTML"),
    ("PDFとして保存", "Save as PDF"),
    ("リーダーモード切替", "Toggle Reader Mode"),
    ("Markdownリンクをコピー", "Copy Markdown Link"),
    ("ページスナップショット保存", "Save Page Snapshot"),
    ("スナップショット管理を開く", "Open Snapshot Manager"),
    ("拡大", "Zoom In"),
    ("縮小", "Zoom Out"),
    ("ズームをリセット", "Reset Zoom"),
    ("自動更新タイマー...", "Auto-refresh Timer..."),
    ("タブをピン留め/解除", "Pin/Unpin Tab"),
    ("全タブを再読み込み", "Reload All Tabs"),
    ("全タブをミュート", "Mute All Tabs"),
    ("全タブのミュート解除", "Unmute All Tabs"),
    ("URLコマンドヘルプ", "URL Command Help"),
    ("全画面表示", "Fullscreen"),
    ("キーボードショートカット", "Keyboard Shortcuts"),
    ("タブマネージャー", "Tab Manager"),
    ("サイドパネル切替", "Toggle Side Panel"),
    ("新しいプライベートタブ", "New Private Tab"),
    ("ダウンロードパネル切替", "Toggle Downloads Panel"),
    ("ナビゲーション", "Navigation"),
    ("戻る (Alt+Left)", "Back (Alt+Left)"),
    ("進む (Alt+Right)", "Forward (Alt+Right)"),
    ("再読み込み (F5)", "Reload (F5)"),
    ("新しいタブ (Ctrl+T)", "New Tab (Ctrl+T)"),
    ("新しいプライベートタブ (Ctrl+Shift+N)", "New Private Tab (Ctrl+Shift+N)"),
    ("このページをブックマーク (Ctrl+D)", "Bookmark This Page (Ctrl+D)"),
    ("Tools Hubを開く (Ctrl+Shift+Y)", "Open Tools Hub (Ctrl+Shift+Y)"),
    ("ダッシュボードを開く (Ctrl+Shift+E)", "Open Dashboard (Ctrl+Shift+E)"),
    ("ワークスペース管理 (Ctrl+Alt+W)", "Workspace Manager (Ctrl+Alt+W)"),
    ("クイックメモ", "Quick Notes"),
    ("保存", "Save"),
    ("ここにメモを書いてください...", "Write your notes here..."),
    ("ダウンロードはまだありません。", "No downloads yet."),
    ("すべてクリア", "Clear All"),
    ("開始", "Start"),
    ("一時停止", "Pause"),
    ("リセット", "Reset"),
    ("計算機", "Calculator"),
    ("計算", "Calculate"),
    ("クリア", "Clear"),
    ("結果: -", "Result: -"),
    ("パスワード生成", "Password Generator"),
    ("記号を含める", "Include Symbols"),
    ("生成", "Generate"),
    ("パスワードをコピー", "Copy Password"),
    ("テキストツール", "Text Tools"),
    ("テキストを入力...", "Enter text..."),
    ("Base64 エンコード", "Base64 Encode"),
    ("Base64 デコード", "Base64 Decode"),
    ("URL エンコード", "URL Encode"),
    ("URL デコード", "URL Decode"),
    ("結果...", "Result..."),
    ("結果をコピー", "Copy Result"),
    ("JSON 整形", "JSON Formatter"),
    ("整形", "Format"),
    ("圧縮", "Compact"),
    ("検証", "Validate"),
    ("ハッシュ生成", "Hash Generator"),
    ("ハッシュ化する文字列...", "Text to hash..."),
    ("ハッシュを生成", "Generate Hash"),
    ("単位変換", "Unit Converter"),
    ("値", "Value"),
    ("変換", "Convert"),
    ("入れ替え", "Swap"),
    ("タイムスタンプ変換", "Timestamp Converter"),
    ("UNIXタイムスタンプ", "UNIX timestamp"),
    ("UNIX -> 日時", "UNIX -> DateTime"),
    ("日時 -> UNIX", "DateTime -> UNIX"),
    ("ワークスペース機能", "Workspace Feature"),
    ("ワークスペース機能は設定で無効化されています", "Workspace feature is disabled in settings"),
    ("ワークスペース保存", "Save Workspace"),
    ("保存対象の通常タブがありません。", "No regular tabs available to save."),
    ("ワークスペース名:", "Workspace name:"),
    ("開く: ", "Open: "),
    ("追加で開く: ", "Open additionally: "),
    ("履歴をすべて表示", "Show All History"),
    ("履歴を削除", "Clear History"),
    ("削除", "Delete"),
    ("ピン留めを解除", "Unpin"),
    ("ピン留めする", "Pin"),
    ("ミュート解除", "Unmute"),
    ("ミュート", "Mute"),
    ("タブURLをコピー", "Copy Tab URL"),
    ("タブのタイトル + URLをコピー", "Copy Tab Title + URL"),
    ("タブをHTML保存", "Save Tab as HTML"),
    ("タブをPDF保存", "Save Tab as PDF"),
    ("タブを複製", "Duplicate Tab"),
    ("ブックマーク済み", "Already Bookmarked"),
    ("このページは既にブックマークされています。", "This page is already bookmarked."),
    ("ブックマーク追加: ", "Bookmark added: "),
    ("履歴削除", "Clear History"),
    ("閲覧履歴をすべて削除しますか？", "Delete all browsing history?"),
    ("翻訳中...", "Translating..."),
    ("ページURLをコピーしました", "Page URL copied"),
    ("タイトル + URLをコピーしました", "Title + URL copied"),
    ("HTML保存: ", "Saved HTML: "),
    ("保存エラー", "Save Error"),
    ("HTMLの保存に失敗しました:", "Failed to save HTML:"),
    ("PDF出力開始: ", "PDF export started: "),
    ("個のタブを再読み込みしました", "tabs reloaded"),
    ("個のタブをミュートしました", "tabs muted"),
    ("個のタブのミュートを解除しました", "tabs unmuted"),
    ("計算エラー: ", "Calculation error: "),
    ("計算: ", "Calc: "),
    ("読み込み中...", "Loading..."),
    ("安全な接続 (HTTPS)", "Secure connection (HTTPS)"),
    ("安全ではない接続 (HTTP)", "Insecure connection (HTTP)"),
    ("ページソース", "Page Source"),
    ("スクリーンショット保存", "Save Screenshot"),
    ("スクリーンショット保存: ", "Screenshot saved: "),
    ("スクリーンショットの保存に失敗しました:", "Failed to save screenshot:"),
    ("エラー", "Error"),
    ("クイックリンク", "Quick Links"),
    ("クイックアクション", "Quick Actions"),
    ("ホームをカスタマイズ", "Customize Home"),
    ("このサイト設定を保存", "Save Site Settings"),
    ("このサイト設定を削除", "Clear Site Settings"),
    ("このサイトの通知を許可", "Allow Notifications for This Site"),
    ("このサイトの通知をブロック", "Block Notifications for This Site"),
    ("セッション復元", "Session Restore"),
    ("前回の終了が異常だったため、タブを復元しました。", "Previous shutdown was unexpected. Tabs were restored."),
    ("サイト別設定を保存しました: ", "Saved site settings: "),
    ("サイト別設定を削除しました: ", "Cleared site settings: "),
    ("通知設定を保存しました: ", "Saved notification setting: "),
    ("VerXホーム表示を更新しました", "Updated VerX Home layout"),
    ("ホームカード表示", "Home Card Visibility"),
    ("クイックリンク固定 (1行: 名前|URL)", "Pinned Quick Links (one per line: Name|URL)"),
    ("ホームカスタマイズ", "Customize Home"),
    ("検索結果", "Search Results"),
    ("検索一致なし", "No matching results"),
    ("検索結果を開く", "Open Search Result"),
    ("PCベンチマーク", "PC Benchmark"),
    ("PCベンチマーク (Ctrl+Alt+B)", "PC Benchmark (Ctrl+Alt+B)"),
    ("コマンドパレット", "Command Palette"),
    ("コマンドパレット (Ctrl+K)", "Command Palette (Ctrl+K)"),
    ("リーディングリスト", "Reading List"),
    ("リーディングリストを開く (Ctrl+Alt+L)", "Open Reading List (Ctrl+Alt+L)"),
    ("現在ページをリーディングリストへ追加", "Add Current Page to Reading List"),
    ("ダウンロード自動仕分け設定", "Download Auto-sort Settings"),
    ("最近のブックマーク", "Recent Bookmarks"),
    ("最近の履歴", "Recent History"),
    ("統合ホーム + ダッシュボード（ローカル検索対応）", "Unified Home + Dashboard with local search."),
    ("カード、リンク、ブックマーク、履歴を検索...", "Search cards, links, bookmarks, history..."),
    ("Web検索", "Web Search"),
    ("開いているタブ", "Open Tabs"),
    ("通常タブ", "Regular Tabs"),
    ("履歴件数", "History Items"),
    ("スナップショット", "Snapshots"),
    ("タブ", "tabs"),
    ("無題", "Untitled"),
    ("ブックマーク・履歴・ワークスペースへのクイックアクセス。", "Quick access to bookmarks, history, and workspaces."),
    ("VERXは、PythonとQtフレームワーク（PySide6）で構築された、多機能なウェブブラウザです。シークレットブラウジング、ダウンロードマネージャー、クイックメモ、テーマ切り替えなど多数の機能を搭載しています。", "VERX is a multi-feature web browser built with Python and Qt (PySide6). It includes private browsing, a download manager, quick notes, theme switching, and many more features."),
    ("🏠 <b>VerXホーム統合</b> - ダッシュボードを統合し、ローカル検索を強化<br>", "🏠 <b>Unified VerX Home</b> - Merged dashboard and enhanced local search<br>"),
    ("🔁 <b>セッション復元強化</b> - 異常終了後の復元と定期自動保存に対応<br>", "🔁 <b>Enhanced Session Restore</b> - Crash recovery and periodic auto-save<br>"),
    ("🌍 <b>サイト別設定</b> - JavaScript・ズーム・ミュート・通知をサイトごとに保存<br>", "🌍 <b>Per-site Settings</b> - Save JavaScript, zoom, mute, and notifications per site<br>"),
    ("🎛️ <b>ホームカスタマイズ</b> - カード表示切替とクイックリンク固定に対応<br>", "🎛️ <b>Home Customization</b> - Toggle cards and pin quick links<br>"),
    ("🔎 <b>横断検索結果</b> - 履歴・ブックマーク・リンクを一括検索<br>", "🔎 <b>Cross-source Search</b> - Search history, bookmarks, and links together<br>"),
    ("📐 <b>タブバー位置変更</b> - 上/左/右/下から選択可能<br>", "📐 <b>Tab Bar Position</b> - Choose top/left/right/bottom<br>"),
    ("🎨 <b>アクセントカラー設定</b> - 好みの色に変更可能（再起動で完全反映）<br>", "🎨 <b>Accent Color</b> - Customize color (fully applied after restart)<br>"),
    ("🧰 <b>ツール機能の個別ON/OFF</b> - 設定で各ツールを無効化可能<br>", "🧰 <b>Per-tool Enable/Disable</b> - Disable individual tools in settings<br>"),
    ("🌐 <b>i18n強化</b> - 日本語/英語の表示を広範囲で統一<br>", "🌐 <b>Improved i18n</b> - More consistent Japanese/English localization<br>"),
    ("🧭 <b>初回セットアップウィザード</b> - Next/Back形式で初期設定を案内<br>", "🧭 <b>First-run Setup Wizard</b> - Guided initial setup with Next/Back flow<br>"),
    ("技術情報", "Technical Information"),
    ("v0.9.4の新機能", "New in v0.9.4"),
    ("最新の新機能", "Latest Features"),
    ("クレジットとライセンス", "Credits and License"),
    ("キーボードショートカット", "Keyboard Shortcuts"),
    ("操作", "Action"),
    ("ショートカット", "Shortcut"),
    ("閉じたタブを復元", "Reopen Closed Tab"),
    ("次のタブ", "Next Tab"),
    ("前のタブ", "Previous Tab"),
    ("ページ再読み込み", "Reload Page"),
    ("キャッシュ無視で再読み込み", "Hard Reload"),
    ("URLバーへ移動", "Focus URL Bar"),
    ("ページ内検索", "Find in Page"),
    ("全画面表示", "Fullscreen"),
    ("このページをブックマーク", "Bookmark This Page"),
    ("履歴を表示", "Show History"),
    ("現在タブをワークスペース保存", "Save Current Tabs as Workspace"),
    ("自動更新タイマー", "Auto-refresh Timer"),
    ("更新間隔:", "Interval:"),
    (" 秒", " sec"),
    ("無効 (0)", "Disabled (0)"),
    ("0 にすると自動更新は無効になります。", "Set to 0 to disable auto-refresh."),
    ("ダウンロード", "Downloads"),
    ("アプリランチャー", "App Launcher"),
    ("ポモドーロタイマー", "Pomodoro Timer"),
    ("例: (12 + 8) * 3 / 2", "e.g. (12 + 8) * 3 / 2"),
    ("長さ: ", "Length: "),
    ("JSONテキストをここに貼り付け...", "Paste JSON text here..."),
    ("UUID / トークン生成", "UUID / Token Generator"),
    ("UUID4 を生成", "Generate UUID4"),
    ("トークン長: ", "Token Length: "),
    ("トークンを生成", "Generate Token"),
    ("ID/トークンをコピー", "Copy ID/Token"),
    ("アプリ", "App"),
    ("ポモドーロ終了", "Pomodoro finished"),
    ("無効な式です", "Invalid expression"),
    ("デコードエラー: ", "Decode error: "),
    ("JSONを整形しました。", "JSON formatted."),
    ("JSONエラー: ", "JSON error: "),
    ("JSONを圧縮しました。", "JSON compacted."),
    ("JSONテキストがありません。", "No JSON text."),
    ("JSONは有効です。", "JSON is valid."),
    ("結果: 値を入力してください", "Result: Please enter a value"),
    ("結果: 数値が不正です", "Result: Invalid number"),
    ("結果: UNIXタイムスタンプを入力してください", "Result: Please enter UNIX timestamp"),
    ("結果: 日時を入力してください", "Result: Please enter date/time"),
    ("結果: 日時形式が不正です", "Result: Invalid datetime format"),
    ("タブマネージャー", "Tab Manager"),
    ("切り替え", "Switch"),
    ("更新", "Refresh"),
    ("複製", "Duplicate"),
    ("ピン留め/解除", "Pin/Unpin"),
    ("ページスナップショット", "Page Snapshots"),
    ("開く", "Open"),
    ("すべて削除", "Delete All"),
    ("スナップショット", "Snapshot"),
    ("スナップショット削除", "Delete Snapshots"),
    ("保存済みスナップショットをすべて削除しますか？", "Delete all saved snapshots?"),
    ("ワークスペース管理", "Workspace Manager"),
    ("開く（置き換え）", "Open (Replace)"),
    ("開く（追加）", "Open (Append)"),
    ("現在を名前付き保存...", "Save Current as Named..."),
    ("名前変更", "Rename"),
    ("ワークスペース名変更", "Rename Workspace"),
    ("新しい名前:", "New name:"),
    ("重複", "Duplicate"),
    ("そのワークスペース名は既に存在します。", "That workspace name already exists."),
    ("ワークスペース削除", "Delete Workspace"),
    ("を削除しますか？", "to delete?"),
    ("履歴を検索...", "Search history..."),
    ("メモ", "Notes"),
    ("ダッシュボードを開く", "Open Dashboard"),
    ("VerX Homeを開く", "Open VerX Home"),
    ("VerX Homeを開く (Ctrl+Alt+H)", "Open VerX Home (Ctrl+Alt+H)"),
    ("VerXホーム", "VerX Home"),
    ("現在のタブをワークスペース保存", "Save Current Tabs as Workspace"),
    ("ページ出力機能", "Page Export"),
    ("翻訳機能", "Translation"),
    ("一括タブ機能", "Bulk Tab Tools"),
    ("ツールハブ", "Tools Hub"),
    ("リーダーモード", "Reader Mode"),
    ("URLコマンド", "URL Command"),
    ("は設定で無効化されています。", "is disabled in settings."),
]

def _ui_text_map(lang):
    mapping = {}
    for ja_text, en_text in UI_TEXT_PAIRS:
        mapping[ja_text] = en_text if lang == "en" else ja_text
        mapping[en_text] = ja_text if lang == "ja" else en_text
    return mapping

def localize_text_value(text, lang):
    if not isinstance(text, str) or not text:
        return text
    m = _ui_text_map(lang)
    if text in m:
        return m[text]
    out = text
    for src, dst in sorted(m.items(), key=lambda x: len(x[0]), reverse=True):
        if src and src in out:
            out = out.replace(src, dst)
    return out

def localize_widget_tree(widget, lang):
    if widget is None:
        return
    try:
        if hasattr(widget, "windowTitle"):
            title = widget.windowTitle()
            if title:
                widget.setWindowTitle(localize_text_value(title, lang))
    except Exception:
        pass
    try:
        if hasattr(widget, "title") and hasattr(widget, "setTitle"):
            title_text = widget.title()
            if isinstance(title_text, str) and title_text:
                widget.setTitle(localize_text_value(title_text, lang))
    except Exception:
        pass
    try:
        if hasattr(widget, "toolTip"):
            tip = widget.toolTip()
            if tip:
                widget.setToolTip(localize_text_value(tip, lang))
    except Exception:
        pass
    try:
        if hasattr(widget, "text") and hasattr(widget, "setText"):
            txt = widget.text()
            if isinstance(txt, str) and txt:
                widget.setText(localize_text_value(txt, lang))
    except Exception:
        pass
    try:
        if isinstance(widget, QLineEdit):
            ph = widget.placeholderText()
            if ph:
                widget.setPlaceholderText(localize_text_value(ph, lang))
    except Exception:
        pass
    try:
        if isinstance(widget, QTextEdit):
            ph = widget.placeholderText()
            if ph:
                widget.setPlaceholderText(localize_text_value(ph, lang))
    except Exception:
        pass
    try:
        if isinstance(widget, QComboBox):
            for i in range(widget.count()):
                item = widget.itemText(i)
                widget.setItemText(i, localize_text_value(item, lang))
    except Exception:
        pass
    try:
        if isinstance(widget, QTableWidget):
            cols = widget.columnCount()
            for i in range(cols):
                item = widget.horizontalHeaderItem(i)
                if item and item.text():
                    item.setText(localize_text_value(item.text(), lang))
    except Exception:
        pass
    try:
        if isinstance(widget, QTabWidget):
            for i in range(widget.count()):
                widget.setTabText(i, localize_text_value(widget.tabText(i), lang))
    except Exception:
        pass
    try:
        if hasattr(widget, "actions"):
            for action in widget.actions():
                if action and action.text():
                    action.setText(localize_text_value(action.text(), lang))
                if action and action.toolTip():
                    action.setToolTip(localize_text_value(action.toolTip(), lang))
    except Exception:
        pass
    for child in widget.children():
        try:
            if isinstance(child, QWidget) and child is not widget:
                localize_widget_tree(child, lang)
        except Exception:
            pass

_I18N_PATCHED = False
_ORIG_MB_INFORMATION = None
_ORIG_MB_WARNING = None
_ORIG_MB_CRITICAL = None
_ORIG_MB_QUESTION = None
_ORIG_INPUT_GETTEXT = None
_ORIG_FILE_GETSAVE = None
_ORIG_FILE_GETOPEN = None

def current_app_language():
    app = QApplication.instance()
    if app is None:
        return "ja"
    lang = app.property("verx_lang")
    if isinstance(lang, str) and lang in SUPPORTED_LANGUAGES:
        return lang
    return "ja"

def _translate_dialog_text(s):
    if not isinstance(s, str):
        return s
    return localize_text_value(s, current_app_language())

def patch_dialog_i18n():
    global _I18N_PATCHED, _ORIG_MB_INFORMATION, _ORIG_MB_WARNING, _ORIG_MB_CRITICAL, _ORIG_MB_QUESTION
    global _ORIG_INPUT_GETTEXT, _ORIG_FILE_GETSAVE, _ORIG_FILE_GETOPEN
    if _I18N_PATCHED:
        return
    _I18N_PATCHED = True

    _ORIG_MB_INFORMATION = QMessageBox.information
    _ORIG_MB_WARNING = QMessageBox.warning
    _ORIG_MB_CRITICAL = QMessageBox.critical
    _ORIG_MB_QUESTION = QMessageBox.question
    _ORIG_INPUT_GETTEXT = QInputDialog.getText
    _ORIG_FILE_GETSAVE = QFileDialog.getSaveFileName
    _ORIG_FILE_GETOPEN = QFileDialog.getOpenFileName

    def _info(parent, title, text, *args, **kwargs):
        return _ORIG_MB_INFORMATION(parent, _translate_dialog_text(title), _translate_dialog_text(text), *args, **kwargs)

    def _warn(parent, title, text, *args, **kwargs):
        return _ORIG_MB_WARNING(parent, _translate_dialog_text(title), _translate_dialog_text(text), *args, **kwargs)

    def _crit(parent, title, text, *args, **kwargs):
        return _ORIG_MB_CRITICAL(parent, _translate_dialog_text(title), _translate_dialog_text(text), *args, **kwargs)

    def _question(parent, title, text, *args, **kwargs):
        return _ORIG_MB_QUESTION(parent, _translate_dialog_text(title), _translate_dialog_text(text), *args, **kwargs)

    def _gettext(parent, title, label, *args, **kwargs):
        return _ORIG_INPUT_GETTEXT(parent, _translate_dialog_text(title), _translate_dialog_text(label), *args, **kwargs)

    def _getsave(parent=None, caption="", dir="", filter="", *args, **kwargs):
        return _ORIG_FILE_GETSAVE(parent, _translate_dialog_text(caption), dir, _translate_dialog_text(filter), *args, **kwargs)

    def _getopen(parent=None, caption="", dir="", filter="", *args, **kwargs):
        return _ORIG_FILE_GETOPEN(parent, _translate_dialog_text(caption), dir, _translate_dialog_text(filter), *args, **kwargs)

    QMessageBox.information = staticmethod(_info)
    QMessageBox.warning = staticmethod(_warn)
    QMessageBox.critical = staticmethod(_crit)
    QMessageBox.question = staticmethod(_question)
    QInputDialog.getText = staticmethod(_gettext)
    QFileDialog.getSaveFileName = staticmethod(_getsave)
    QFileDialog.getOpenFileName = staticmethod(_getopen)

# ============================================================
# テーマ定義
# ============================================================
DARK_STYLESHEET = """
QWidget {
    background-color: #1c1c1e;
    color: #f0f0f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
    border: none;
}
QMainWindow, QDialog {
    background-color: #1c1c1e;
}
QToolTip {
    background-color: #2c2c2e;
    color: #f0f0f0;
    border: 1px solid #3c3c3e;
    padding: 5px;
    border-radius: 4px;
}
QMenu {
    background-color: #2c2c2e;
    padding: 8px;
    border-radius: 4px;
}
QMenu::item {
    padding: 8px 24px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #af52de;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #3c3c3e;
    margin: 4px 0;
}
QToolBar {
    background-color: #1c1c1e;
    padding: 4px;
}
QToolBar QToolButton {
    background-color: transparent;
    padding: 6px;
    border-radius: 4px;
}
QToolBar QToolButton:hover {
    background-color: #3c3c3e;
}
QToolBar QToolButton:pressed {
    background-color: #4c4c4e;
}
QLineEdit {
    background-color: #2c2c2e;
    padding: 8px;
    border-radius: 4px;
    color: #f0f0f0;
}
QLineEdit:focus {
    background-color: #3c3c3e;
}
QTabWidget::pane {
    border: none;
}
QTabBar::tab {
    background-color: transparent;
    color: #a0a0a0;
    padding: 10px 20px;
    border-bottom: 2px solid transparent;
    min-width: 80px;
    max-width: 200px;
}
QTabBar::tab:selected {
    color: #ffffff;
    border-bottom: 2px solid #af52de;
}
QTabBar::tab:!selected:hover {
    color: #d0d0d0;
}
QTabBar::close-button {
    border: none;
    margin: 2px;
    border-radius: 4px;
}
QTabBar::close-button:hover {
    background-color: #4c4c4e;
}
QPushButton {
    background-color: #af52de;
    color: #ffffff;
    font-weight: bold;
    padding: 8px 24px;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #c772f2;
}
QPushButton:pressed {
    background-color: #9a42c8;
}
QPushButton#danger_btn {
    background-color: #ff453a;
}
QPushButton#danger_btn:hover {
    background-color: #ff6961;
}
QPushButton#secondary_btn {
    background-color: #3c3c3e;
    color: #f0f0f0;
}
QPushButton#secondary_btn:hover {
    background-color: #4c4c4e;
}
QScrollBar {
    background-color: #1c1c1e;
    width: 12px;
    height: 12px;
    margin: 0;
}
QScrollBar::handle {
    background-color: #3c3c3e;
    min-width: 25px;
    min-height: 25px;
    border-radius: 4px;
}
QScrollBar::handle:hover {
    background-color: #4c4c4e;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
}
#FindWidget {
    background-color: #2c2c2e;
    border-radius: 4px;
    padding: 4px;
}
#main_menu_button {
    padding: 6px;
}
QGroupBox {
    border: 1px solid #3c3c3e;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    color: #a0a0a0;
}
QProgressBar {
    background-color: #2c2c2e;
    border-radius: 4px;
    text-align: center;
    color: #f0f0f0;
}
QProgressBar::chunk {
    background-color: #af52de;
    border-radius: 4px;
}
QListWidget {
    background-color: #2c2c2e;
    border-radius: 4px;
    padding: 4px;
}
QListWidget::item {
    padding: 6px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #af52de;
    color: #ffffff;
}
QDockWidget {
    titlebar-close-icon: url(none);
    titlebar-normal-icon: url(none);
}
QDockWidget::title {
    background-color: #2c2c2e;
    padding: 6px;
    font-weight: bold;
}
QStatusBar {
    background-color: #1c1c1e;
    color: #a0a0a0;
    font-size: 9pt;
}
QComboBox {
    background-color: #2c2c2e;
    border-radius: 4px;
    padding: 6px;
    color: #f0f0f0;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #2c2c2e;
    selection-background-color: #af52de;
}
QSpinBox {
    background-color: #2c2c2e;
    border-radius: 4px;
    padding: 6px;
    color: #f0f0f0;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #3c3c3e;
    background-color: #2c2c2e;
}
QCheckBox::indicator:checked {
    background-color: #af52de;
    border: 1px solid #af52de;
}
QSplitter::handle {
    background-color: #3c3c3e;
    width: 2px;
}
#SidePanel {
    background-color: #161618;
    border-left: 1px solid #2c2c2e;
}
#NoteEditor {
    background-color: #2c2c2e;
    border-radius: 4px;
    padding: 8px;
    color: #f0f0f0;
    font-family: monospace;
}
#DownloadItem {
    background-color: #2c2c2e;
    border-radius: 6px;
    padding: 6px;
    margin: 2px;
}
#PrivateTab {
    border-bottom: 2px solid #ff9f0a !important;
}
"""

LIGHT_STYLESHEET = """
QWidget {
    background-color: #f5f5f7;
    color: #1c1c1e;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
    border: none;
}
QMainWindow, QDialog {
    background-color: #f5f5f7;
}
QToolTip {
    background-color: #ffffff;
    color: #1c1c1e;
    border: 1px solid #d1d1d6;
    padding: 5px;
    border-radius: 4px;
}
QMenu {
    background-color: #ffffff;
    padding: 8px;
    border-radius: 4px;
    border: 1px solid #d1d1d6;
}
QMenu::item {
    padding: 8px 24px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #af52de;
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #d1d1d6;
    margin: 4px 0;
}
QToolBar {
    background-color: #f5f5f7;
    padding: 4px;
    border-bottom: 1px solid #d1d1d6;
}
QToolBar QToolButton {
    background-color: transparent;
    padding: 6px;
    border-radius: 4px;
}
QToolBar QToolButton:hover {
    background-color: #e5e5ea;
}
QLineEdit {
    background-color: #ffffff;
    padding: 8px;
    border-radius: 4px;
    color: #1c1c1e;
    border: 1px solid #d1d1d6;
}
QLineEdit:focus {
    border: 1px solid #af52de;
}
QTabBar::tab {
    background-color: transparent;
    color: #6e6e73;
    padding: 10px 20px;
    border-bottom: 2px solid transparent;
    min-width: 80px;
    max-width: 200px;
}
QTabBar::tab:selected {
    color: #1c1c1e;
    border-bottom: 2px solid #af52de;
}
QPushButton {
    background-color: #af52de;
    color: #ffffff;
    font-weight: bold;
    padding: 8px 24px;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #c772f2;
}
QPushButton#secondary_btn {
    background-color: #e5e5ea;
    color: #1c1c1e;
}
QScrollBar {
    background-color: #f5f5f7;
    width: 12px;
    height: 12px;
}
QScrollBar::handle {
    background-color: #c7c7cc;
    min-height: 25px;
    border-radius: 4px;
}
QGroupBox {
    border: 1px solid #d1d1d6;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    color: #6e6e73;
}
QProgressBar {
    background-color: #e5e5ea;
    border-radius: 4px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: #af52de;
    border-radius: 4px;
}
QListWidget {
    background-color: #ffffff;
    border-radius: 4px;
    border: 1px solid #d1d1d6;
    padding: 4px;
}
QListWidget::item:selected {
    background-color: #af52de;
    color: #ffffff;
}
QDockWidget::title {
    background-color: #e5e5ea;
    padding: 6px;
    font-weight: bold;
}
QStatusBar {
    background-color: #f5f5f7;
    color: #6e6e73;
    font-size: 9pt;
    border-top: 1px solid #d1d1d6;
}
QComboBox {
    background-color: #ffffff;
    border-radius: 4px;
    padding: 6px;
    color: #1c1c1e;
    border: 1px solid #d1d1d6;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    selection-background-color: #af52de;
}
QSpinBox {
    background-color: #ffffff;
    border-radius: 4px;
    padding: 6px;
    color: #1c1c1e;
    border: 1px solid #d1d1d6;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #c7c7cc;
    background-color: #ffffff;
}
QCheckBox::indicator:checked {
    background-color: #af52de;
    border: 1px solid #af52de;
}
#SidePanel {
    background-color: #ebebf0;
    border-left: 1px solid #d1d1d6;
}
#NoteEditor {
    background-color: #ffffff;
    border-radius: 4px;
    padding: 8px;
    color: #1c1c1e;
    font-family: monospace;
    border: 1px solid #d1d1d6;
}
#FindWidget {
    background-color: #ffffff;
    border-radius: 4px;
    padding: 4px;
    border: 1px solid #d1d1d6;
}
#DownloadItem {
    background-color: #ffffff;
    border-radius: 6px;
    padding: 6px;
    margin: 2px;
    border: 1px solid #d1d1d6;
}
"""

CURRENT_THEME = "dark"

def _normalize_hex_color(value, fallback="#af52de"):
    c = QColor(value)
    if not c.isValid():
        c = QColor(fallback)
    return c.name()

def _lighter_color(value, factor=130):
    c = QColor(_normalize_hex_color(value))
    return c.lighter(factor).name()

def _darker_color(value, factor=125):
    c = QColor(_normalize_hex_color(value))
    return c.darker(factor).name()

def themed_stylesheet(base_stylesheet, accent_color):
    accent = _normalize_hex_color(accent_color)
    accent_hover = _lighter_color(accent, 120)
    accent_pressed = _darker_color(accent, 120)
    return (
        base_stylesheet
        .replace("#af52de", accent)
        .replace("#c772f2", accent_hover)
        .replace("#9a42c8", accent_pressed)
    )

# ============================================================
# 広告ブロッカー
# ============================================================
class UrlRequestInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, ad_blocker, parent=None):
        super().__init__(parent)
        self.ad_blocker = ad_blocker
        self.send_do_not_track = False

    def set_do_not_track(self, enabled):
        self.send_do_not_track = bool(enabled)

    def interceptRequest(self, info):
        if self.send_do_not_track:
            info.setHttpHeader(b"DNT", b"1")
        if self.ad_blocker.should_block(info):
            info.block(True)

class AdBlocker(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rules = set()
        self.interceptor = UrlRequestInterceptor(self)
        self.manager = QNetworkAccessManager()
        self.manager.finished.connect(self.on_list_downloaded)
        self.blocklist_urls = []
        self.is_enabled = False

    def set_enabled(self, enabled):
        self.is_enabled = enabled
        self.apply_to_profile()

    def set_blocklists(self, urls):
        self.blocklist_urls = urls
        if self.is_enabled:
            self.load_blocklists()

    def set_do_not_track(self, enabled):
        self.interceptor.set_do_not_track(enabled)

    def apply_to_profile(self):
        profile = QWebEngineProfile.defaultProfile()
        if self.is_enabled:
            profile.setUrlRequestInterceptor(self.interceptor)
            self.load_blocklists()
        else:
            profile.setUrlRequestInterceptor(None)
            self.rules.clear()

    def load_blocklists(self):
        self.rules.clear()
        if not self.blocklist_urls:
            return
        for url in self.blocklist_urls:
            self.manager.get(QNetworkRequest(QUrl(url)))

    def on_list_downloaded(self, reply):
        if reply.error() == QNetworkReply.NoError:
            data = reply.readAll().data().decode('utf-8', errors='ignore')
            self.parse_and_add_rules(data)
        reply.deleteLater()

    def parse_and_add_rules(self, list_content):
        count = 0
        for line in list_content.splitlines():
            line = line.strip()
            if not line or line.startswith(('!', '#', '[Adblock')):
                continue
            if '##' in line or '#@#' in line:
                continue
            if line.startswith('||'):
                try:
                    if '$' in line:
                        domain_part = line[2:line.index('$')].split('^')[0]
                    else:
                        domain_part = line[2:].split('^')[0]
                    if domain_part and '*' not in domain_part:
                        self.rules.add(domain_part.lower())
                        count += 1
                except (ValueError, IndexError):
                    pass

    def should_block(self, info):
        if not self.is_enabled:
            return False
        url = info.requestUrl()
        domain = url.host().lower()
        parts = domain.split('.')
        for i in range(len(parts)):
            subdomain = '.'.join(parts[i:])
            if subdomain in self.rules:
                return True
        return False

# ============================================================
# AboutTab
# ============================================================
class AboutTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(1000)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title_layout = QHBoxLayout()
        icon_label = QLabel()
        app_dir = os.path.dirname(os.path.abspath(__file__))
        ico_candidates = [
            os.path.join(app_dir, "verx.ico"),
            os.path.join(app_dir, "VERX.ico"),
        ]
        icon_pixmap = None
        for ico_path in ico_candidates:
            if not os.path.exists(ico_path):
                continue
            candidate = QIcon(ico_path).pixmap(QSize(64, 64))
            if not candidate.isNull():
                icon_pixmap = candidate
                break
        if icon_pixmap is None:
            icon_pixmap = qta.icon('fa5s.globe-americas').pixmap(QSize(64, 64))
        icon_label.setPixmap(icon_pixmap)
        title_layout.addWidget(icon_label)

        title_text_layout = QVBoxLayout()
        title_text_layout.setSpacing(0)
        title_label = QLabel("VERX")
        title_label.setStyleSheet("font-size: 24pt; font-weight: bold;")
        version_label = QLabel(f"Version {APP_VERSION}")
        version_label.setStyleSheet("font-size: 10pt; color: #a0a0a0;")
        title_text_layout.addWidget(title_label)
        title_text_layout.addWidget(version_label)
        title_layout.addLayout(title_text_layout)
        title_layout.addStretch()
        layout.addLayout(title_layout)

        description = QLabel(
            "VERXは、PythonとQtフレームワーク（PySide6）で構築された、多機能なウェブブラウザです。"
            "シークレットブラウジング、ダウンロードマネージャー、クイックメモ、テーマ切り替えなど多数の機能を搭載しています。"
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addSpacing(10)

        details_group = QGroupBox("技術情報")
        details_layout = QFormLayout(details_group)
        python_version = sys.version.split(' ')[0]
        details_layout.addRow("Python Version:", QLabel(python_version))
        details_layout.addRow("PySide6 Version:", QLabel(PySide6Version))
        layout.addWidget(details_group)

        features_group = QGroupBox("VerX-API の新機能")
        features_layout = QVBoxLayout(features_group)
        features_label = QLabel(
            "🧩 <b>VerX-API を追加</b> - Python 製の拡張機能を VerX に読み込めるようになりました<br>"
            "⌨️ <b>拡張コマンド対応</b> - 拡張側から URL コマンドを登録して機能を追加できます<br>"
            "🖥️ <b>拡張ページ対応</b> - <code>verx://extension/...</code> で独自の内部ページを表示できます<br>"
            "🛠️ <b>管理ツールを追加</b> - 設定内ツールや <code>:ext-manage</code> から拡張の一覧確認、インポート、エクスポート、再読み込みが可能です<br>"
            "📘 <b>ガイドを同梱</b> - 詳細は <code>VERX_API_GUIDE.md</code> とサンプル拡張で確認できます<br>"
        )
        features_label.setWordWrap(True)
        features_layout.addWidget(features_label)
        layout.addWidget(features_group)

        credits_group = QGroupBox("クレジットとライセンス")
        credits_layout = QVBoxLayout(credits_group)
        credits_label = QLabel(
            "This application is built with open source software.<br><br>"
            "&bull; <b>Python:</b> <a href='https://www.python.org/' style='color: #af52de;'>python.org</a><br>"
            "&bull; <b>PySide6 (Qt for Python):</b> <a href='https://www.qt.io/qt-for-python' style='color: #af52de;'>qt.io</a><br>"
            "&bull; <b>qtawesome (for icons):</b> <a href='https://github.com/spyder-ide/qtawesome' style='color: #af52de;'>github.com/spyder-ide/qtawesome</a><br>"
            "&bull; Icons by <b>Font Awesome:</b> <a href='https://fontawesome.com/' style='color: #af52de;'>fontawesome.com</a>"
        )
        credits_label.setWordWrap(True)
        credits_label.setOpenExternalLinks(True)
        credits_layout.addWidget(credits_label)
        layout.addWidget(credits_group)

# ============================================================
# ショートカット一覧ダイアログ
# ============================================================
class ShortcutsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("キーボードショートカット")
        self.resize(500, 500)
        layout = QVBoxLayout(self)

        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["操作", "ショートカット"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        shortcuts = [
            ("新しいタブ", "Ctrl+T"),
            ("タブを閉じる", "Ctrl+W"),
            ("閉じたタブを復元", "Ctrl+Shift+T"),
            ("次のタブ", "Ctrl+Tab"),
            ("前のタブ", "Ctrl+Shift+Tab"),
            ("戻る", "Alt+Left"),
            ("進む", "Alt+Right"),
            ("ページ再読み込み", "F5 / Ctrl+R"),
            ("キャッシュ無視で再読み込み", "Ctrl+Shift+R"),
            ("URLバーへ移動", "Ctrl+L"),
            ("ページ内検索", "Ctrl+F"),
            ("拡大", "Ctrl++"),
            ("縮小", "Ctrl+-"),
            ("ズームをリセット", "Ctrl+0"),
            ("全画面表示", "F11"),
            ("開発者ツール", "F12"),
            ("ページソース表示", "Ctrl+U"),
            ("プライベートタブ", "Ctrl+Shift+N"),
            ("このページをブックマーク", "Ctrl+D"),
            ("履歴を表示", "Ctrl+H"),
            ("サイドパネル切替", "Ctrl+Shift+S"),
            ("スクリーンショット", "Ctrl+Shift+P"),
            ("ページ翻訳", "Ctrl+Shift+T"),
            ("タブをピン留め/解除", "Ctrl+Shift+K"),
            ("自動更新タイマー", "Ctrl+Shift+R"),
            ("ダウンロードパネル切替", "Ctrl+J"),
            ("Tools Hubを開く", "Ctrl+Shift+Y"),
            ("リーダーモード切替", "Ctrl+Shift+M"),
            ("Markdownリンクをコピー", "Ctrl+Shift+C"),
            ("ページスナップショット保存", "Ctrl+Shift+B"),
            ("タブマネージャー", "Ctrl+Shift+L"),
            ("ワークスペース管理", "Ctrl+Alt+W"),
            ("現在タブをワークスペース保存", "Ctrl+Alt+S"),
            ("全タブ再読み込み", "Ctrl+Alt+R"),
            ("全タブをミュート", "Ctrl+Alt+M"),
            ("全タブのミュート解除", "Ctrl+Alt+U"),
            ("ダッシュボードを開く", "Ctrl+Shift+E"),
            ("コマンドパレット", "Ctrl+K"),
            ("リーディングリストを開く", "Ctrl+Alt+L"),
            ("PCベンチマーク", "Ctrl+Alt+B"),
        ]

        table.setRowCount(len(shortcuts))
        for i, (action, shortcut) in enumerate(shortcuts):
            table.setItem(i, 0, QTableWidgetItem(action))
            table.setItem(i, 1, QTableWidgetItem(shortcut))

        layout.addWidget(table)

        btn = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        btn.accepted.connect(self.accept)
        layout.addWidget(btn)

# ============================================================
# 自動更新タイマーダイアログ
# ============================================================
class AutoRefreshDialog(QDialog):
    def __init__(self, parent=None, current_interval=0):
        super().__init__(parent)
        self.setWindowTitle("自動更新タイマー")
        self.resize(300, 150)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(0, 3600)
        self.interval_spin.setValue(current_interval)
        self.interval_spin.setSuffix(" 秒")
        self.interval_spin.setSpecialValueText("無効 (0)")
        form.addRow("更新間隔:", self.interval_spin)
        layout.addLayout(form)

        label = QLabel("0 にすると自動更新は無効になります。")
        label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        layout.addWidget(label)

        btn = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn.accepted.connect(self.accept)
        btn.rejected.connect(self.reject)
        layout.addWidget(btn)

    def get_interval(self):
        return self.interval_spin.value()

# ============================================================
# ダウンロードマネージャー
# ============================================================
class DownloadItemWidget(QWidget):
    def __init__(self, filename, source_url="", retry_callback=None, changed_callback=None, parent=None):
        super().__init__(parent)
        self.setObjectName("DownloadItem")
        self.filename = str(filename or "")
        self.source_url = str(source_url or "")
        self.saved_path = ""
        self.status_key = "active"
        self.failure_reason = ""
        self.retry_callback = retry_callback
        self.changed_callback = changed_callback
        self.created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        top = QHBoxLayout()
        self.name_label = QLabel(self.filename[:56] + "..." if len(self.filename) > 56 else self.filename)
        self.name_label.setStyleSheet("font-weight: bold;")
        top.addWidget(self.name_label, 1)

        self.status_label = QLabel("Starting...")
        self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        top.addWidget(self.status_label)

        layout.addLayout(top)

        self.meta_label = QLabel(self.created_at)
        self.meta_label.setStyleSheet("color: #8a8a8a; font-size: 8.5pt;")
        self.meta_label.setWordWrap(True)
        layout.addWidget(self.meta_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setMaximumHeight(6)
        layout.addWidget(self.progress)

        row = QHBoxLayout()
        row.addStretch()
        self.retry_btn = QPushButton("再試行")
        self.retry_btn.setObjectName("secondary_btn")
        self.retry_btn.setVisible(False)
        self.retry_btn.clicked.connect(self._retry_clicked)
        row.addWidget(self.retry_btn)
        self.open_file_btn = QPushButton("開く")
        self.open_file_btn.setObjectName("secondary_btn")
        self.open_file_btn.setVisible(False)
        self.open_file_btn.clicked.connect(self.open_saved_file)
        row.addWidget(self.open_file_btn)
        self.open_folder_btn = QPushButton("保存先")
        self.open_folder_btn.setObjectName("secondary_btn")
        self.open_folder_btn.setVisible(False)
        self.open_folder_btn.clicked.connect(self.open_saved_folder)
        row.addWidget(self.open_folder_btn)
        self.copy_path_btn = QPushButton("パスコピー")
        self.copy_path_btn.setObjectName("secondary_btn")
        self.copy_path_btn.setVisible(False)
        self.copy_path_btn.clicked.connect(self.copy_saved_path)
        row.addWidget(self.copy_path_btn)
        self.copy_link_btn = QPushButton("URLコピー")
        self.copy_link_btn.setObjectName("secondary_btn")
        self.copy_link_btn.setVisible(bool(self.source_url))
        self.copy_link_btn.clicked.connect(self.copy_source_url)
        row.addWidget(self.copy_link_btn)
        layout.addLayout(row)

    def update_progress(self, received, total):
        if total > 0:
            pct = int(received / total * 100)
            self.progress.setValue(pct)
            self.status_label.setText(f"{received // 1024} / {total // 1024} KB")
        else:
            self.status_label.setText(f"{received // 1024} KB downloaded...")
        self.status_key = "active"
        self.failure_reason = ""
        if self.saved_path:
            self.meta_label.setText(f"{self.created_at} | {self.saved_path}")
        if callable(self.changed_callback):
            self.changed_callback()

    def mark_finished(self, path):
        self.progress.setValue(100)
        self.saved_path = str(path or "")
        self.status_key = "completed"
        self.failure_reason = ""
        self.status_label.setText(f"✓ Saved: {os.path.basename(self.saved_path)}")
        self.status_label.setStyleSheet("color: #30d158; font-size: 9pt;")
        self.meta_label.setText(f"{self.created_at} | {self.saved_path}")
        self.retry_btn.setVisible(False)
        has_path = bool(self.saved_path) and os.path.exists(self.saved_path)
        self.open_file_btn.setVisible(has_path)
        self.open_folder_btn.setVisible(has_path)
        self.copy_path_btn.setVisible(bool(self.saved_path))
        if callable(self.changed_callback):
            self.changed_callback()

    def mark_cancelled(self):
        self.status_key = "cancelled"
        self.status_label.setText("Cancelled")
        self.status_label.setStyleSheet("color: #ff453a; font-size: 9pt;")
        self.meta_label.setText(f"{self.created_at} | 中断")
        self.retry_btn.setVisible(False)
        self.open_file_btn.setVisible(False)
        self.open_folder_btn.setVisible(False)
        self.copy_path_btn.setVisible(bool(self.saved_path))
        if callable(self.changed_callback):
            self.changed_callback()

    def mark_failed(self, reason="", path=""):
        self.saved_path = str(path or self.saved_path or "")
        self.status_key = "failed"
        self.failure_reason = str(reason or "").strip() or "unknown"
        self.status_label.setText("✗ Failed")
        self.status_label.setStyleSheet("color: #ff453a; font-size: 9pt;")
        detail = self.failure_reason
        if self.saved_path:
            detail = f"{detail} | {self.saved_path}"
        self.meta_label.setText(f"{self.created_at} | {detail}")
        self.retry_btn.setVisible(bool(self.retry_callback and self.source_url))
        has_path = bool(self.saved_path) and os.path.exists(self.saved_path)
        self.open_file_btn.setVisible(has_path)
        self.open_folder_btn.setVisible(bool(self.saved_path))
        self.copy_path_btn.setVisible(bool(self.saved_path))
        if callable(self.changed_callback):
            self.changed_callback()

    def copy_source_url(self):
        if not self.source_url:
            return
        QApplication.clipboard().setText(self.source_url)

    def copy_saved_path(self):
        if not self.saved_path:
            return
        QApplication.clipboard().setText(self.saved_path)

    def open_saved_file(self):
        if not self.saved_path or not os.path.exists(self.saved_path):
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.saved_path))

    def open_saved_folder(self):
        if not self.saved_path:
            return
        folder = self.saved_path if os.path.isdir(self.saved_path) else os.path.dirname(self.saved_path)
        if not folder:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _retry_clicked(self):
        if callable(self.retry_callback):
            self.retry_callback(self.source_url)

    def search_blob(self):
        return " ".join([
            self.filename,
            self.source_url,
            self.saved_path,
            self.failure_reason,
            self.status_key,
            self.created_at,
            self.status_label.text(),
            self.meta_label.text(),
        ]).lower()

class DownloadManagerPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("ダウンロード")
        title.setStyleSheet("font-weight: bold; font-size: 11pt;")
        header.addWidget(title)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("履歴検索: ファイル名/URL/失敗理由")
        self.search_input.textChanged.connect(self.apply_filter)
        header.addWidget(self.search_input, 1)
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("すべて", "all")
        self.filter_combo.addItem("進行中", "active")
        self.filter_combo.addItem("完了", "completed")
        self.filter_combo.addItem("失敗", "failed")
        self.filter_combo.addItem("中断", "cancelled")
        self.filter_combo.currentIndexChanged.connect(self.apply_filter)
        header.addWidget(self.filter_combo)
        retry_failed_btn = QPushButton("失敗を再試行")
        retry_failed_btn.setObjectName("secondary_btn")
        retry_failed_btn.setMinimumWidth(120)
        retry_failed_btn.clicked.connect(self.retry_failed_items)
        header.addWidget(retry_failed_btn)
        clear_btn = QPushButton("履歴クリア")
        clear_btn.setObjectName("secondary_btn")
        clear_btn.setMinimumWidth(120)
        clear_btn.clicked.connect(self.clear_all)
        header.addWidget(clear_btn)
        clear_done_btn = QPushButton("完了を削除")
        clear_done_btn.setObjectName("secondary_btn")
        clear_done_btn.setMinimumWidth(120)
        clear_done_btn.clicked.connect(self.clear_completed)
        header.addWidget(clear_done_btn)
        clear_failed_btn = QPushButton("失敗を削除")
        clear_failed_btn.setObjectName("secondary_btn")
        clear_failed_btn.setMinimumWidth(120)
        clear_failed_btn.clicked.connect(self.clear_failed)
        header.addWidget(clear_failed_btn)
        layout.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content_layout.setSpacing(4)

        self.empty_label = QLabel("ダウンロードはまだありません。")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: #a0a0a0;")
        self.content_layout.addWidget(self.empty_label)

        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)

        self.items = []

    def add_download(self, filename, source_url="", retry_callback=None):
        if self.empty_label.isVisible():
            self.empty_label.hide()
        item = DownloadItemWidget(
            filename,
            source_url=source_url,
            retry_callback=retry_callback,
            changed_callback=self.apply_filter
        )
        self.content_layout.insertWidget(0, item)
        self.items.append(item)
        self.apply_filter()
        return item

    def apply_filter(self):
        query = (self.search_input.text() or "").strip().lower()
        mode = self.filter_combo.currentData()
        visible_count = 0
        for item in self.items:
            status_ok = (mode in (None, "all")) or (item.status_key == mode)
            query_ok = (not query) or (query in item.search_blob())
            visible = status_ok and query_ok
            item.setVisible(visible)
            if visible:
                visible_count += 1
        self.empty_label.setVisible(visible_count == 0)

    def set_filter_mode(self, mode_text):
        key = str(mode_text or "").strip().lower().replace("-", "_")
        aliases = {
            "all": "all",
            "active": "active",
            "running": "active",
            "inprogress": "active",
            "completed": "completed",
            "done": "completed",
            "failed": "failed",
            "error": "failed",
            "cancelled": "cancelled",
            "canceled": "cancelled",
            "cancel": "cancelled",
        }
        target = aliases.get(key, "")
        if not target:
            return False
        idx = self.filter_combo.findData(target)
        if idx < 0:
            return False
        self.filter_combo.setCurrentIndex(idx)
        return True

    def set_search_query(self, query_text):
        self.search_input.setText(str(query_text or ""))
        self.apply_filter()

    def reset_filter(self):
        self.search_input.clear()
        idx = self.filter_combo.findData("all")
        if idx >= 0:
            self.filter_combo.setCurrentIndex(idx)
        self.apply_filter()

    def retry_failed_items(self, show_message=True):
        retried = 0
        for item in self.items:
            if item.status_key != "failed":
                continue
            if callable(item.retry_callback) and item.source_url:
                item.retry_callback(item.source_url)
                retried += 1
        if show_message and retried == 0:
            QMessageBox.information(self, "ダウンロード再試行", "再試行できる失敗項目はありません。")
        elif show_message:
            QMessageBox.information(self, "ダウンロード再試行", f"{retried}件の再試行を開始しました。")
        return retried

    def summary(self):
        out = {"active": 0, "completed": 0, "failed": 0, "cancelled": 0, "total": len(self.items)}
        for item in self.items:
            key = item.status_key if item.status_key in out else "active"
            out[key] += 1
        return out

    def recent_failures(self, limit=6):
        failed = [x for x in self.items if x.status_key == "failed"]
        failed.reverse()
        return failed[:max(1, int(limit))]

    def clear_all(self):
        for item in self.items:
            item.deleteLater()
        self.items.clear()
        self.empty_label.show()

    def _remove_items_by_status(self, statuses):
        statuses = set(statuses or [])
        remain = []
        removed = 0
        for item in self.items:
            if item.status_key in statuses:
                item.setParent(None)
                item.deleteLater()
                removed += 1
            else:
                remain.append(item)
        self.items = remain
        self.apply_filter()
        return removed

    def clear_completed(self):
        removed = self._remove_items_by_status({"completed"})
        if removed == 0:
            QMessageBox.information(self, "ダウンロード履歴", "削除できる完了項目はありません。")
        else:
            QMessageBox.information(self, "ダウンロード履歴", f"完了項目を{removed}件削除しました。")

    def clear_failed(self):
        removed = self._remove_items_by_status({"failed", "cancelled"})
        if removed == 0:
            QMessageBox.information(self, "ダウンロード履歴", "削除できる失敗/中断項目はありません。")
        else:
            QMessageBox.information(self, "ダウンロード履歴", f"失敗/中断項目を{removed}件削除しました。")

# ============================================================
# クイックメモパネル
# ============================================================
class NotesPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("クイックメモ")
        title.setStyleSheet("font-weight: bold; font-size: 11pt;")
        header.addWidget(title)
        header.addStretch()
        save_btn = QPushButton("保存")
        save_btn.setMinimumWidth(96)
        save_btn.clicked.connect(self.save_notes)
        header.addWidget(save_btn)
        layout.addLayout(header)

        self.editor = QTextEdit()
        self.editor.setObjectName("NoteEditor")
        self.editor.setPlaceholderText("ここにメモを書いてください...")
        layout.addWidget(self.editor)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        layout.addWidget(self.status_label)

        self.load_notes()

    def load_notes(self):
        try:
            data = _data_load(DATA_KEY_NOTES, default={}, legacy_path=NOTES_FILE)
            if isinstance(data, dict):
                self.editor.setPlainText(str(data.get('content', '')))
        except Exception:
            pass

    def save_notes(self):
        try:
            _data_save(
                DATA_KEY_NOTES,
                {'content': self.editor.toPlainText()},
                legacy_path=NOTES_FILE,
            )
            self.status_label.setText(f"Saved at {datetime.now().strftime('%H:%M:%S')}")
        except IOError as e:
            self.status_label.setText(f"Save failed: {e}")

# ============================================================
# ツールハブパネル
# ============================================================
class ToolsHubPanel(QWidget):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.remaining_seconds = 0
        self.pomodoro_timer = QTimer(self)
        self.pomodoro_timer.timeout.connect(self._on_pomodoro_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        launcher_group = QGroupBox("アプリランチャー")
        launcher_layout = QVBoxLayout(launcher_group)
        launcher_layout.setSpacing(6)
        row1 = QHBoxLayout()
        row2 = QHBoxLayout()
        apps = [
            ("YouTube", "https://www.youtube.com/"),
            ("Maps", "https://maps.google.com/"),
            ("Gmail", "https://mail.google.com/"),
            ("Calendar", "https://calendar.google.com/"),
            ("Drive", "https://drive.google.com/"),
            ("GitHub", "https://github.com/"),
            ("ChatGPT", "https://chat.openai.com/"),
            ("Notion", "https://www.notion.so/"),
        ]
        for i, (name, url) in enumerate(apps):
            btn = QPushButton(name)
            btn.setObjectName("secondary_btn")
            btn.clicked.connect(lambda checked=False, u=url: self._open_url(u))
            if i < 4:
                row1.addWidget(btn)
            else:
                row2.addWidget(btn)
        launcher_layout.addLayout(row1)
        launcher_layout.addLayout(row2)
        layout.addWidget(launcher_group)

        pomodoro_group = QGroupBox("ポモドーロタイマー")
        pomodoro_layout = QVBoxLayout(pomodoro_group)
        pomodoro_row = QHBoxLayout()
        self.pomodoro_minutes = QSpinBox()
        self.pomodoro_minutes.setRange(1, 120)
        self.pomodoro_minutes.setValue(25)
        self.pomodoro_minutes.setSuffix(" min")
        pomodoro_row.addWidget(self.pomodoro_minutes)
        start_btn = QPushButton("開始")
        start_btn.clicked.connect(self.start_pomodoro)
        pomodoro_row.addWidget(start_btn)
        pause_btn = QPushButton("一時停止")
        pause_btn.setObjectName("secondary_btn")
        pause_btn.clicked.connect(self.pause_pomodoro)
        pomodoro_row.addWidget(pause_btn)
        reset_btn = QPushButton("リセット")
        reset_btn.setObjectName("secondary_btn")
        reset_btn.clicked.connect(self.reset_pomodoro)
        pomodoro_row.addWidget(reset_btn)
        pomodoro_layout.addLayout(pomodoro_row)
        self.pomodoro_label = QLabel("25:00")
        self.pomodoro_label.setStyleSheet("font-size: 18pt; font-weight: bold;")
        self.pomodoro_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pomodoro_layout.addWidget(self.pomodoro_label)
        layout.addWidget(pomodoro_group)

        calc_group = QGroupBox("計算機")
        calc_layout = QVBoxLayout(calc_group)
        self.calc_input = QLineEdit()
        self.calc_input.setPlaceholderText("例: (12 + 8) * 3 / 2")
        self.calc_input.returnPressed.connect(self.evaluate_expression)
        calc_layout.addWidget(self.calc_input)
        calc_row = QHBoxLayout()
        calc_btn = QPushButton("計算")
        calc_btn.clicked.connect(self.evaluate_expression)
        calc_row.addWidget(calc_btn)
        clear_calc_btn = QPushButton("クリア")
        clear_calc_btn.setObjectName("secondary_btn")
        clear_calc_btn.clicked.connect(self.calc_input.clear)
        calc_row.addWidget(clear_calc_btn)
        calc_layout.addLayout(calc_row)
        self.calc_result = QLabel("結果: -")
        calc_layout.addWidget(self.calc_result)
        layout.addWidget(calc_group)

        password_group = QGroupBox("パスワード生成")
        password_layout = QVBoxLayout(password_group)
        pw_row = QHBoxLayout()
        self.password_length = QSpinBox()
        self.password_length.setRange(6, 64)
        self.password_length.setValue(16)
        self.password_length.setPrefix("長さ: ")
        pw_row.addWidget(self.password_length)
        self.password_include_symbols = QCheckBox("記号を含める")
        self.password_include_symbols.setChecked(True)
        pw_row.addWidget(self.password_include_symbols)
        gen_pw_btn = QPushButton("生成")
        gen_pw_btn.clicked.connect(self.generate_password)
        pw_row.addWidget(gen_pw_btn)
        password_layout.addLayout(pw_row)
        self.password_output = QLineEdit()
        self.password_output.setReadOnly(True)
        password_layout.addWidget(self.password_output)
        copy_pw_btn = QPushButton("パスワードをコピー")
        copy_pw_btn.setObjectName("secondary_btn")
        copy_pw_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.password_output.text()))
        password_layout.addWidget(copy_pw_btn)
        layout.addWidget(password_group)

        text_group = QGroupBox("テキストツール")
        text_layout = QVBoxLayout(text_group)
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("テキストを入力...")
        text_layout.addWidget(self.text_input)
        text_actions_1 = QHBoxLayout()
        upper_btn = QPushButton("UPPER")
        upper_btn.setObjectName("secondary_btn")
        upper_btn.clicked.connect(lambda: self.transform_text("upper"))
        text_actions_1.addWidget(upper_btn)
        lower_btn = QPushButton("lower")
        lower_btn.setObjectName("secondary_btn")
        lower_btn.clicked.connect(lambda: self.transform_text("lower"))
        text_actions_1.addWidget(lower_btn)
        title_btn = QPushButton("Title")
        title_btn.setObjectName("secondary_btn")
        title_btn.clicked.connect(lambda: self.transform_text("title"))
        text_actions_1.addWidget(title_btn)
        text_layout.addLayout(text_actions_1)
        text_actions_2 = QHBoxLayout()
        b64e_btn = QPushButton("Base64 エンコード")
        b64e_btn.setObjectName("secondary_btn")
        b64e_btn.clicked.connect(lambda: self.transform_text("b64e"))
        text_actions_2.addWidget(b64e_btn)
        b64d_btn = QPushButton("Base64 デコード")
        b64d_btn.setObjectName("secondary_btn")
        b64d_btn.clicked.connect(lambda: self.transform_text("b64d"))
        text_actions_2.addWidget(b64d_btn)
        urle_btn = QPushButton("URL エンコード")
        urle_btn.setObjectName("secondary_btn")
        urle_btn.clicked.connect(lambda: self.transform_text("urle"))
        text_actions_2.addWidget(urle_btn)
        urld_btn = QPushButton("URL デコード")
        urld_btn.setObjectName("secondary_btn")
        urld_btn.clicked.connect(lambda: self.transform_text("urld"))
        text_actions_2.addWidget(urld_btn)
        text_layout.addLayout(text_actions_2)
        self.text_output = QTextEdit()
        self.text_output.setPlaceholderText("結果...")
        text_layout.addWidget(self.text_output)
        copy_btn = QPushButton("結果をコピー")
        copy_btn.clicked.connect(self.copy_text_output)
        text_layout.addWidget(copy_btn)
        layout.addWidget(text_group)

        json_group = QGroupBox("JSON 整形")
        json_layout = QVBoxLayout(json_group)
        self.json_editor = QTextEdit()
        self.json_editor.setPlaceholderText('JSONテキストをここに貼り付け...')
        json_layout.addWidget(self.json_editor)
        json_btn_row = QHBoxLayout()
        format_btn = QPushButton("整形")
        format_btn.clicked.connect(self.format_json)
        json_btn_row.addWidget(format_btn)
        compact_btn = QPushButton("圧縮")
        compact_btn.setObjectName("secondary_btn")
        compact_btn.clicked.connect(self.compact_json)
        json_btn_row.addWidget(compact_btn)
        validate_btn = QPushButton("検証")
        validate_btn.setObjectName("secondary_btn")
        validate_btn.clicked.connect(self.validate_json)
        json_btn_row.addWidget(validate_btn)
        json_layout.addLayout(json_btn_row)
        self.json_status = QLabel("")
        self.json_status.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        json_layout.addWidget(self.json_status)
        layout.addWidget(json_group)

        hash_group = QGroupBox("ハッシュ生成")
        hash_layout = QVBoxLayout(hash_group)
        self.hash_input = QTextEdit()
        self.hash_input.setPlaceholderText("ハッシュ化する文字列...")
        hash_layout.addWidget(self.hash_input)
        hash_btn = QPushButton("ハッシュを生成")
        hash_btn.clicked.connect(self.generate_hashes)
        hash_layout.addWidget(hash_btn)
        self.hash_md5 = QLineEdit()
        self.hash_md5.setPlaceholderText("MD5")
        self.hash_md5.setReadOnly(True)
        hash_layout.addWidget(self.hash_md5)
        self.hash_sha1 = QLineEdit()
        self.hash_sha1.setPlaceholderText("SHA1")
        self.hash_sha1.setReadOnly(True)
        hash_layout.addWidget(self.hash_sha1)
        self.hash_sha256 = QLineEdit()
        self.hash_sha256.setPlaceholderText("SHA256")
        self.hash_sha256.setReadOnly(True)
        hash_layout.addWidget(self.hash_sha256)
        layout.addWidget(hash_group)

        id_group = QGroupBox("UUID / トークン生成")
        id_layout = QVBoxLayout(id_group)
        id_row = QHBoxLayout()
        uuid_btn = QPushButton("UUID4 を生成")
        uuid_btn.clicked.connect(self.generate_uuid)
        id_row.addWidget(uuid_btn)
        self.token_length = QSpinBox()
        self.token_length.setRange(8, 128)
        self.token_length.setValue(32)
        self.token_length.setPrefix("トークン長: ")
        id_row.addWidget(self.token_length)
        token_btn = QPushButton("トークンを生成")
        token_btn.setObjectName("secondary_btn")
        token_btn.clicked.connect(self.generate_token)
        id_row.addWidget(token_btn)
        id_layout.addLayout(id_row)
        self.id_output = QLineEdit()
        self.id_output.setReadOnly(True)
        id_layout.addWidget(self.id_output)
        copy_id_btn = QPushButton("ID/トークンをコピー")
        copy_id_btn.setObjectName("secondary_btn")
        copy_id_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.id_output.text()))
        id_layout.addWidget(copy_id_btn)
        layout.addWidget(id_group)

        unit_group = QGroupBox("単位変換")
        unit_layout = QVBoxLayout(unit_group)
        unit_row1 = QHBoxLayout()
        self.unit_value_input = QLineEdit()
        self.unit_value_input.setPlaceholderText("値")
        unit_row1.addWidget(self.unit_value_input)
        self.unit_from_combo = QComboBox()
        self.unit_from_combo.addItems(["m", "km", "cm", "mm", "inch", "ft", "yd", "mile"])
        unit_row1.addWidget(self.unit_from_combo)
        self.unit_to_combo = QComboBox()
        self.unit_to_combo.addItems(["m", "km", "cm", "mm", "inch", "ft", "yd", "mile"])
        unit_row1.addWidget(self.unit_to_combo)
        unit_layout.addLayout(unit_row1)
        unit_row2 = QHBoxLayout()
        convert_btn = QPushButton("変換")
        convert_btn.clicked.connect(self.convert_units)
        unit_row2.addWidget(convert_btn)
        swap_btn = QPushButton("入れ替え")
        swap_btn.setObjectName("secondary_btn")
        swap_btn.clicked.connect(self.swap_units)
        unit_row2.addWidget(swap_btn)
        unit_layout.addLayout(unit_row2)
        self.unit_result = QLabel("結果: -")
        unit_layout.addWidget(self.unit_result)
        layout.addWidget(unit_group)

        time_group = QGroupBox("タイムスタンプ変換")
        time_layout = QVBoxLayout(time_group)
        unix_row = QHBoxLayout()
        self.unix_input = QLineEdit()
        self.unix_input.setPlaceholderText("UNIXタイムスタンプ")
        unix_row.addWidget(self.unix_input)
        unix_to_dt_btn = QPushButton("UNIX -> 日時")
        unix_to_dt_btn.clicked.connect(self.unix_to_datetime)
        unix_row.addWidget(unix_to_dt_btn)
        time_layout.addLayout(unix_row)
        dt_row = QHBoxLayout()
        self.datetime_input = QLineEdit()
        self.datetime_input.setPlaceholderText("YYYY-MM-DD HH:MM:SS")
        dt_row.addWidget(self.datetime_input)
        dt_to_unix_btn = QPushButton("日時 -> UNIX")
        dt_to_unix_btn.setObjectName("secondary_btn")
        dt_to_unix_btn.clicked.connect(self.datetime_to_unix)
        dt_row.addWidget(dt_to_unix_btn)
        time_layout.addLayout(dt_row)
        self.time_result = QLabel("結果: -")
        time_layout.addWidget(self.time_result)
        layout.addWidget(time_group)

        quick_group = QGroupBox("クイック文字列ユーティリティ")
        quick_layout = QVBoxLayout(quick_group)
        self.quick_input = QTextEdit()
        self.quick_input.setPlaceholderText("テキストを入力...")
        quick_layout.addWidget(self.quick_input)
        quick_btn_row1 = QHBoxLayout()
        stats_btn = QPushButton("統計")
        stats_btn.clicked.connect(self.quick_text_stats)
        quick_btn_row1.addWidget(stats_btn)
        slug_btn = QPushButton("Slug化")
        slug_btn.setObjectName("secondary_btn")
        slug_btn.clicked.connect(self.quick_slugify)
        quick_btn_row1.addWidget(slug_btn)
        sha_btn = QPushButton("SHA256")
        sha_btn.setObjectName("secondary_btn")
        sha_btn.clicked.connect(self.quick_sha256)
        quick_btn_row1.addWidget(sha_btn)
        quick_layout.addLayout(quick_btn_row1)
        quick_btn_row2 = QHBoxLayout()
        sort_btn = QPushButton("行をソート")
        sort_btn.setObjectName("secondary_btn")
        sort_btn.clicked.connect(self.quick_sort_lines)
        quick_btn_row2.addWidget(sort_btn)
        uniq_btn = QPushButton("重複行を除去")
        uniq_btn.setObjectName("secondary_btn")
        uniq_btn.clicked.connect(self.quick_unique_lines)
        quick_btn_row2.addWidget(uniq_btn)
        reverse_btn = QPushButton("行を逆順")
        reverse_btn.setObjectName("secondary_btn")
        reverse_btn.clicked.connect(self.quick_reverse_lines)
        quick_btn_row2.addWidget(reverse_btn)
        quick_layout.addLayout(quick_btn_row2)
        self.quick_output = QTextEdit()
        self.quick_output.setPlaceholderText("結果...")
        quick_layout.addWidget(self.quick_output)
        quick_copy_btn = QPushButton("結果をコピー")
        quick_copy_btn.setObjectName("secondary_btn")
        quick_copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.quick_output.toPlainText()))
        quick_layout.addWidget(quick_copy_btn)
        layout.addWidget(quick_group)

        diff_group = QGroupBox("テキスト差分チェッカー")
        diff_layout = QVBoxLayout(diff_group)
        diff_row = QHBoxLayout()
        self.diff_left = QTextEdit()
        self.diff_left.setPlaceholderText("テキストA")
        diff_row.addWidget(self.diff_left)
        self.diff_right = QTextEdit()
        self.diff_right.setPlaceholderText("テキストB")
        diff_row.addWidget(self.diff_right)
        diff_layout.addLayout(diff_row)
        diff_btn_row = QHBoxLayout()
        diff_btn = QPushButton("差分を比較")
        diff_btn.clicked.connect(self.compare_text_diff)
        diff_btn_row.addWidget(diff_btn)
        swap_diff_btn = QPushButton("左右を入れ替え")
        swap_diff_btn.setObjectName("secondary_btn")
        swap_diff_btn.clicked.connect(self.swap_diff_inputs)
        diff_btn_row.addWidget(swap_diff_btn)
        copy_diff_btn = QPushButton("差分をコピー")
        copy_diff_btn.setObjectName("secondary_btn")
        copy_diff_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.diff_output.toPlainText()))
        diff_btn_row.addWidget(copy_diff_btn)
        diff_layout.addLayout(diff_btn_row)
        self.diff_output = QTextEdit()
        self.diff_output.setPlaceholderText("差分結果...")
        diff_layout.addWidget(self.diff_output)
        layout.addWidget(diff_group)

        extension_group = QGroupBox("拡張機能")
        extension_layout = QVBoxLayout(extension_group)
        extension_info = QLabel("VerX-API 拡張の管理、インポート、エクスポートを行います。")
        extension_info.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        extension_layout.addWidget(extension_info)
        extension_row = QHBoxLayout()
        extension_manage_btn = QPushButton("管理ツールを開く")
        extension_manage_btn.clicked.connect(self.open_extension_manager)
        extension_row.addWidget(extension_manage_btn)
        extension_reload_btn = QPushButton("再読み込み")
        extension_reload_btn.setObjectName("secondary_btn")
        extension_reload_btn.clicked.connect(self.reload_extensions)
        extension_row.addWidget(extension_reload_btn)
        extension_layout.addLayout(extension_row)
        self.extension_summary = QLabel("VerX-API: 読み込み待ち")
        self.extension_summary.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        extension_layout.addWidget(self.extension_summary)
        layout.addWidget(extension_group)
        layout.addStretch()
        self.refresh_extension_summary()

    def _open_url(self, url):
        if self.main_window:
            self.main_window.add_new_tab(QUrl(url), "アプリ")

    def open_extension_manager(self):
        if self.main_window:
            self.main_window.open_extension_manager_dialog()
            self.refresh_extension_summary()

    def reload_extensions(self):
        if self.main_window:
            self.main_window.reload_verx_extensions(show_status=True)
            self.refresh_extension_summary()

    def refresh_extension_summary(self):
        if not hasattr(self, "extension_summary"):
            return
        if not self.main_window or not hasattr(self.main_window, "verx_api"):
            self.extension_summary.setText("VerX-API: 利用不可")
            return
        summary = self.main_window.verx_api.reload_extensions() if not self.main_window.verx_api.extensions else {
            "extensions": len(self.main_window.verx_api.extensions),
            "commands": len(self.main_window.verx_api.commands),
            "pages": len(self.main_window.verx_api.pages),
            "errors": len(self.main_window.verx_api.load_errors),
        }
        self.extension_summary.setText(
            f"ext={summary['extensions']} / cmd={summary['commands']} / page={summary['pages']} / err={summary['errors']}"
        )

    def start_pomodoro(self):
        if self.remaining_seconds <= 0:
            self.remaining_seconds = self.pomodoro_minutes.value() * 60
            self._update_pomodoro_label()
        self.pomodoro_timer.start(1000)

    def pause_pomodoro(self):
        self.pomodoro_timer.stop()

    def reset_pomodoro(self):
        self.pomodoro_timer.stop()
        self.remaining_seconds = self.pomodoro_minutes.value() * 60
        self._update_pomodoro_label()

    def _on_pomodoro_tick(self):
        if self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            self._update_pomodoro_label()
        else:
            self.pomodoro_timer.stop()
            self.pomodoro_label.setText("00:00")
            QApplication.beep()
            if self.main_window:
                self.main_window.status_bar.showMessage("ポモドーロ終了", 3000)

    def _update_pomodoro_label(self):
        mins = self.remaining_seconds // 60
        secs = self.remaining_seconds % 60
        self.pomodoro_label.setText(f"{mins:02d}:{secs:02d}")

    def evaluate_expression(self):
        expr = self.calc_input.text().strip()
        if not expr:
            return
        try:
            result = self._safe_eval(expr)
            self.calc_result.setText(f"結果: {result}")
        except Exception as e:
            self.calc_result.setText(f"エラー: {e}")

    def generate_password(self):
        alphabet = string.ascii_letters + string.digits
        if self.password_include_symbols.isChecked():
            alphabet += "!@#$%^&*()-_=+[]{};:,.?"
        length = self.password_length.value()
        password = ''.join(random.choice(alphabet) for _ in range(length))
        self.password_output.setText(password)

    def _safe_eval(self, expr):
        operators = {
            ast.Add: lambda a, b: a + b,
            ast.Sub: lambda a, b: a - b,
            ast.Mult: lambda a, b: a * b,
            ast.Div: lambda a, b: a / b,
            ast.Pow: lambda a, b: a ** b,
            ast.Mod: lambda a, b: a % b,
            ast.FloorDiv: lambda a, b: a // b,
            ast.USub: lambda a: -a,
            ast.UAdd: lambda a: a,
        }

        def eval_node(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return node.value
            if isinstance(node, ast.BinOp) and type(node.op) in operators:
                return operators[type(node.op)](eval_node(node.left), eval_node(node.right))
            if isinstance(node, ast.UnaryOp) and type(node.op) in operators:
                return operators[type(node.op)](eval_node(node.operand))
            raise ValueError("無効な式です")

        parsed = ast.parse(expr, mode='eval')
        return eval_node(parsed.body)

    def transform_text(self, mode):
        text = self.text_input.toPlainText()
        if mode == "upper":
            self.text_output.setPlainText(text.upper())
        elif mode == "lower":
            self.text_output.setPlainText(text.lower())
        elif mode == "title":
            self.text_output.setPlainText(text.title())
        elif mode == "b64e":
            encoded = base64.b64encode(text.encode('utf-8')).decode('utf-8')
            self.text_output.setPlainText(encoded)
        elif mode == "b64d":
            try:
                decoded = base64.b64decode(text.encode('utf-8')).decode('utf-8')
                self.text_output.setPlainText(decoded)
            except Exception as e:
                self.text_output.setPlainText(f"デコードエラー: {e}")
        elif mode == "urle":
            self.text_output.setPlainText(quote_plus(text))
        elif mode == "urld":
            self.text_output.setPlainText(unquote_plus(text))

    def copy_text_output(self):
        text = self.text_output.toPlainText()
        QApplication.clipboard().setText(text)

    def format_json(self):
        text = self.json_editor.toPlainText().strip()
        if not text:
            return
        try:
            obj = json.loads(text)
            self.json_editor.setPlainText(json.dumps(obj, indent=2, ensure_ascii=False))
            self.json_status.setText("JSONを整形しました。")
        except json.JSONDecodeError as e:
            self.json_status.setText(f"JSONエラー: {e}")

    def compact_json(self):
        text = self.json_editor.toPlainText().strip()
        if not text:
            return
        try:
            obj = json.loads(text)
            self.json_editor.setPlainText(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))
            self.json_status.setText("JSONを圧縮しました。")
        except json.JSONDecodeError as e:
            self.json_status.setText(f"JSONエラー: {e}")

    def validate_json(self):
        text = self.json_editor.toPlainText().strip()
        if not text:
            self.json_status.setText("JSONテキストがありません。")
            return
        try:
            json.loads(text)
            self.json_status.setText("JSONは有効です。")
        except json.JSONDecodeError as e:
            self.json_status.setText(f"JSONエラー: {e}")

    def generate_hashes(self):
        text = self.hash_input.toPlainText()
        if not text.strip():
            self.hash_md5.clear()
            self.hash_sha1.clear()
            self.hash_sha256.clear()
            return
        data = text.encode('utf-8')
        self.hash_md5.setText(hashlib.md5(data).hexdigest())
        self.hash_sha1.setText(hashlib.sha1(data).hexdigest())
        self.hash_sha256.setText(hashlib.sha256(data).hexdigest())

    def generate_uuid(self):
        self.id_output.setText(str(uuid.uuid4()))

    def generate_token(self):
        alphabet = string.ascii_letters + string.digits
        length = self.token_length.value()
        token = ''.join(random.choice(alphabet) for _ in range(length))
        self.id_output.setText(token)

    def convert_units(self):
        text = self.unit_value_input.text().strip()
        if not text:
            self.unit_result.setText("結果: 値を入力してください")
            return
        try:
            value = float(text)
        except ValueError:
            self.unit_result.setText("結果: 数値が不正です")
            return
        factors = {
            "m": 1.0,
            "km": 1000.0,
            "cm": 0.01,
            "mm": 0.001,
            "inch": 0.0254,
            "ft": 0.3048,
            "yd": 0.9144,
            "mile": 1609.344,
        }
        from_unit = self.unit_from_combo.currentText()
        to_unit = self.unit_to_combo.currentText()
        meters = value * factors.get(from_unit, 1.0)
        converted = meters / factors.get(to_unit, 1.0)
        self.unit_result.setText(f"結果: {converted:.8g} {to_unit}")

    def swap_units(self):
        a = self.unit_from_combo.currentIndex()
        b = self.unit_to_combo.currentIndex()
        self.unit_from_combo.setCurrentIndex(b)
        self.unit_to_combo.setCurrentIndex(a)

    def unix_to_datetime(self):
        value = self.unix_input.text().strip()
        if not value:
            self.time_result.setText("結果: UNIXタイムスタンプを入力してください")
            return
        try:
            ts = float(value)
            dt = datetime.fromtimestamp(ts)
            text = dt.strftime("%Y-%m-%d %H:%M:%S")
            self.datetime_input.setText(text)
            self.time_result.setText(f"結果: {text}")
        except Exception as e:
            self.time_result.setText(f"結果: エラー ({e})")

    def datetime_to_unix(self):
        text = self.datetime_input.text().strip()
        if not text:
            self.time_result.setText("結果: 日時を入力してください")
            return
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if parsed is None:
            try:
                parsed = datetime.fromisoformat(text)
            except ValueError:
                self.time_result.setText("結果: 日時形式が不正です")
                return
        unix_value = int(parsed.timestamp())
        self.unix_input.setText(str(unix_value))
        self.time_result.setText(f"結果: {unix_value}")

    def quick_text_stats(self):
        text = self.quick_input.toPlainText()
        if not text:
            self.quick_output.setPlainText("文字数: 0\n文字数(空白除く): 0\n単語数: 0\n行数: 0\nUTF-8バイト数: 0")
            return
        char_count = len(text)
        non_ws_count = len(re.sub(r"\s+", "", text))
        words = [w for w in re.split(r"\s+", text.strip()) if w]
        line_count = text.count("\n") + 1
        byte_count = len(text.encode("utf-8"))
        result = (
            f"文字数: {char_count}\n"
            f"文字数(空白除く): {non_ws_count}\n"
            f"単語数: {len(words)}\n"
            f"行数: {line_count}\n"
            f"UTF-8バイト数: {byte_count}"
        )
        self.quick_output.setPlainText(result)

    def quick_slugify(self):
        text = self.quick_input.toPlainText().strip().lower()
        if not text:
            self.quick_output.clear()
            return
        slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
        self.quick_output.setPlainText(slug or "n-a")

    def quick_sha256(self):
        text = self.quick_input.toPlainText()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.quick_output.setPlainText(digest)

    def quick_sort_lines(self):
        lines = [line for line in self.quick_input.toPlainText().splitlines() if line.strip()]
        lines.sort(key=lambda s: s.lower())
        self.quick_output.setPlainText("\n".join(lines))

    def quick_unique_lines(self):
        lines = self.quick_input.toPlainText().splitlines()
        seen = set()
        uniq = []
        for line in lines:
            if line in seen:
                continue
            seen.add(line)
            uniq.append(line)
        self.quick_output.setPlainText("\n".join(uniq))

    def quick_reverse_lines(self):
        lines = self.quick_input.toPlainText().splitlines()
        self.quick_output.setPlainText("\n".join(reversed(lines)))

    def compare_text_diff(self):
        left_lines = self.diff_left.toPlainText().splitlines()
        right_lines = self.diff_right.toPlainText().splitlines()
        if not left_lines and not right_lines:
            self.diff_output.setPlainText("比較対象テキストがありません")
            return
        diff = list(difflib.unified_diff(left_lines, right_lines, fromfile="A", tofile="B", lineterm=""))
        if not diff:
            self.diff_output.setPlainText("差分はありません")
            return
        self.diff_output.setPlainText("\n".join(diff))

    def swap_diff_inputs(self):
        left_text = self.diff_left.toPlainText()
        right_text = self.diff_right.toPlainText()
        self.diff_left.setPlainText(right_text)
        self.diff_right.setPlainText(left_text)


class ExtensionManagerDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent or main_window)
        self.main_window = main_window
        self.setWindowTitle("拡張機能マネージャー")
        self.resize(860, 540)

        layout = QVBoxLayout(self)
        info = QLabel("VerX-API 拡張機能の一覧、インポート、エクスポート、再読み込みを行います。")
        info.setStyleSheet("color: #a0a0a0;")
        layout.addWidget(info)

        self.table = QTableWidget(0, 6, self)
        self.table.setHorizontalHeaderLabels(["ID", "名前", "Version", "場所", "Commands", "Pages"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)

        self.details = QTextEdit(self)
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(150)
        layout.addWidget(self.details)

        btn_row = QHBoxLayout()
        import_btn = QPushButton("インポート")
        import_btn.clicked.connect(self.import_extension)
        btn_row.addWidget(import_btn)
        export_btn = QPushButton("エクスポート")
        export_btn.setObjectName("secondary_btn")
        export_btn.clicked.connect(self.export_selected_extension)
        btn_row.addWidget(export_btn)
        settings_btn = QPushButton("設定")
        settings_btn.setObjectName("secondary_btn")
        settings_btn.clicked.connect(self.open_selected_extension_settings)
        btn_row.addWidget(settings_btn)
        logs_btn = QPushButton("ログ")
        logs_btn.setObjectName("secondary_btn")
        logs_btn.clicked.connect(self.open_selected_extension_logs)
        btn_row.addWidget(logs_btn)
        open_dir_btn = QPushButton("ユーザー拡張フォルダを開く")
        open_dir_btn.setObjectName("secondary_btn")
        open_dir_btn.clicked.connect(self.open_user_extension_dir)
        btn_row.addWidget(open_dir_btn)
        reload_btn = QPushButton("再読み込み")
        reload_btn.setObjectName("secondary_btn")
        reload_btn.clicked.connect(self.reload_extensions)
        btn_row.addWidget(reload_btn)
        close_btn = QPushButton("閉じる")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        layout.addWidget(self.status_label)

        self.table.itemSelectionChanged.connect(self.update_details)
        self.refresh()

    def refresh(self):
        items = self.main_window.verx_api.list_extensions()
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            area = "Built-in" if item.get("is_builtin") else "User" if item.get("is_user") else "External"
            values = [
                item.get("id", ""),
                item.get("name", ""),
                item.get("version", ""),
                area,
                str(len(item.get("commands", []))),
                str(len(item.get("pages", []))),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if col == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.get("id", ""))
                self.table.setItem(row, col, cell)
        if items and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self.update_details()
        self.status_label.setText(
            f"extensions={len(self.main_window.verx_api.extensions)} / errors={len(self.main_window.verx_api.load_errors)} / user-dir={self.main_window.verx_api.user_extension_dir()}"
        )

    def selected_extension_id(self):
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole) or item.text() or "").strip()

    def update_details(self):
        ext_id = self.selected_extension_id()
        if not ext_id:
            self.details.setPlainText("拡張機能を選択してください。")
            return
        ext = self.main_window.verx_api.extensions.get(ext_id, {})
        lines = [
            f"ID: {ext_id}",
            f"Name: {ext.get('name', ext_id)}",
            f"Version: {ext.get('version', '')}",
            f"Author: {ext.get('author', '')}",
            f"Path: {ext.get('source_path', '')}",
            f"Description: {ext.get('description', '')}",
            "",
            "Permissions:",
        ]
        permissions = ext.get("permissions", [])
        lines.extend([f"- {name}" for name in permissions] or ["- なし"])
        lines.append("")
        lines.append("Settings:")
        settings_schema = ext.get("settings_schema", [])
        lines.extend([f"- {item.get('key', '')} ({item.get('type', 'text')})" for item in settings_schema if isinstance(item, dict)] or ["- なし"])
        lines.append("")
        lines.append("Commands:")
        commands = ext.get("commands", [])
        lines.extend([f"- {name}" for name in commands] or ["- なし"])
        lines.append("")
        lines.append("Pages:")
        pages = ext.get("pages", [])
        lines.extend([f"- {page_id}" for page_id in pages] or ["- なし"])
        self.details.setPlainText("\n".join(lines))

    def open_selected_extension_settings(self):
        ext_id = self.selected_extension_id()
        if not ext_id:
            return
        try:
            opened = self.main_window.verx_api.open_extension_settings_dialog(ext_id)
            if opened:
                self.main_window.status_bar.showMessage(f"拡張設定を保存しました: {ext_id}", 3500)
        except Exception as e:
            QMessageBox.warning(self, "設定を開けません", f"拡張設定を開けませんでした。\n{e}")

    def open_selected_extension_logs(self):
        ext_id = self.selected_extension_id()
        if not ext_id:
            return
        try:
            self.main_window.verx_api.open_extension_log_dialog(ext_id)
        except Exception as e:
            QMessageBox.warning(self, "ログを開けません", f"拡張ログを開けませんでした。\n{e}")

    def import_extension(self):
        source_path, _ = QFileDialog.getOpenFileName(
            self,
            "拡張機能をインポート",
            "",
            "Python Files (*.py)",
        )
        if not source_path:
            return
        try:
            target = self.main_window.verx_api.import_extension_file(source_path)
            self.main_window.reload_verx_extensions(show_status=False)
            self.refresh()
            self.main_window.status_bar.showMessage(f"拡張機能をインポートしました: {os.path.basename(target)}", 4000)
        except Exception as e:
            QMessageBox.warning(self, "インポート失敗", f"拡張機能をインポートできませんでした。\n{e}")

    def export_selected_extension(self):
        ext_id = self.selected_extension_id()
        if not ext_id:
            QMessageBox.information(self, "エクスポート", "エクスポートする拡張機能を選択してください。")
            return
        ext = self.main_window.verx_api.extensions.get(ext_id, {})
        default_name = os.path.basename(str(ext.get("source_path") or f"{ext_id}.py"))
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "拡張機能をエクスポート",
            default_name,
            "Python Files (*.py)",
        )
        if not save_path:
            return
        try:
            target = self.main_window.verx_api.export_extension(ext_id, save_path)
            self.main_window.status_bar.showMessage(f"拡張機能をエクスポートしました: {target}", 4500)
        except Exception as e:
            QMessageBox.warning(self, "エクスポート失敗", f"拡張機能をエクスポートできませんでした。\n{e}")

    def open_user_extension_dir(self):
        folder = self.main_window.verx_api.user_extension_dir()
        os.makedirs(folder, exist_ok=True)
        opened = False
        try:
            opened = bool(QDesktopServices.openUrl(QUrl.fromLocalFile(folder)))
        except Exception:
            opened = False
        if opened:
            self.main_window.status_bar.showMessage(f"ユーザー拡張フォルダを開きました: {folder}", 3500)
        else:
            self.main_window.status_bar.showMessage(f"ユーザー拡張フォルダ: {folder}", 3500)

    def reload_extensions(self):
        self.main_window.reload_verx_extensions(show_status=True)
        self.refresh()

# ============================================================
# タブマネージャーダイアログ
# ============================================================
class TabManagerDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("タブマネージャー")
        self.resize(520, 460)

        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.itemDoubleClicked.connect(self.switch_to_selected)
        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        switch_btn = QPushButton("切り替え")
        switch_btn.clicked.connect(self.switch_to_selected)
        btn_row.addWidget(switch_btn)
        close_btn = QPushButton("タブを閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.close_selected_tab)
        btn_row.addWidget(close_btn)
        dup_btn = QPushButton("複製")
        dup_btn.setObjectName("secondary_btn")
        dup_btn.clicked.connect(self.duplicate_selected_tab)
        btn_row.addWidget(dup_btn)
        pin_btn = QPushButton("ピン留め/解除")
        pin_btn.setObjectName("secondary_btn")
        pin_btn.clicked.connect(self.pin_selected_tab)
        btn_row.addWidget(pin_btn)
        close_multi_btn = QPushButton("選択を閉じる")
        close_multi_btn.setObjectName("secondary_btn")
        close_multi_btn.clicked.connect(self.close_selected_tabs)
        btn_row.addWidget(close_multi_btn)
        refresh_btn = QPushButton("更新")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(self.populate_tabs)
        btn_row.addWidget(refresh_btn)
        layout.addLayout(btn_row)

        bulk_row = QHBoxLayout()
        dup_multi_btn = QPushButton("選択を複製")
        dup_multi_btn.setObjectName("secondary_btn")
        dup_multi_btn.clicked.connect(self.duplicate_selected_tabs)
        bulk_row.addWidget(dup_multi_btn)
        pin_multi_btn = QPushButton("選択をピン切替")
        pin_multi_btn.setObjectName("secondary_btn")
        pin_multi_btn.clicked.connect(self.pin_selected_tabs)
        bulk_row.addWidget(pin_multi_btn)
        dedupe_btn = QPushButton("重複タブを整理")
        dedupe_btn.setObjectName("secondary_btn")
        dedupe_btn.clicked.connect(self.main_window.cleanup_duplicate_tabs)
        bulk_row.addWidget(dedupe_btn)
        restore_btn = QPushButton("閉じたタブを5件復元")
        restore_btn.setObjectName("secondary_btn")
        restore_btn.clicked.connect(lambda: self.main_window.restore_closed_tabs_bulk(5))
        bulk_row.addWidget(restore_btn)
        layout.addLayout(bulk_row)

        self.populate_tabs()

    def populate_tabs(self):
        self.list_widget.clear()
        for i in range(self.main_window.tabs.count()):
            browser = self.main_window.tabs.widget(i)
            title = self.main_window.tabs.tabText(i)
            url = browser.url().toString() if browser else ""
            item = QListWidgetItem(f"{i + 1}. {title}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setToolTip(url)
            self.list_widget.addItem(item)
        if self.main_window.tabs.currentIndex() >= 0 and self.main_window.tabs.currentIndex() < self.list_widget.count():
            self.list_widget.setCurrentRow(self.main_window.tabs.currentIndex())

    def _selected_index(self):
        item = self.list_widget.currentItem()
        if not item:
            return -1
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int):
            return idx
        return -1

    def _selected_indices(self):
        indexes = []
        for item in self.list_widget.selectedItems():
            idx = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(idx, int):
                indexes.append(idx)
        return sorted(set(indexes))

    def switch_to_selected(self):
        idx = self._selected_index()
        if idx >= 0:
            self.main_window.tabs.setCurrentIndex(idx)
            self.accept()

    def close_selected_tab(self):
        idx = self._selected_index()
        if idx >= 0:
            self.main_window.close_current_tab(idx)
            self.populate_tabs()

    def duplicate_selected_tab(self):
        idx = self._selected_index()
        if idx >= 0:
            browser = self.main_window.tabs.widget(idx)
            if browser:
                self.main_window.add_new_tab(browser.url(), "複製")
                self.populate_tabs()

    def pin_selected_tab(self):
        idx = self._selected_index()
        if idx >= 0:
            self.main_window.toggle_pin_tab(idx)
            self.populate_tabs()

    def close_selected_tabs(self):
        indexes = self._selected_indices()
        if not indexes:
            return
        for idx in sorted(indexes, reverse=True):
            self.main_window.close_current_tab(idx)
        self.populate_tabs()

    def duplicate_selected_tabs(self):
        indexes = self._selected_indices()
        if not indexes:
            return
        for idx in indexes:
            browser = self.main_window.tabs.widget(idx)
            if browser:
                self.main_window.add_new_tab(browser.url(), "複製")
        self.populate_tabs()

    def pin_selected_tabs(self):
        indexes = self._selected_indices()
        if not indexes:
            return
        for idx in indexes:
            self.main_window.toggle_pin_tab(idx)
        self.populate_tabs()

# ============================================================
# ページスナップショット
# ============================================================
class SnapshotDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("ページスナップショット")
        self.resize(760, 560)
        layout = QVBoxLayout(self)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.open_selected_snapshot)
        self.list_widget.currentItemChanged.connect(self.update_details)
        layout.addWidget(self.list_widget)

        self.details_label = QLabel("")
        self.details_label.setWordWrap(True)
        self.details_label.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(self.details_label)

        row = QHBoxLayout()
        open_btn = QPushButton("開く")
        open_btn.clicked.connect(self.open_selected_snapshot)
        row.addWidget(open_btn)
        compare_btn = QPushButton("直前との差分")
        compare_btn.clicked.connect(self.compare_selected_snapshot)
        row.addWidget(compare_btn)
        refresh_compare_btn = QPushButton("現在ページを再取得して比較")
        refresh_compare_btn.clicked.connect(self.capture_current_page_and_compare)
        row.addWidget(refresh_compare_btn)
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("secondary_btn")
        delete_btn.clicked.connect(self.delete_selected_snapshot)
        row.addWidget(delete_btn)
        clear_btn = QPushButton("すべて削除")
        clear_btn.setObjectName("danger_btn")
        clear_btn.clicked.connect(self.clear_all_snapshots)
        row.addWidget(clear_btn)
        layout.addLayout(row)

        self.populate()

    def populate(self):
        self.list_widget.clear()
        for i, snap in enumerate(reversed(self.main_window.page_snapshots)):
            title = snap.get("title", "Untitled")
            url = snap.get("url", "")
            ts = snap.get("timestamp", "")
            marker = ""
            if snap.get("diff_summary", ""):
                marker = " Δ"
            item = QListWidgetItem(f"{ts} | {title}{marker}")
            item.setToolTip(url)
            original_index = len(self.main_window.page_snapshots) - 1 - i
            item.setData(Qt.ItemDataRole.UserRole, original_index)
            self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        else:
            self.update_details()

    def update_details(self, *_args):
        item = self.list_widget.currentItem()
        if not item:
            self.details_label.setText("スナップショットを選択すると本文サイズや差分概要を表示します。")
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(idx, int) or not (0 <= idx < len(self.main_window.page_snapshots)):
            self.details_label.setText("")
            return
        snap = self.main_window.page_snapshots[idx]
        diff_text = str(snap.get("diff_summary", "")).strip() or "差分未計算"
        chars = int(snap.get("content_length", 0) or 0)
        self.details_label.setText(
            f"URL: {snap.get('url', '')}\n"
            f"本文文字数: {chars}  |  差分: {diff_text}"
        )

    def open_selected_snapshot(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(idx, int):
            return
        snap = self.main_window.page_snapshots[idx]
        url = snap.get("url", "")
        if url:
            self.main_window.add_new_tab(QUrl(url), "スナップショット")
            self.accept()

    def compare_selected_snapshot(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int):
            self.main_window.show_snapshot_diff_dialog(snapshot_index=idx)

    def capture_current_page_and_compare(self):
        self.main_window.capture_page_snapshot(compare_existing=True, notify_with_dialog=True)

    def delete_selected_snapshot(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int) and 0 <= idx < len(self.main_window.page_snapshots):
            del self.main_window.page_snapshots[idx]
            self.main_window.save_snapshots()
            self.populate()

    def clear_all_snapshots(self):
        reply = QMessageBox.question(
            self, "スナップショット削除", "保存済みスナップショットをすべて削除しますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.main_window.page_snapshots = []
            self.main_window.save_snapshots()
            self.populate()

# ============================================================
# ワークスペースマネージャー
# ============================================================
class WorkspaceManagerDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("ワークスペース管理")
        self.resize(560, 480)

        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.open_selected_replace)
        self.list_widget.currentItemChanged.connect(self.update_details)
        layout.addWidget(self.list_widget)
        self.details_label = QLabel("")
        self.details_label.setWordWrap(True)
        self.details_label.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(self.details_label)

        row1 = QHBoxLayout()
        open_replace_btn = QPushButton("開く（置き換え）")
        open_replace_btn.clicked.connect(self.open_selected_replace)
        row1.addWidget(open_replace_btn)
        open_append_btn = QPushButton("開く（追加）")
        open_append_btn.setObjectName("secondary_btn")
        open_append_btn.clicked.connect(self.open_selected_append)
        row1.addWidget(open_append_btn)
        refresh_btn = QPushButton("更新")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(self.populate)
        row1.addWidget(refresh_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        save_current_btn = QPushButton("現在を名前付き保存...")
        save_current_btn.clicked.connect(self.save_current_as_workspace)
        row2.addWidget(save_current_btn)
        smart_save_btn = QPushButton("スマート保存")
        smart_save_btn.setObjectName("secondary_btn")
        smart_save_btn.clicked.connect(self.smart_save_current_workspace)
        row2.addWidget(smart_save_btn)
        rename_btn = QPushButton("名前変更")
        rename_btn.setObjectName("secondary_btn")
        rename_btn.clicked.connect(self.rename_selected)
        row2.addWidget(rename_btn)
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("danger_btn")
        delete_btn.clicked.connect(self.delete_selected)
        row2.addWidget(delete_btn)
        layout.addLayout(row2)

        self.populate()

    def populate(self):
        self.list_widget.clear()
        names = sorted(self.main_window.workspaces.keys(), key=lambda n: n.lower())
        for name in names:
            entries = self.main_window._workspace_tabs(name)
            urls = self.main_window._workspace_entry_url_list(entries)
            meta = self.main_window._workspace_meta(name)
            note = str(meta.get("summary", "")).strip()
            suffix = f" | {note}" if note else ""
            item = QListWidgetItem(f"{name} ({len(urls)} タブ){suffix}")
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(self.main_window._workspace_tooltip(name))
            self.list_widget.addItem(item)
        self.update_details()

    def _selected_name(self):
        item = self.list_widget.currentItem()
        if not item:
            return ""
        name = item.data(Qt.ItemDataRole.UserRole)
        return name if isinstance(name, str) else ""

    def open_selected_replace(self):
        name = self._selected_name()
        if not name:
            return
        self.main_window.open_workspace(name, append=False)
        self.accept()

    def open_selected_append(self):
        name = self._selected_name()
        if not name:
            return
        self.main_window.open_workspace(name, append=True)
        self.accept()

    def save_current_as_workspace(self):
        self.main_window.save_current_as_workspace()
        self.populate()

    def smart_save_current_workspace(self):
        self.main_window.save_current_as_workspace(use_smart_name=True)
        self.populate()

    def update_details(self, *_args):
        name = self._selected_name()
        if not name:
            self.details_label.setText("ワークスペースを選択すると概要を表示します。")
            return
        self.details_label.setText(self.main_window._workspace_tooltip(name))

    def rename_selected(self):
        name = self._selected_name()
        if not name:
            return
        new_name, ok = QInputDialog.getText(self, "ワークスペース名変更", "新しい名前:", text=name)
        if not ok:
            return
        new_name = new_name.strip()
        if not new_name or new_name == name:
            return
        if new_name in self.main_window.workspaces:
            QMessageBox.warning(self, "重複", "そのワークスペース名は既に存在します。")
            return
        record = self.main_window.workspaces.pop(name, [])
        self.main_window.workspaces[new_name] = self.main_window._normalize_workspace_record(new_name, record)
        self.main_window.save_workspaces()
        self.populate()

    def delete_selected(self):
        name = self._selected_name()
        if not name:
            return
        reply = QMessageBox.question(
            self, "ワークスペース削除",
            f"ワークスペース '{name}' を削除しますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.main_window.workspaces.pop(name, None)
            self.main_window.save_workspaces()
            self.populate()

# ============================================================
# コマンドパレット
# ============================================================
class SleepingTabsDialog(QDialog):
    def __init__(self, parent, main_window):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("休止中のタブを管理")
        self.resize(720, 420)

        layout = QVBoxLayout(self)
        info = QLabel("現在休止しているタブの確認と復帰ができます。")
        info.setStyleSheet("color:#9aa4b2;")
        layout.addWidget(info)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["タブ", "タイトル", "URL", "休止から"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("更新")
        wake_btn = QPushButton("選択したタブを復帰")
        wake_all_btn = QPushButton("すべて復帰")
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch()
        btn_row.addWidget(wake_btn)
        btn_row.addWidget(wake_all_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        refresh_btn.clicked.connect(self.refresh_table)
        wake_btn.clicked.connect(self._wake_selected)
        wake_all_btn.clicked.connect(self._wake_all)
        close_btn.clicked.connect(self.accept)
        self.table.itemDoubleClicked.connect(lambda *_: self._wake_selected())

        self.refresh_table()

    def refresh_table(self):
        rows = self.main_window._collect_sleeping_tabs()
        self.table.setRowCount(len(rows))
        for row_index, item in enumerate(rows):
            idx_item = QTableWidgetItem(str(item.get("index", "")))
            idx_item.setData(Qt.ItemDataRole.UserRole, int(item.get("index", -1)))
            title_item = QTableWidgetItem(str(item.get("title", "")))
            url_item = QTableWidgetItem(str(item.get("url", "")))
            elapsed_item = QTableWidgetItem(str(item.get("elapsed_label", "")))
            self.table.setItem(row_index, 0, idx_item)
            self.table.setItem(row_index, 1, title_item)
            self.table.setItem(row_index, 2, url_item)
            self.table.setItem(row_index, 3, elapsed_item)
        if rows:
            self.table.selectRow(0)

    def _selected_index(self):
        row = self.table.currentRow()
        if row < 0:
            return -1
        item = self.table.item(row, 0)
        if not item:
            return -1
        try:
            return int(item.data(Qt.ItemDataRole.UserRole))
        except Exception:
            return -1

    def _wake_selected(self):
        index = self._selected_index()
        if index < 0:
            return
        self.main_window.wake_tab_at_index(index)
        self.refresh_table()

    def _wake_all(self):
        self.main_window.wake_all_sleeping_tabs()
        self.refresh_table()


class CommandPaletteDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("コマンドパレット")
        self.resize(760, 600)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("機能検索、URL入力、または :command を実行...")
        layout.addWidget(self.search)
        self.preview_label = QLabel("")
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(self.preview_label)
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self.update_preview)
        layout.addWidget(self.list_widget)
        row = QHBoxLayout()
        open_btn = QPushButton("実行")
        open_btn.clicked.connect(self.execute_selected)
        row.addWidget(open_btn)
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        layout.addLayout(row)
        self.items = []
        self.search.textChanged.connect(self.populate)
        self.search.returnPressed.connect(self.execute_selected)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.execute_selected())
        self.populate("")
        self.search.setFocus()

    def set_items(self, items):
        self.items = items if isinstance(items, list) else []
        self.populate(self.search.text())

    def populate(self, query):
        q = (query or "").strip().lower()
        self.list_widget.clear()
        dynamic_items = self.main_window.build_palette_runtime_items(query)
        for item in dynamic_items + self.items:
            if not isinstance(item, dict):
                continue
            text = str(item.get("label", ""))
            key = str(item.get("search", text)).lower()
            if q and q not in key:
                continue
            lw = QListWidgetItem(text)
            lw.setData(Qt.ItemDataRole.UserRole, item)
            self.list_widget.addItem(lw)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        self.update_preview()

    def update_preview(self, *_args):
        item = self.list_widget.currentItem()
        if not item:
            raw = self.search.text().strip()
            self.preview_label.setText("Enter で上位候補を実行します。" if raw else "よく使う機能、履歴、URL、:command を横断検索します。")
            return
        payload = item.data(Qt.ItemDataRole.UserRole)
        description = ""
        if isinstance(payload, dict):
            description = str(payload.get("description", "")).strip()
            if not description and payload.get("kind") == "command":
                description = f"コマンド実行: {payload.get('command', '')}"
            elif not description and payload.get("kind") == "url":
                description = str(payload.get("url", "")).strip()
            elif not description and payload.get("kind") == "workspace":
                description = self.main_window._workspace_tooltip(str(payload.get("workspace", "")))
        self.preview_label.setText(description or "Enter でこの候補を実行します。")

    def execute_selected(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        payload = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(payload, dict):
            self.main_window.execute_palette_item(payload)
            self.accept()

# ============================================================
# リーディングリスト
# ============================================================
class ReadingListDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("リーディングリスト")
        self.resize(700, 520)
        layout = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("タイトルまたはURLで検索...")
        layout.addWidget(self.filter)
        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)
        row1 = QHBoxLayout()
        open_btn = QPushButton("開く")
        open_btn.clicked.connect(self.open_selected)
        row1.addWidget(open_btn)
        toggle_btn = QPushButton("既読/未読")
        toggle_btn.setObjectName("secondary_btn")
        toggle_btn.clicked.connect(self.toggle_read_state)
        row1.addWidget(toggle_btn)
        priority_btn = QPushButton("優先度+1")
        priority_btn.setObjectName("secondary_btn")
        priority_btn.clicked.connect(self.bump_priority)
        row1.addWidget(priority_btn)
        layout.addLayout(row1)
        row2 = QHBoxLayout()
        remove_btn = QPushButton("削除")
        remove_btn.setObjectName("danger_btn")
        remove_btn.clicked.connect(self.remove_selected)
        row2.addWidget(remove_btn)
        clear_read_btn = QPushButton("既読を一括削除")
        clear_read_btn.setObjectName("secondary_btn")
        clear_read_btn.clicked.connect(self.clear_read_items)
        row2.addWidget(clear_read_btn)
        layout.addLayout(row2)
        self.filter.textChanged.connect(self.populate)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.open_selected())
        self.populate("")

    def populate(self, query):
        q = (query or "").strip().lower()
        self.list_widget.clear()
        indexed = list(enumerate(self.main_window.reading_list))
        indexed.sort(key=lambda x: (x[1].get("is_read", False), -int(x[1].get("priority", 0)), x[1].get("added_at", "")))
        for idx, item in indexed:
            title = str(item.get("title", "Untitled"))
            url = str(item.get("url", ""))
            search = f"{title} {url}".lower()
            if q and q not in search:
                continue
            state = "✓" if item.get("is_read", False) else "•"
            pr = int(item.get("priority", 0))
            lw = QListWidgetItem(f"{state} [P{pr}] {title}")
            lw.setToolTip(url)
            lw.setData(Qt.ItemDataRole.UserRole, idx)
            self.list_widget.addItem(lw)

    def _selected_index(self):
        item = self.list_widget.currentItem()
        if not item:
            return -1
        idx = item.data(Qt.ItemDataRole.UserRole)
        return idx if isinstance(idx, int) else -1

    def open_selected(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.reading_list):
            return
        item = self.main_window.reading_list[idx]
        self.main_window.add_new_tab(QUrl(item.get("url", "")), item.get("title", "Untitled"))
        self.main_window.reading_list[idx]["is_read"] = True
        self.main_window.save_reading_list()
        self.populate(self.filter.text())

    def toggle_read_state(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.reading_list):
            return
        current = bool(self.main_window.reading_list[idx].get("is_read", False))
        self.main_window.reading_list[idx]["is_read"] = not current
        self.main_window.save_reading_list()
        self.populate(self.filter.text())

    def bump_priority(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.reading_list):
            return
        p = int(self.main_window.reading_list[idx].get("priority", 0))
        self.main_window.reading_list[idx]["priority"] = min(p + 1, 9)
        self.main_window.save_reading_list()
        self.populate(self.filter.text())

    def remove_selected(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.reading_list):
            return
        self.main_window.reading_list.pop(idx)
        self.main_window.save_reading_list()
        self.populate(self.filter.text())

    def clear_read_items(self):
        self.main_window.reading_list = [x for x in self.main_window.reading_list if not bool(x.get("is_read", False))]
        self.main_window.save_reading_list()
        self.populate(self.filter.text())

# ============================================================
# ベンチマーク
# ============================================================
class BenchmarkWorker(QThread):
    progress_changed = Signal(int)
    row_ready = Signal(dict)
    completed = Signal(dict)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, owner, tests, repeat, warmup, mode):
        super().__init__(owner)
        self.owner = owner
        self.tests = tests
        self.repeat = int(repeat)
        self.warmup = int(warmup)
        self.mode = str(mode)

    def run(self):
        try:
            weighted_scores = []
            rows_for_report = []
            csv_rows = []
            total_steps = len(self.tests) * (self.repeat + self.warmup)
            done = 0

            for name, fn, weight in self.tests:
                for _ in range(self.warmup):
                    if self.owner._cancel_requested:
                        self.cancelled.emit()
                        return
                    fn()
                    done += 1
                    self.progress_changed.emit(int((done / max(total_steps, 1)) * 100))

                samples = []
                for _ in range(self.repeat):
                    if self.owner._cancel_requested:
                        self.cancelled.emit()
                        return
                    samples.append(fn())
                    done += 1
                    self.progress_changed.emit(int((done / max(total_steps, 1)) * 100))

                ms = self.owner._robust_mean(samples)
                score = self.owner._calc_score(name, ms)
                weighted_scores.append(score * weight)
                grade = self.owner._grade(score)
                min_ms = min(samples) if samples else ms
                max_ms = max(samples) if samples else ms
                sigma = statistics.pstdev(samples) if len(samples) > 1 else 0.0
                stability = self.owner._stability_tag(samples)
                row_payload = {
                    "name": name,
                    "mean_ms": ms,
                    "min_ms": min_ms,
                    "max_ms": max_ms,
                    "sigma": sigma,
                    "score": score,
                    "grade": grade,
                    "stability": stability,
                }
                self.row_ready.emit(row_payload)
                csv_rows.append(row_payload)
                rows_for_report.append(
                    f"{name}: mean={ms:.1f} ms, min={min_ms:.1f}, max={max_ms:.1f}, sigma={sigma:.2f}, score={score}, grade={grade}, stability={stability}"
                )

            total = int(sum(weighted_scores) / max(sum(w for _, _, w in self.tests), 1.0)) if weighted_scores else 0
            total_grade = self.owner._grade(total)
            report = [
                f"VERX Benchmark [{self.mode}]",
                f"CPU: {platform.processor() or 'Unknown CPU'}",
                f"Logical cores: {os.cpu_count() or 1}",
                f"OS: {platform.system()} {platform.release()}",
                f"Total: {total} ({total_grade})",
            ] + rows_for_report

            self.completed.emit({
                "mode": self.mode,
                "total": total,
                "total_grade": total_grade,
                "repeat": self.repeat,
                "warmup": self.warmup,
                "report": "\n".join(report),
                "rows": csv_rows,
            })
        except Exception as e:
            self.failed.emit(str(e))

class BenchmarkDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PCベンチマーク")
        self.resize(860, 620)
        layout = QVBoxLayout(self)

        desc = QLabel("CPU整数/浮動小数点・ハッシュ・JSON・正規表現・圧縮・メモリ帯域・I/O・AST・ソート・差分解析を計測します。")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("プリセット:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Quick", "Standard", "Extreme", "Long"])
        self.mode_combo.setCurrentText("Standard")
        top_row.addWidget(self.mode_combo)
        top_row.addStretch()
        cpu_name = platform.processor() or "Unknown CPU"
        self.info_label = QLabel(f"CPU: {cpu_name} / {os.cpu_count() or 1} logical cores")
        self.info_label.setStyleSheet("color:#a0a0a0;")
        top_row.addWidget(self.info_label)
        layout.addLayout(top_row)
        self.eta_label = QLabel("")
        self.eta_label.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(self.eta_label)
        self.mode_combo.currentTextChanged.connect(self._update_eta)

        self.result_table = QTableWidget()
        self.result_table.setColumnCount(7)
        self.result_table.setHorizontalHeaderLabels(["項目", "平均(ms)", "最速", "最遅", "σ", "スコア", "評価"])
        self.result_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_table.verticalHeader().setVisible(False)
        self.result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, 7):
            self.result_table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.result_table)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        self.summary = QLabel("総合スコア: -")
        self.summary.setStyleSheet("font-size: 11pt; font-weight: bold;")
        layout.addWidget(self.summary)
        self.compare_label = QLabel("比較: -")
        self.compare_label.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(self.compare_label)

        row = QHBoxLayout()
        self.run_btn = QPushButton("実行")
        self.run_btn.clicked.connect(self.run_benchmark)
        row.addWidget(self.run_btn)
        self.cancel_btn = QPushButton("中断")
        self.cancel_btn.setObjectName("secondary_btn")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.request_cancel_benchmark)
        row.addWidget(self.cancel_btn)
        self.copy_btn = QPushButton("結果をコピー")
        self.copy_btn.setObjectName("secondary_btn")
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(self.copy_result_text)
        row.addWidget(self.copy_btn)
        self.export_btn = QPushButton("CSV保存")
        self.export_btn.setObjectName("secondary_btn")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_result_csv)
        row.addWidget(self.export_btn)
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.close)
        row.addWidget(close_btn)
        layout.addLayout(row)
        self.last_report = ""
        self.last_rows = []
        self.last_total_score = 0
        self.last_mode = ""
        self._cancel_requested = False
        self._benchmark_worker = None
        self._bench_mode = None
        self._bench_factor = None
        self._update_eta()

    def reject(self):
        self.close()

    def closeEvent(self, event):
        worker = self._benchmark_worker
        if worker is not None and worker.isRunning():
            self._cancel_requested = True
            self.cancel_btn.setEnabled(False)
            self.compare_label.setText("比較: 中断中...")
            deadline = time.time() + 3.0
            while worker.isRunning() and time.time() < deadline:
                worker.wait(50)
                QApplication.processEvents()
            if worker.isRunning():
                QMessageBox.information(self, "中断中", "ベンチマーク停止待機中です。少し待ってから閉じてください。")
                event.ignore()
                return
        event.accept()

    def request_cancel_benchmark(self):
        self._cancel_requested = True
        self.cancel_btn.setEnabled(False)
        self.compare_label.setText("比較: 中断要求を送信しました...")

    def _set_benchmark_running(self, running):
        self.run_btn.setEnabled(not running)
        self.cancel_btn.setEnabled(running)
        self.mode_combo.setEnabled(not running)
        self.copy_btn.setEnabled(False if running else bool(self.last_report))
        self.export_btn.setEnabled(False if running else bool(self.last_rows))

    def _mode_factor_for(self, mode):
        if mode == "Quick":
            return 1.0
        if mode == "Standard":
            return 2.0
        if mode == "Extreme":
            return 4.0
        if mode == "Long":
            return 7.0
        return 2.0

    def _mode_repeat_for(self, mode):
        if mode == "Quick":
            return 2
        if mode == "Standard":
            return 4
        if mode == "Extreme":
            return 6
        if mode == "Long":
            return 9
        return 4

    def _mode_warmup_for(self, mode):
        if mode == "Quick":
            return 0
        if mode == "Standard":
            return 1
        if mode == "Extreme":
            return 2
        if mode == "Long":
            return 3
        return 1

    def _mode_factor(self):
        if self._bench_factor is not None:
            return float(self._bench_factor)
        return self._mode_factor_for(self.mode_combo.currentText())

    def _mode_repeat(self):
        mode = self._bench_mode if self._bench_mode else self.mode_combo.currentText()
        return self._mode_repeat_for(mode)

    def _mode_warmup(self):
        mode = self._bench_mode if self._bench_mode else self.mode_combo.currentText()
        return self._mode_warmup_for(mode)

    def _update_eta(self):
        mode = self._bench_mode if self._bench_mode else self.mode_combo.currentText()
        eta_map = {
            "Quick": "目安: 15-35秒",
            "Standard": "目安: 40-110秒",
            "Extreme": "目安: 2-6分",
            "Long": "目安: 6-18分",
        }
        self.eta_label.setText(f"実行時間 {eta_map.get(mode, '不明')} / サンプル {self._mode_repeat()} 回")

    def _bench_prime(self):
        start = time.perf_counter()
        limit = int(28000 * self._mode_factor())
        count = 1
        for n in range(3, limit, 2):
            is_prime = True
            r = int(n ** 0.5) + 1
            for d in range(3, r, 2):
                if n % d == 0:
                    is_prime = False
                    break
            if is_prime:
                count += 1
        _ = count
        return (time.perf_counter() - start) * 1000.0

    def _bench_cpu_float(self):
        start = time.perf_counter()
        loops = int(1800000 * self._mode_factor())
        acc = 0.0
        for i in range(1, loops):
            x = (i % 360) * 0.017453292519943295
            acc += math.sin(x) * math.cos(x) + math.sqrt((i % 997) + 1.0)
        _ = acc
        return (time.perf_counter() - start) * 1000.0

    def _bench_hash(self):
        start = time.perf_counter()
        payload = ("verx-benchmark-" * 4096).encode("utf-8")
        loops = int(300 * self._mode_factor())
        for _ in range(loops):
            hashlib.sha256(payload).hexdigest()
        return (time.perf_counter() - start) * 1000.0

    def _bench_hash_mt(self):
        start = time.perf_counter()
        payload = ("verx-benchmark-mt-" * 8192).encode("utf-8")
        loops = max(100, int(220 * self._mode_factor()))
        workers = max(2, min(8, os.cpu_count() or 2))

        def worker():
            h = payload
            for _ in range(loops):
                h = hashlib.sha256(h).digest()
            return h

        threads = []
        for _ in range(workers):
            t = threading.Thread(target=worker)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        return (time.perf_counter() - start) * 1000.0

    def _bench_json(self):
        start = time.perf_counter()
        size = int(7000 * self._mode_factor())
        rounds = max(8, int(15 * self._mode_factor()))
        data = [{"i": i, "v": str(i * 37), "ok": (i % 2 == 0)} for i in range(size)]
        for _ in range(rounds):
            s = json.dumps(data, ensure_ascii=False)
            _ = json.loads(s)
        return (time.perf_counter() - start) * 1000.0

    def _bench_regex(self):
        start = time.perf_counter()
        rounds = max(120, int(220 * self._mode_factor()))
        pattern = re.compile(r"(https?://[^\s]+)|([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
        text = ("contact me at dev@example.com and visit https://verx.local/path?x=1 " * 1600)
        total = 0
        for _ in range(rounds):
            total += len(pattern.findall(text))
        _ = total
        return (time.perf_counter() - start) * 1000.0

    def _bench_compress(self):
        start = time.perf_counter()
        rounds = max(40, int(70 * self._mode_factor()))
        data = ("VERX-COMPRESS-" * 200000).encode("utf-8")
        for _ in range(rounds):
            packed = zlib.compress(data, level=6)
            _ = zlib.decompress(packed)
        return (time.perf_counter() - start) * 1000.0

    def _bench_memory(self):
        start = time.perf_counter()
        size = int(8 * 1024 * 1024 * self._mode_factor())
        rounds = max(4, int(6 * self._mode_factor()))
        src = bytearray(os.urandom(size))
        dst = bytearray(size)
        for _ in range(rounds):
            dst[:] = src
            src, dst = dst, src
        _ = src[0]
        return (time.perf_counter() - start) * 1000.0

    def _bench_io(self):
        start = time.perf_counter()
        loops = max(8, int(14 * self._mode_factor()))
        chunk = os.urandom(1024 * 1024)
        total = 0
        for i in range(loops):
            p = os.path.join(tempfile.gettempdir(), f"verx-bench-{os.getpid()}-{i}.bin")
            with open(p, "wb") as f:
                f.write(chunk)
                f.write(chunk)
            with open(p, "rb") as f:
                total += len(f.read())
                f.seek(0, os.SEEK_SET)
                _ = f.read(4096)
            try:
                os.remove(p)
            except OSError:
                pass
        _ = total
        return (time.perf_counter() - start) * 1000.0

    def _bench_ast(self):
        start = time.perf_counter()
        rounds = max(400, int(900 * self._mode_factor()))
        source = (
            "def f(x):\n"
            "    s = 0\n"
            "    for i in range(200):\n"
            "        s += (x * i) % 17\n"
            "    return s\n"
        )
        for _ in range(rounds):
            node = ast.parse(source, mode="exec")
            compile(node, "<bench>", "exec")
        return (time.perf_counter() - start) * 1000.0

    def _bench_sort(self):
        start = time.perf_counter()
        rounds = max(8, int(16 * self._mode_factor()))
        size = int(12000 * self._mode_factor())
        for _ in range(rounds):
            arr = [random.randint(0, 1_000_000) for _ in range(size)]
            arr.sort()
        return (time.perf_counter() - start) * 1000.0

    def _bench_diff(self):
        start = time.perf_counter()
        rounds = max(35, int(70 * self._mode_factor()))
        left = [f"line-{i}-{(i * 13) % 37}" for i in range(2200)]
        right = [f"line-{i}-{(i * 11) % 43}" for i in range(2200)]
        for _ in range(rounds):
            list(difflib.ndiff(left, right))
        return (time.perf_counter() - start) * 1000.0

    def _calc_score(self, key, ms):
        baseline = {
            "CPU": 1200.0,
            "CPU-FP": 1400.0,
            "HASH": 900.0,
            "HASH-MT": 1200.0,
            "JSON": 1400.0,
            "REGEX": 1100.0,
            "COMP": 1300.0,
            "MEM": 500.0,
            "IO": 1000.0,
            "AST": 800.0,
            "SORT": 1300.0,
            "DIFF": 1200.0,
        }.get(key, 1000.0)
        mode = self.mode_combo.currentText()
        if mode == "Quick":
            baseline *= 0.75
        elif mode == "Extreme":
            baseline *= 1.55
        elif mode == "Long":
            baseline *= 2.1
        raw = (baseline / max(ms, 1.0)) * 1000.0
        return int(max(50.0, raw))

    def _grade(self, score):
        if score >= 22000:
            return "S"
        if score >= 16000:
            return "A"
        if score >= 11000:
            return "B"
        if score >= 7000:
            return "C"
        return "D"

    def _stability_tag(self, samples):
        if len(samples) < 2:
            return "N/A"
        mean = statistics.mean(samples)
        std = statistics.pstdev(samples)
        cv = (std / max(mean, 1e-6))
        if cv < 0.05:
            return "安定"
        if cv < 0.10:
            return "普通"
        return "揺れ大"

    def _robust_mean(self, samples):
        if not samples:
            return 0.0
        if len(samples) <= 3:
            return statistics.mean(samples)
        ordered = sorted(samples)
        trimmed = ordered[1:-1]
        return statistics.mean(trimmed)

    def _benchmark_history_path(self):
        return APP_DB_FILE

    def _load_benchmark_history(self):
        try:
            data = _data_load(
                DATA_KEY_BENCHMARK_HISTORY,
                default=[],
                legacy_path=BENCHMARK_HISTORY_FILE,
            )
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def _save_benchmark_history(self, history):
        try:
            _data_save(
                DATA_KEY_BENCHMARK_HISTORY,
                history[-120:],
                legacy_path=BENCHMARK_HISTORY_FILE,
            )
        except Exception:
            pass

    def copy_result_text(self):
        if self.last_report:
            QApplication.clipboard().setText(self.last_report)

    def export_result_csv(self):
        if not self.last_rows:
            return
        default_name = f"verx-benchmark-{datetime.now().strftime('%Y%m%d%H%M%S')}.csv"
        downloads_path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(downloads_path, default_name)
        save_path, _ = QFileDialog.getSaveFileName(
            self, "ベンチマーク結果をCSV保存", default_path, "CSV Files (*.csv);;All Files (*)"
        )
        if not save_path:
            return
        headers = ["項目", "平均(ms)", "最速(ms)", "最遅(ms)", "σ", "スコア", "評価", "安定性"]
        lines = [",".join(headers)]
        for row in self.last_rows:
            fields = [
                row["name"],
                f"{row['mean_ms']:.1f}",
                f"{row['min_ms']:.1f}",
                f"{row['max_ms']:.1f}",
                f"{row['sigma']:.2f}",
                str(row["score"]),
                row["grade"],
                row["stability"],
            ]
            escaped = []
            for value in fields:
                text = str(value)
                if any(ch in text for ch in [",", "\"", "\n"]):
                    text = "\"" + text.replace("\"", "\"\"") + "\""
                escaped.append(text)
            lines.append(",".join(escaped))
        try:
            with open(save_path, "w", encoding="utf-8-sig", newline="") as f:
                f.write("\n".join(lines))
            QMessageBox.information(self, "保存完了", f"CSVを保存しました:\n{save_path}")
        except Exception as e:
            QMessageBox.warning(self, "保存エラー", f"CSV保存に失敗しました。\n{e}")

    def run_benchmark(self):
        if self._benchmark_worker is not None and self._benchmark_worker.isRunning():
            return
        self._cancel_requested = False
        self._set_benchmark_running(True)
        self.result_table.setRowCount(0)
        self.progress.setValue(0)
        self.compare_label.setText("比較: 計測中...")
        self.summary.setText("総合スコア: -")
        self.last_report = ""
        self.last_rows = []

        self._bench_mode = self.mode_combo.currentText()
        self._bench_factor = self._mode_factor_for(self._bench_mode)
        repeat = self._mode_repeat_for(self._bench_mode)
        warmup = self._mode_warmup_for(self._bench_mode)
        tests = [
            ("CPU", self._bench_prime, 1.4),
            ("CPU-FP", self._bench_cpu_float, 1.2),
            ("HASH", self._bench_hash, 1.0),
            ("HASH-MT", self._bench_hash_mt, 1.2),
            ("JSON", self._bench_json, 1.0),
            ("REGEX", self._bench_regex, 0.8),
            ("COMP", self._bench_compress, 1.0),
            ("MEM", self._bench_memory, 1.1),
            ("IO", self._bench_io, 1.0),
            ("AST", self._bench_ast, 0.9),
            ("SORT", self._bench_sort, 1.0),
            ("DIFF", self._bench_diff, 0.9),
        ]

        self._benchmark_worker = BenchmarkWorker(self, tests, repeat, warmup, self._bench_mode)
        self._benchmark_worker.progress_changed.connect(self._on_benchmark_progress)
        self._benchmark_worker.row_ready.connect(self._on_benchmark_row_ready)
        self._benchmark_worker.completed.connect(self._on_benchmark_completed)
        self._benchmark_worker.cancelled.connect(self._on_benchmark_cancelled)
        self._benchmark_worker.failed.connect(self._on_benchmark_failed)
        self._benchmark_worker.start()

    def _on_benchmark_progress(self, value):
        self.progress.setValue(max(0, min(100, int(value))))

    def _on_benchmark_row_ready(self, row):
        row_index = self.result_table.rowCount()
        self.result_table.insertRow(row_index)
        self.result_table.setItem(row_index, 0, QTableWidgetItem(str(row.get("name", ""))))
        self.result_table.setItem(row_index, 1, QTableWidgetItem(f"{float(row.get('mean_ms', 0.0)):.1f}"))
        self.result_table.setItem(row_index, 2, QTableWidgetItem(f"{float(row.get('min_ms', 0.0)):.1f}"))
        self.result_table.setItem(row_index, 3, QTableWidgetItem(f"{float(row.get('max_ms', 0.0)):.1f}"))
        self.result_table.setItem(row_index, 4, QTableWidgetItem(f"{float(row.get('sigma', 0.0)):.2f}"))
        self.result_table.setItem(row_index, 5, QTableWidgetItem(str(int(row.get("score", 0)))))
        self.result_table.setItem(
            row_index,
            6,
            QTableWidgetItem(f"{row.get('grade', '')} / {row.get('stability', '')}")
        )

    def _finalize_benchmark_run(self):
        self._set_benchmark_running(False)
        self._bench_factor = None
        self._bench_mode = None
        if self._benchmark_worker is not None:
            self._benchmark_worker.deleteLater()
            self._benchmark_worker = None

    def _on_benchmark_cancelled(self):
        self.compare_label.setText("比較: ユーザーにより中断")
        self.summary.setText("総合スコア: - (中断)")
        self._finalize_benchmark_run()

    def _on_benchmark_failed(self, message):
        self.compare_label.setText("比較: 実行エラー")
        self.summary.setText("総合スコア: - (失敗)")
        QMessageBox.warning(self, "ベンチマークエラー", f"実行中にエラーが発生しました。\n{message}")
        self._finalize_benchmark_run()

    def _on_benchmark_completed(self, payload):
        total = int(payload.get("total", 0))
        total_grade = str(payload.get("total_grade", "D"))
        repeat = int(payload.get("repeat", 0))
        warmup = int(payload.get("warmup", 0))
        mode = str(payload.get("mode", ""))
        rows = payload.get("rows", [])
        if not isinstance(rows, list):
            rows = []
        self.summary.setText(f"総合スコア: {total} ({total_grade}) / repeat={repeat}, warmup={warmup}")
        self.last_total_score = total
        self.last_mode = mode

        history = self._load_benchmark_history()
        same_mode = [h for h in history if str(h.get("mode", "")) == self.last_mode]
        prev = same_mode[-1] if same_mode else (history[-1] if history else None)
        if prev and isinstance(prev.get("total"), int):
            delta = total - int(prev.get("total", 0))
            sign = "+" if delta >= 0 else ""
            self.compare_label.setText(f"比較: 前回 {prev.get('total')} から {sign}{delta} ({self.last_mode})")
        else:
            self.compare_label.setText(f"比較: 初回計測 ({self.last_mode})")

        history.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "mode": self.last_mode,
            "total": total,
            "grade": total_grade,
            "rows": rows,
        })
        self._save_benchmark_history(history)

        self.last_rows = rows
        self.last_report = str(payload.get("report", ""))
        self._finalize_benchmark_run()

# ============================================================
# 設定ダイアログ
# ============================================================
class StartupSplashCustomDialog(QDialog):
    def __init__(self, parent=None, custom=None):
        super().__init__(parent)
        self.setWindowTitle("Custom スプラッシュ設定")
        self.resize(560, 540)
        self.custom = sanitize_startup_splash_custom(custom or {})

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setContentsMargins(8, 8, 8, 8)
        form.setSpacing(8)
        layout.addLayout(form)

        self.color_previews = {}
        for key, label in (
            ("bg_color", "背景色"),
            ("border_color", "枠線色"),
            ("title_color", "タイトル色"),
            ("message_color", "メッセージ色"),
            ("progress_bg_color", "進捗背景色"),
            ("progress_chunk_color", "進捗バー色"),
        ):
            row = QHBoxLayout()
            preview = QLabel("  ")
            preview.setFixedWidth(44)
            preview.setStyleSheet("border:1px solid #666; border-radius:4px;")
            btn = QPushButton("選択")
            btn.setObjectName("secondary_btn")
            btn.clicked.connect(lambda _, k=key: self.pick_color(k))
            row.addWidget(preview)
            row.addWidget(btn)
            row.addStretch()
            holder = QWidget()
            holder.setLayout(row)
            form.addRow(label + ":", holder)
            self.color_previews[key] = preview

        self.font_spins = {}
        for key, label, lo, hi in (
            ("header_font_size", "ヘッダー文字サイズ", 7, 24),
            ("title_font_size", "タイトル文字サイズ", 12, 48),
            ("message_font_size", "メッセージ文字サイズ", 7, 24),
        ):
            spin = QSpinBox()
            spin.setRange(lo, hi)
            spin.setValue(int(self.custom.get(key, lo)))
            spin.valueChanged.connect(self.update_preview)
            form.addRow(label + ":", spin)
            self.font_spins[key] = spin

        self.header_text_input = QLineEdit(str(self.custom.get("header_text", "CUSTOM BOOT")))
        self.title_text_input = QLineEdit(str(self.custom.get("title_text", "VERX")))
        self.header_text_input.textChanged.connect(self.update_preview)
        self.title_text_input.textChanged.connect(self.update_preview)
        form.addRow("ヘッダーテキスト:", self.header_text_input)
        form.addRow("タイトルテキスト:", self.title_text_input)

        reset_row = QHBoxLayout()
        reset_btn = QPushButton("デフォルトに戻す")
        reset_btn.setObjectName("secondary_btn")
        reset_btn.clicked.connect(self.reset_defaults)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch()
        reset_holder = QWidget()
        reset_holder.setLayout(reset_row)
        form.addRow("", reset_holder)

        self.preview = QFrame()
        self.preview.setObjectName("startupSplashPreview")
        self.preview.setFixedHeight(130)
        p_layout = QVBoxLayout(self.preview)
        p_layout.setContentsMargins(10, 8, 10, 8)
        p_layout.setSpacing(4)
        self.preview_header = QLabel("")
        self.preview_title = QLabel("")
        self.preview_message = QLabel("起動準備中...")
        self.preview_progress = QProgressBar()
        self.preview_progress.setRange(0, 100)
        self.preview_progress.setValue(68)
        self.preview_progress.setFormat("%p%")
        p_layout.addWidget(self.preview_header)
        p_layout.addWidget(self.preview_title)
        p_layout.addWidget(self.preview_message)
        p_layout.addWidget(self.preview_progress)
        layout.addWidget(self.preview)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.update_preview()

    def pick_color(self, key):
        current = self.custom.get(key, "#ffffff")
        color = QColorDialog.getColor(QColor(current), self, "スプラッシュ色を選択")
        if not color.isValid():
            return
        self.custom[key] = color.name()
        self.update_preview()

    def reset_defaults(self):
        self.custom = default_startup_splash_custom()
        self.update_preview()

    def update_preview(self):
        for key, spin in self.font_spins.items():
            self.custom[key] = int(spin.value())
        self.custom["header_text"] = self.header_text_input.text()
        self.custom["title_text"] = self.title_text_input.text()
        for key in self.color_previews.keys():
            self.custom[key] = _normalize_hex_color(self.custom.get(key))

        cfg = sanitize_startup_splash_custom(self.custom)
        self.custom = cfg
        for key, spin in self.font_spins.items():
            if spin.value() != int(cfg[key]):
                spin.blockSignals(True)
                spin.setValue(int(cfg[key]))
                spin.blockSignals(False)
        if self.header_text_input.text() != cfg["header_text"]:
            self.header_text_input.blockSignals(True)
            self.header_text_input.setText(cfg["header_text"])
            self.header_text_input.blockSignals(False)
        if self.title_text_input.text() != cfg["title_text"]:
            self.title_text_input.blockSignals(True)
            self.title_text_input.setText(cfg["title_text"])
            self.title_text_input.blockSignals(False)

        for key, preview in self.color_previews.items():
            preview.setStyleSheet(f"background:{cfg[key]}; border:1px solid #666; border-radius:4px;")

        self.preview_header.setText(cfg["header_text"])
        self.preview_title.setText(cfg["title_text"])
        self.preview_header.setStyleSheet(f"font-size: {cfg['header_font_size']}pt; color: {cfg['message_color']};")
        self.preview_title.setStyleSheet(f"font-size: {cfg['title_font_size']}px; font-weight:700; color: {cfg['title_color']};")
        self.preview_message.setStyleSheet(f"font-size: {cfg['message_font_size']}pt; color: {cfg['message_color']};")
        self.preview.setStyleSheet(
            f"""
            QFrame#startupSplashPreview {{ background-color: {cfg['bg_color']}; border: 1px solid {cfg['border_color']}; border-radius: 6px; }}
            QProgressBar {{ border: 1px solid {cfg['border_color']}; border-radius: 3px; background-color: {cfg['progress_bg_color']}; color: {cfg['title_color']}; text-align: center; height: 12px; }}
            QProgressBar::chunk {{ background-color: {cfg['progress_chunk_color']}; border-radius: 2px; }}
            """
        )

    def get_custom(self):
        return sanitize_startup_splash_custom(self.custom)


class SettingsDialog(QDialog):
    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self.language = settings.get('language', 'ja') if settings else 'ja'
        self.setWindowTitle(i18n_text(self.language, "settings_title", "設定"))
        self.resize(650, 500)
        self.settings = settings if settings else {}

        self.layout = QVBoxLayout(self)
        tab_widget = QTabWidget(self)
        self.tab_widget = tab_widget
        self.layout.addWidget(tab_widget)

        general_tab = QWidget()
        appearance_tab = QWidget()
        adblock_tab_page = QWidget()
        privacy_tab = QWidget()
        mouse_gesture_tab = QWidget()
        tools_tab = QWidget()
        release_notes_tab = QWidget()
        about_tab_page = QWidget()

        tab_widget.addTab(general_tab, i18n_text(self.language, "tab_general", "一般"))
        tab_widget.addTab(appearance_tab, i18n_text(self.language, "tab_appearance", "表示"))
        tab_widget.addTab(adblock_tab_page, i18n_text(self.language, "tab_adblock", "広告ブロック"))
        tab_widget.addTab(privacy_tab, i18n_text(self.language, "tab_privacy", "プライバシー"))
        tab_widget.addTab(mouse_gesture_tab, "マウスジェスチャー")
        tab_widget.addTab(tools_tab, i18n_text(self.language, "tab_tools", "ツール"))
        tab_widget.addTab(release_notes_tab, i18n_text(self.language, "tab_new_features", "新機能一覧"))
        self.about_tab_index = tab_widget.addTab(about_tab_page, i18n_text(self.language, "tab_about", "VERXについて"))

        # --- General Tab ---
        general_layout = QFormLayout(general_tab)
        general_layout.setContentsMargins(15, 15, 15, 15)
        general_layout.setSpacing(12)
        self.new_tab_url_input = QLineEdit(self.settings.get('new_tab_url', DEFAULT_URL))
        self.new_tab_url_input.setPlaceholderText("例: https://www.google.com")
        general_layout.addRow(i18n_text(self.language, "label_new_tab_url", "新規タブURL:"), self.new_tab_url_input)

        self.search_engine_combo = QComboBox()
        self.search_engine_combo.addItems(["Google", "DuckDuckGo", "Bing", "Yahoo", "Yahoo Japan"])
        search_engine = self.settings.get('search_engine', 'Google')
        idx = self.search_engine_combo.findText(search_engine)
        if idx >= 0:
            self.search_engine_combo.setCurrentIndex(idx)
        general_layout.addRow(i18n_text(self.language, "label_search_engine", "検索エンジン:"), self.search_engine_combo)

        self.language_combo = QComboBox()
        self.language_combo.addItems(["日本語", "English"])
        self.language_combo.setCurrentIndex(0 if self.language == "ja" else 1)
        general_layout.addRow(i18n_text(self.language, "label_language", "表示言語:"), self.language_combo)
        language_note = QLabel(i18n_text(self.language, "label_language_note", "※言語変更は再起動後に完全反映されます。"))
        language_note.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        general_layout.addRow("", language_note)

        self.restore_session_checkbox = QCheckBox(i18n_text(self.language, "label_restore_session", "起動時に前回セッションを復元する"))
        self.restore_session_checkbox.setChecked(self.settings.get('restore_session', True))
        general_layout.addRow("", self.restore_session_checkbox)

        self.show_status_bar_checkbox = QCheckBox(i18n_text(self.language, "label_show_status", "ステータスバーを表示する"))
        self.show_status_bar_checkbox.setChecked(self.settings.get('show_status_bar', True))
        general_layout.addRow("", self.show_status_bar_checkbox)

        tab_sleep_group = QGroupBox("タブ自動休止")
        tab_sleep_layout = QFormLayout(tab_sleep_group)
        self.tab_sleep_enabled_checkbox = QCheckBox("一定時間非アクティブなタブを自動で休止する")
        self.tab_sleep_enabled_checkbox.setChecked(self.settings.get('tab_sleep_enabled', True))
        tab_sleep_layout.addRow("", self.tab_sleep_enabled_checkbox)
        self.tab_sleep_minutes_spin = QSpinBox()
        self.tab_sleep_minutes_spin.setRange(2, 240)
        self.tab_sleep_minutes_spin.setSuffix("分")
        self.tab_sleep_minutes_spin.setValue(max(2, min(240, int(self.settings.get('tab_sleep_minutes', 25)))))
        tab_sleep_layout.addRow("休止までの時間:", self.tab_sleep_minutes_spin)
        self.tab_sleep_exclude_pinned_checkbox = QCheckBox("ピン留めタブは自動休止しない")
        self.tab_sleep_exclude_pinned_checkbox.setChecked(self.settings.get('tab_sleep_exclude_pinned', True))
        tab_sleep_layout.addRow("", self.tab_sleep_exclude_pinned_checkbox)
        self.tab_sleep_show_thumbnail_checkbox = QCheckBox("休止中のタブにサムネイルを表示")
        self.tab_sleep_show_thumbnail_checkbox.setChecked(self.settings.get('tab_sleep_show_thumbnail', True))
        tab_sleep_layout.addRow("", self.tab_sleep_show_thumbnail_checkbox)
        general_layout.addRow(tab_sleep_group)

        self.startup_splash_style_combo = QComboBox()
        self.startup_splash_style_combo.addItem("Studio Nosa", "studio_nosa")
        self.startup_splash_style_combo.addItem("Classic", "classic")
        self.startup_splash_style_combo.addItem("Minimal", "minimal")
        self.startup_splash_style_combo.addItem("Neon", "neon")
        self.startup_splash_style_combo.addItem("Sunrise", "sunrise")
        self.startup_splash_style_combo.addItem("Mono", "mono")
        self.startup_splash_style_combo.addItem("Custom", "custom")
        self.startup_splash_style_combo.addItem("なし", "none")
        splash_style = normalize_startup_splash_style(self.settings.get("startup_splash_style", "studio_nosa"))
        splash_index = self.startup_splash_style_combo.findData(splash_style)
        if splash_index >= 0:
            self.startup_splash_style_combo.setCurrentIndex(splash_index)
        general_layout.addRow("起動スプラッシュ:", self.startup_splash_style_combo)
        self.startup_splash_custom = sanitize_startup_splash_custom(
            self.settings.get("startup_splash_custom", {})
        )
        self.startup_splash_custom_button = QPushButton("Custom設定を開く...")
        self.startup_splash_custom_button.setObjectName("secondary_btn")
        self.startup_splash_custom_button.clicked.connect(self.open_startup_splash_custom_dialog)
        general_layout.addRow("", self.startup_splash_custom_button)
        self.startup_splash_style_combo.currentIndexChanged.connect(self.update_startup_splash_custom_visibility)
        self.update_startup_splash_custom_visibility()
        splash_note = QLabel("※次回起動時に反映されます。")
        splash_note.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        general_layout.addRow("", splash_note)

        # --- Appearance Tab ---
        appearance_layout = QVBoxLayout(appearance_tab)
        appearance_layout.setContentsMargins(15, 15, 15, 15)
        appearance_layout.setSpacing(12)

        theme_group = QGroupBox(i18n_text(self.language, "label_theme_group", "テーマ"))
        theme_layout = QVBoxLayout(theme_group)

        self.theme_group = QButtonGroup()
        self.dark_radio = QRadioButton(i18n_text(self.language, "label_dark_mode", "ダークモード"))
        self.light_radio = QRadioButton(i18n_text(self.language, "label_light_mode", "ライトモード"))
        self.dark_radio.setChecked(self.settings.get('theme', 'dark') == 'dark')
        self.light_radio.setChecked(self.settings.get('theme', 'dark') == 'light')
        self.theme_group.addButton(self.dark_radio, 0)
        self.theme_group.addButton(self.light_radio, 1)
        theme_layout.addWidget(self.dark_radio)
        theme_layout.addWidget(self.light_radio)
        self.accent_color = _normalize_hex_color(self.settings.get('accent_color', '#af52de'))
        accent_row = QHBoxLayout()
        self.accent_preview = QLabel("  ")
        self.accent_preview.setFixedWidth(44)
        self.accent_preview.setStyleSheet(f"background:{self.accent_color}; border:1px solid #666; border-radius:4px;")
        self.accent_button = QPushButton(i18n_text(self.language, "btn_pick_accent", "アクセントカラーを選択"))
        self.accent_button.setObjectName("secondary_btn")
        self.accent_button.clicked.connect(self.pick_accent_color)
        accent_row.addWidget(self.accent_preview)
        accent_row.addWidget(self.accent_button)
        accent_row.addStretch()
        theme_layout.addLayout(accent_row)
        accent_note = QLabel(i18n_text(self.language, "label_accent_note", "※アクセントカラーの変更は再起動後に完全反映されます。"))
        accent_note.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        theme_layout.addWidget(accent_note)
        appearance_layout.addWidget(theme_group)

        font_group = QGroupBox(i18n_text(self.language, "label_font_group", "フォントサイズ"))
        font_layout = QFormLayout(font_group)
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(8, 24)
        self.font_size_spin.setValue(self.settings.get('font_size', 10))
        self.font_size_spin.setSuffix("pt")
        font_layout.addRow(i18n_text(self.language, "label_ui_font_size", "UIフォントサイズ:"), self.font_size_spin)
        appearance_layout.addWidget(font_group)

        tab_group = QGroupBox(i18n_text(self.language, "label_tab_group", "タブ設定"))
        tab_layout = QFormLayout(tab_group)
        self.max_tab_width_spin = QSpinBox()
        self.max_tab_width_spin.setRange(80, 400)
        self.max_tab_width_spin.setValue(self.settings.get('max_tab_width', 200))
        self.max_tab_width_spin.setSuffix("px")
        tab_layout.addRow(i18n_text(self.language, "label_tab_width", "タブ最大幅:"), self.max_tab_width_spin)
        self.tab_bar_position_combo = QComboBox()
        self.tab_bar_position_combo.addItems([
            i18n_text(self.language, "tab_pos_top", "上"),
            i18n_text(self.language, "tab_pos_left", "左"),
            i18n_text(self.language, "tab_pos_right", "右"),
            i18n_text(self.language, "tab_pos_bottom", "下"),
        ])
        tab_pos = self.settings.get('tab_bar_position', 'top')
        tab_pos_index = {'top': 0, 'left': 1, 'right': 2, 'bottom': 3}.get(tab_pos, 0)
        self.tab_bar_position_combo.setCurrentIndex(tab_pos_index)
        tab_layout.addRow(i18n_text(self.language, "label_tab_position", "タブバー位置:"), self.tab_bar_position_combo)
        appearance_layout.addWidget(tab_group)
        appearance_layout.addStretch()

        # --- Ad Blocker Tab ---
        adblock_page_layout = QVBoxLayout(adblock_tab_page)
        adblock_page_layout.setContentsMargins(0, 0, 0, 0)
        adblock_scroll = QScrollArea()
        adblock_scroll.setWidgetResizable(True)
        adblock_scroll.setFrameShape(QFrame.Shape.NoFrame)
        adblock_page_layout.addWidget(adblock_scroll)

        adblock_content = QWidget()
        adblock_scroll.setWidget(adblock_content)
        adblock_layout = QVBoxLayout(adblock_content)
        adblock_layout.setContentsMargins(15, 15, 15, 15)

        self.adblock_enabled_checkbox = QCheckBox("広告ブロッカーを有効化")
        self.adblock_enabled_checkbox.setChecked(self.settings.get('adblock_enabled', True))
        adblock_layout.addWidget(self.adblock_enabled_checkbox)

        list_group = QGroupBox("ブロックリストURL（1行に1つ）")
        list_layout = QVBoxLayout(list_group)
        self.blocklist_editor = QTextEdit()
        self.blocklist_editor.setPlainText("\n".join(self.settings.get('adblock_lists', [])))
        list_layout.addWidget(self.blocklist_editor)
        adblock_layout.addWidget(list_group)

        # --- Privacy Tab ---
        privacy_layout = QVBoxLayout(privacy_tab)
        privacy_layout.setContentsMargins(15, 15, 15, 15)
        privacy_layout.setSpacing(12)

        self.do_not_track_checkbox = QCheckBox("'Do Not Track' ヘッダーを送信")
        self.do_not_track_checkbox.setChecked(self.settings.get('do_not_track', False))
        privacy_layout.addWidget(self.do_not_track_checkbox)

        self.javascript_enabled_checkbox = QCheckBox("JavaScriptを有効化")
        self.javascript_enabled_checkbox.setChecked(self.settings.get('javascript_enabled', True))
        privacy_layout.addWidget(self.javascript_enabled_checkbox)

        self.user_agent_mode_combo = QComboBox()
        for mode_key, pair in USER_AGENT_PRESETS.items():
            self.user_agent_mode_combo.addItem(pair[0], mode_key)
        ua_mode = normalize_user_agent_mode(self.settings.get('user_agent_mode', 'default'))
        ua_idx = self.user_agent_mode_combo.findData(ua_mode)
        if ua_idx >= 0:
            self.user_agent_mode_combo.setCurrentIndex(ua_idx)
        privacy_layout.addWidget(QLabel("User-Agentモード"))
        privacy_layout.addWidget(self.user_agent_mode_combo)

        self.user_agent_custom_input = QLineEdit(
            sanitize_custom_user_agent(self.settings.get('user_agent_custom', ''))
        )
        self.user_agent_custom_input.setPlaceholderText("例: Mozilla/5.0 ...")
        privacy_layout.addWidget(QLabel("カスタムUser-Agent"))
        privacy_layout.addWidget(self.user_agent_custom_input)
        self.user_agent_mode_combo.currentIndexChanged.connect(self.update_user_agent_custom_visibility)
        self.update_user_agent_custom_visibility()

        clear_group = QGroupBox("閲覧データの削除")
        clear_layout = QVBoxLayout(clear_group)
        clear_cookies_btn = QPushButton("Cookieを削除")
        clear_cookies_btn.setObjectName("secondary_btn")
        clear_cookies_btn.clicked.connect(self.clear_cookies)
        clear_layout.addWidget(clear_cookies_btn)
        privacy_layout.addWidget(clear_group)
        privacy_layout.addStretch()

        # --- Mouse Gestures Tab ---
        mouse_gesture_layout = QVBoxLayout(mouse_gesture_tab)
        mouse_gesture_layout.setContentsMargins(15, 15, 15, 15)
        mouse_gesture_layout.setSpacing(12)

        gesture_intro = QLabel(
            "右クリックを押したまま方向へドラッグして実行するマウスジェスチャーを設定します。"
        )
        gesture_intro.setWordWrap(True)
        mouse_gesture_layout.addWidget(gesture_intro)

        self.mouse_gestures_enabled_checkbox = QCheckBox("右クリックドラッグのマウスジェスチャーを有効化")
        self.mouse_gestures_enabled_checkbox.setChecked(self.settings.get('mouse_gestures_enabled', True))
        mouse_gesture_layout.addWidget(self.mouse_gestures_enabled_checkbox)

        gesture_hint = QLabel("使える方向: L=左 / R=右 / U=上 / D=下  例: `L`, `DR`, `UDL`")
        gesture_hint.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        mouse_gesture_layout.addWidget(gesture_hint)

        bindings_group = QGroupBox("割り当て一覧")
        bindings_layout = QFormLayout(bindings_group)
        self.mouse_gesture_action_combos = []
        self.mouse_gesture_inputs = []
        slot_count = max(8, len(DEFAULT_MOUSE_GESTURE_BINDINGS))
        for idx in range(slot_count):
            action_combo = QComboBox()
            action_combo.addItem("未使用", "")
            for action_key, meta in MOUSE_GESTURE_ACTIONS.items():
                action_combo.addItem(f"{meta['label']} - {meta['description']}", action_key)
            gesture_input = QLineEdit()
            gesture_input.setPlaceholderText("例: L / DR / UDL")
            gesture_input.setMaxLength(12)
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)
            row_layout.addWidget(action_combo, 3)
            row_layout.addWidget(gesture_input, 2)
            bindings_layout.addRow(f"スロット {idx + 1}:", row)
            self.mouse_gesture_action_combos.append(action_combo)
            self.mouse_gesture_inputs.append(gesture_input)
        self.set_mouse_gesture_bindings_for_ui(
            sanitize_mouse_gesture_bindings(self.settings.get('mouse_gesture_bindings', DEFAULT_MOUSE_GESTURE_BINDINGS))
        )
        mouse_gesture_layout.addWidget(bindings_group)

        mouse_gesture_btn_row = QHBoxLayout()
        default_gesture_btn = QPushButton("デフォルトに戻す")
        default_gesture_btn.setObjectName("secondary_btn")
        default_gesture_btn.clicked.connect(self.reset_mouse_gesture_bindings_to_default)
        clear_gesture_btn = QPushButton("割り当てをクリア")
        clear_gesture_btn.setObjectName("secondary_btn")
        clear_gesture_btn.clicked.connect(self.clear_mouse_gesture_bindings)
        mouse_gesture_btn_row.addWidget(default_gesture_btn)
        mouse_gesture_btn_row.addWidget(clear_gesture_btn)
        mouse_gesture_btn_row.addStretch()
        mouse_gesture_layout.addLayout(mouse_gesture_btn_row)
        mouse_gesture_layout.addStretch()

        # --- Tools Tab ---
        tools_layout = QVBoxLayout(tools_tab)
        tools_layout.setContentsMargins(15, 15, 15, 15)
        tools_layout.setSpacing(10)
        tool_flags = self.settings.get('tool_feature_flags', {})

        self.tools_hub_checkbox = QCheckBox("Tools Hubを有効化")
        self.tools_hub_checkbox.setChecked(tool_flags.get('tools_hub', True))
        tools_layout.addWidget(self.tools_hub_checkbox)

        self.tab_manager_checkbox = QCheckBox("タブマネージャーを有効化")
        self.tab_manager_checkbox.setChecked(tool_flags.get('tab_manager', True))
        tools_layout.addWidget(self.tab_manager_checkbox)

        self.reader_mode_checkbox = QCheckBox("リーダーモードを有効化")
        self.reader_mode_checkbox.setChecked(tool_flags.get('reader_mode', True))
        tools_layout.addWidget(self.reader_mode_checkbox)

        self.snapshots_checkbox = QCheckBox("スナップショットを有効化")
        self.snapshots_checkbox.setChecked(tool_flags.get('snapshots', True))
        tools_layout.addWidget(self.snapshots_checkbox)

        self.workspace_tools_checkbox = QCheckBox("ワークスペース機能を有効化")
        self.workspace_tools_checkbox.setChecked(tool_flags.get('workspace_tools', True))
        tools_layout.addWidget(self.workspace_tools_checkbox)

        self.page_export_checkbox = QCheckBox("ページ出力機能を有効化（スクリーンショット / HTML / PDF / ソース）")
        self.page_export_checkbox.setChecked(tool_flags.get('page_export', True))
        tools_layout.addWidget(self.page_export_checkbox)

        self.dev_tools_checkbox = QCheckBox("開発者ツールを有効化")
        self.dev_tools_checkbox.setChecked(tool_flags.get('dev_tools', True))
        tools_layout.addWidget(self.dev_tools_checkbox)

        self.translate_checkbox = QCheckBox("翻訳機能を有効化")
        self.translate_checkbox.setChecked(tool_flags.get('translate', True))
        tools_layout.addWidget(self.translate_checkbox)

        self.bulk_tab_tools_checkbox = QCheckBox("一括タブ機能を有効化（自動更新 / 全再読み込み / 全ミュート）")
        self.bulk_tab_tools_checkbox.setChecked(tool_flags.get('bulk_tab_tools', True))
        tools_layout.addWidget(self.bulk_tab_tools_checkbox)

        self.url_commands_checkbox = QCheckBox("URLコマンドを有効化（:command）")
        self.url_commands_checkbox.setChecked(tool_flags.get('url_commands', True))
        tools_layout.addWidget(self.url_commands_checkbox)

        self.benchmark_tools_checkbox = QCheckBox("ベンチマーク機能を有効化")
        self.benchmark_tools_checkbox.setChecked(tool_flags.get('benchmark_tools', True))
        tools_layout.addWidget(self.benchmark_tools_checkbox)

        self.bulk_url_tools_checkbox = QCheckBox("バルクURLオープナーを有効化")
        self.bulk_url_tools_checkbox.setChecked(tool_flags.get('bulk_url_tools', True))
        tools_layout.addWidget(self.bulk_url_tools_checkbox)

        self.tab_health_tools_checkbox = QCheckBox("タブ健全性レポートを有効化")
        self.tab_health_tools_checkbox.setChecked(tool_flags.get('tab_health_tools', True))
        tools_layout.addWidget(self.tab_health_tools_checkbox)

        self.reading_insight_tools_checkbox = QCheckBox("読了時間インサイトを有効化")
        self.reading_insight_tools_checkbox.setChecked(tool_flags.get('reading_insight_tools', True))
        tools_layout.addWidget(self.reading_insight_tools_checkbox)

        self.session_insight_tools_checkbox = QCheckBox("セッション分析レポートを有効化")
        self.session_insight_tools_checkbox.setChecked(tool_flags.get('session_insight_tools', True))
        tools_layout.addWidget(self.session_insight_tools_checkbox)

        self.tab_automation_tools_checkbox = QCheckBox("タブ自動化機能を有効化（重複整理 / ルーレット / フォーカス）")
        self.tab_automation_tools_checkbox.setChecked(tool_flags.get('tab_automation_tools', True))
        tools_layout.addWidget(self.tab_automation_tools_checkbox)

        self.command_palette_tools_checkbox = QCheckBox("コマンドパレットを有効化")
        self.command_palette_tools_checkbox.setChecked(tool_flags.get('command_palette_tools', True))
        tools_layout.addWidget(self.command_palette_tools_checkbox)

        self.reading_list_tools_checkbox = QCheckBox("リーディングリスト機能を有効化")
        self.reading_list_tools_checkbox.setChecked(tool_flags.get('reading_list_tools', True))
        tools_layout.addWidget(self.reading_list_tools_checkbox)

        self.home_customize_tools_checkbox = QCheckBox("ホームカスタマイズ機能を有効化")
        self.home_customize_tools_checkbox.setChecked(tool_flags.get('home_customize_tools', True))
        tools_layout.addWidget(self.home_customize_tools_checkbox)

        self.download_sort_tools_checkbox = QCheckBox("ダウンロード自動仕分け設定を有効化")
        self.download_sort_tools_checkbox.setChecked(tool_flags.get('download_sort_tools', True))
        tools_layout.addWidget(self.download_sort_tools_checkbox)

        self.duplicate_tab_tools_checkbox = QCheckBox("タブ複製機能を有効化")
        self.duplicate_tab_tools_checkbox.setChecked(tool_flags.get('duplicate_tab_tools', True))
        tools_layout.addWidget(self.duplicate_tab_tools_checkbox)

        self.stock_tools_checkbox = QCheckBox("株価表示ツールを有効化")
        self.stock_tools_checkbox.setChecked(tool_flags.get('stock_tools', True))
        tools_layout.addWidget(self.stock_tools_checkbox)
        tools_layout.addStretch()

        # --- New Features Tab ---
        release_layout = QVBoxLayout(release_notes_tab)
        release_layout.setContentsMargins(0, 0, 0, 0)
        release_scroll = QScrollArea()
        release_scroll.setWidgetResizable(True)
        release_scroll.setFrameShape(QFrame.Shape.NoFrame)
        release_layout.addWidget(release_scroll)

        release_content = QWidget()
        release_scroll.setWidget(release_content)
        release_content_layout = QVBoxLayout(release_content)
        release_content_layout.setContentsMargins(15, 15, 15, 15)
        release_content_layout.setSpacing(12)

        today_group = QGroupBox("最近の実装・強化一覧")
        today_layout = QVBoxLayout(today_group)
        today_label = QLabel(
            "• タブ自動休止を実用強化（手動休止/復帰、設定UI、セッション保存改善）<br>"
            "• ページ差分ウォッチを追加（本文付きスナップショット、前回比較、差分表示）<br>"
            "• スマートワークスペースを追加（自動命名、概要保存、重複構成検出）<br>"
            "• コマンドパレットを強化（:command 実行、URL候補、操作プレビュー）<br>"
            "• サイトルールセンターを追加（サイト設定 / 権限 / 自動化ルールの統合管理）<br>"
            "• 安定化チェックを追加（構文 + データ正規化の回帰テスト）<br>"
            "• User-Agent偽装を強化（プリセット選択 + :ua コマンド）<br>"
            "• 履歴メンテ機能を追加（:history-dedupe / :history-clear-domain）<br>"
            "• ダウンロード操作を強化（:downloads-retry-failed / :downloads-filter / :downloads-search / :downloads-summary）<br>"
            "• データエクスポートを追加（:export-data でJSONバックアップ、:export-open-dir で保存先を開く）<br>"
            "• ホームHTMLのサブタイトル文言を更新<br>"
            "• プロファイル分離を実装（設定・履歴・ブックマーク等をプロファイル単位で分離）<br>"
            "• プロファイル操作を追加（:profile list / switch / add / delete、プロファイル管理UI）<br>"
            "• サイト別ルール自動化を追加（ミュート/リーダー/分割、:rule コマンド、管理UI）<br>"
            "• タブグループ機能を追加（タブ右クリックでグループ追加/解除、色設定）<br>"
            "• ワークスペース連動を強化（タブのグループ/ピン状態を保存・復元）<br>"
            "• タブグループURLコマンドを追加（:group list / set / clear）"
        )
        today_label.setWordWrap(True)
        today_layout.addWidget(today_label)
        release_content_layout.addWidget(today_group)
        release_content_layout.addStretch()

        # --- About Tab ---
        about_page_layout = QVBoxLayout(about_tab_page)
        about_page_layout.setContentsMargins(0, 0, 0, 0)
        about_scroll = QScrollArea()
        about_scroll.setWidgetResizable(True)
        about_scroll.setFrameShape(QFrame.Shape.NoFrame)
        about_page_layout.addWidget(about_scroll)
        about_content = AboutTab()
        about_scroll.setWidget(about_content)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.layout.addWidget(self.buttons)

    def clear_cookies(self):
        profile = QWebEngineProfile.defaultProfile()
        profile.cookieStore().deleteAllCookies()
        QMessageBox.information(
            self,
            i18n_text(self.language, "msg_cookie_deleted_title", "Cookie削除"),
            i18n_text(self.language, "msg_cookie_deleted_body", "すべてのCookieを削除しました。"),
        )

    def pick_accent_color(self):
        color = QColorDialog.getColor(
            QColor(self.accent_color),
            self,
            i18n_text(self.language, "dialog_pick_accent", "アクセントカラーを選択"),
        )
        if color.isValid():
            self.accent_color = color.name()
            self.accent_preview.setStyleSheet(f"background:{self.accent_color}; border:1px solid #666; border-radius:4px;")

    def update_startup_splash_custom_visibility(self):
        is_custom = (self.startup_splash_style_combo.currentData() == "custom")
        self.startup_splash_custom_button.setEnabled(is_custom)

    def update_user_agent_custom_visibility(self):
        is_custom = (self.user_agent_mode_combo.currentData() == "custom")
        self.user_agent_custom_input.setEnabled(is_custom)

    def open_startup_splash_custom_dialog(self):
        dlg = StartupSplashCustomDialog(self, self.startup_splash_custom)
        if dlg.exec():
            self.startup_splash_custom = dlg.get_custom()

    def set_mouse_gesture_bindings_for_ui(self, bindings):
        normalized = sanitize_mouse_gesture_bindings(bindings)
        for combo, line_edit in zip(self.mouse_gesture_action_combos, self.mouse_gesture_inputs):
            combo.setCurrentIndex(0)
            line_edit.clear()
        for idx, item in enumerate(normalized[:len(self.mouse_gesture_action_combos)]):
            combo = self.mouse_gesture_action_combos[idx]
            gesture_input = self.mouse_gesture_inputs[idx]
            combo_index = combo.findData(item.get("action"))
            combo.setCurrentIndex(combo_index if combo_index >= 0 else 0)
            gesture_input.setText(item.get("gesture", ""))

    def collect_mouse_gesture_bindings(self):
        items = []
        for combo, line_edit in zip(self.mouse_gesture_action_combos, self.mouse_gesture_inputs):
            action = sanitize_mouse_gesture_action(combo.currentData())
            gesture = normalize_mouse_gesture_sequence(line_edit.text())
            if action and gesture:
                items.append({"action": action, "gesture": gesture})
        return sanitize_mouse_gesture_bindings(items)

    def reset_mouse_gesture_bindings_to_default(self):
        self.set_mouse_gesture_bindings_for_ui(DEFAULT_MOUSE_GESTURE_BINDINGS)

    def clear_mouse_gesture_bindings(self):
        for combo, line_edit in zip(self.mouse_gesture_action_combos, self.mouse_gesture_inputs):
            combo.setCurrentIndex(0)
            line_edit.clear()

    def get_settings(self):
        blocklists = [line.strip() for line in self.blocklist_editor.toPlainText().splitlines() if line.strip()]
        theme = 'dark' if self.dark_radio.isChecked() else 'light'
        return {
            'new_tab_url': self.new_tab_url_input.text().strip(),
            'adblock_enabled': self.adblock_enabled_checkbox.isChecked(),
            'adblock_lists': blocklists,
            'theme': theme,
            'accent_color': self.accent_color,
            'font_size': self.font_size_spin.value(),
            'max_tab_width': self.max_tab_width_spin.value(),
            'tab_bar_position': {0: 'top', 1: 'left', 2: 'right', 3: 'bottom'}.get(self.tab_bar_position_combo.currentIndex(), 'top'),
            'language': 'ja' if self.language_combo.currentIndex() == 0 else 'en',
            'search_engine': self.search_engine_combo.currentText(),
            'restore_session': self.restore_session_checkbox.isChecked(),
            'show_status_bar': self.show_status_bar_checkbox.isChecked(),
            'tab_sleep_enabled': self.tab_sleep_enabled_checkbox.isChecked(),
            'tab_sleep_minutes': self.tab_sleep_minutes_spin.value(),
            'tab_sleep_exclude_pinned': self.tab_sleep_exclude_pinned_checkbox.isChecked(),
            'tab_sleep_show_thumbnail': self.tab_sleep_show_thumbnail_checkbox.isChecked(),
            'startup_splash_style': self.startup_splash_style_combo.currentData() or "studio_nosa",
            'startup_splash_custom': sanitize_startup_splash_custom(self.startup_splash_custom),
            'do_not_track': self.do_not_track_checkbox.isChecked(),
            'javascript_enabled': self.javascript_enabled_checkbox.isChecked(),
            'mouse_gestures_enabled': self.mouse_gestures_enabled_checkbox.isChecked(),
            'mouse_gesture_bindings': self.collect_mouse_gesture_bindings(),
            'user_agent_mode': normalize_user_agent_mode(self.user_agent_mode_combo.currentData()),
            'user_agent_custom': sanitize_custom_user_agent(self.user_agent_custom_input.text()),
            'tool_feature_flags': {
                'tools_hub': self.tools_hub_checkbox.isChecked(),
                'tab_manager': self.tab_manager_checkbox.isChecked(),
                'reader_mode': self.reader_mode_checkbox.isChecked(),
                'snapshots': self.snapshots_checkbox.isChecked(),
                'workspace_tools': self.workspace_tools_checkbox.isChecked(),
                'page_export': self.page_export_checkbox.isChecked(),
                'dev_tools': self.dev_tools_checkbox.isChecked(),
                'translate': self.translate_checkbox.isChecked(),
                'bulk_tab_tools': self.bulk_tab_tools_checkbox.isChecked(),
                'url_commands': self.url_commands_checkbox.isChecked(),
                'benchmark_tools': self.benchmark_tools_checkbox.isChecked(),
                'bulk_url_tools': self.bulk_url_tools_checkbox.isChecked(),
                'tab_health_tools': self.tab_health_tools_checkbox.isChecked(),
                'reading_insight_tools': self.reading_insight_tools_checkbox.isChecked(),
                'session_insight_tools': self.session_insight_tools_checkbox.isChecked(),
                'tab_automation_tools': self.tab_automation_tools_checkbox.isChecked(),
                'command_palette_tools': self.command_palette_tools_checkbox.isChecked(),
                'reading_list_tools': self.reading_list_tools_checkbox.isChecked(),
                'home_customize_tools': self.home_customize_tools_checkbox.isChecked(),
                'download_sort_tools': self.download_sort_tools_checkbox.isChecked(),
                'duplicate_tab_tools': self.duplicate_tab_tools_checkbox.isChecked(),
                'stock_tools': self.stock_tools_checkbox.isChecked(),
            },
        }

# ============================================================
# 初回起動ウィザード
# ============================================================
class OnboardingWizardDialog(QDialog):
    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self.settings = settings if settings else {}
        self.language = self.settings.get('language', 'ja')
        self.setWindowTitle(i18n_text(self.language, "onb_title", "VERXへようこそ"))
        self.resize(700, 480)

        layout = QVBoxLayout(self)

        title = QLabel(i18n_text(self.language, "onb_headline", "VERXにようこそ！"))
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        layout.addWidget(title)

        subtitle = QLabel(i18n_text(self.language, "onb_subtitle", "初回設定をガイドします。下の「次へ」「戻る」で進んでください。"))
        subtitle.setStyleSheet("color: #a0a0a0;")
        layout.addWidget(subtitle)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self._build_page_welcome()
        self._build_page_basic()
        self._build_page_privacy_tools()
        self._build_page_done()

        nav = QHBoxLayout()
        nav.addStretch()
        self.later_btn = QPushButton(i18n_text(self.language, "onb_btn_later", "後で"))
        self.later_btn.setObjectName("secondary_btn")
        self.back_btn = QPushButton(i18n_text(self.language, "onb_btn_back", "戻る"))
        self.back_btn.setObjectName("secondary_btn")
        self.next_btn = QPushButton(i18n_text(self.language, "onb_btn_next", "次へ"))
        self.finish_btn = QPushButton(i18n_text(self.language, "onb_btn_finish", "完了"))
        self.finish_btn.setVisible(False)
        nav.addWidget(self.later_btn)
        nav.addWidget(self.back_btn)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.finish_btn)
        layout.addLayout(nav)

        self.later_btn.clicked.connect(self.reject)
        self.back_btn.clicked.connect(self.go_back)
        self.next_btn.clicked.connect(self.go_next)
        self.finish_btn.clicked.connect(self.accept)
        self.update_nav()

    def _build_page_welcome(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(14)
        h = QLabel(i18n_text(self.language, "onb_intro", "このウィザードで、よく使う設定をまとめて決められます。"))
        h.setWordWrap(True)
        h.setStyleSheet("font-size: 14px;")
        v.addWidget(h)
        tips = QLabel(
            "・ホームURL\n"
            "・検索エンジン\n"
            "・外観テーマ\n"
            "・プライバシー設定\n"
            "・主要ツールの有効/無効\n"
        )
        tips.setWordWrap(True)
        tips.setStyleSheet("line-height: 1.7;")
        v.addWidget(tips)
        v.addStretch()
        self.stack.addWidget(page)

    def _build_page_basic(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(12)

        self.new_tab_url_input = QLineEdit(self.settings.get('new_tab_url', DEFAULT_URL))
        self.new_tab_url_input.setPlaceholderText("例: https://www.google.com")
        form.addRow(i18n_text(self.language, "label_new_tab_url", "新規タブURL:"), self.new_tab_url_input)

        self.search_engine_combo = QComboBox()
        self.search_engine_combo.addItems(["Google", "DuckDuckGo", "Bing", "Yahoo", "Yahoo Japan"])
        search_engine = self.settings.get('search_engine', 'Google')
        idx = self.search_engine_combo.findText(search_engine)
        if idx >= 0:
            self.search_engine_combo.setCurrentIndex(idx)
        form.addRow(i18n_text(self.language, "label_search_engine", "検索エンジン:"), self.search_engine_combo)

        self.language_combo = QComboBox()
        self.language_combo.addItems(["日本語", "English"])
        self.language_combo.setCurrentIndex(0 if self.language == "ja" else 1)
        form.addRow(i18n_text(self.language, "label_language", "表示言語:"), self.language_combo)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems([
            i18n_text(self.language, "label_dark_mode", "ダークモード"),
            i18n_text(self.language, "label_light_mode", "ライトモード"),
        ])
        self.theme_combo.setCurrentIndex(0 if self.settings.get('theme', 'dark') == 'dark' else 1)
        form.addRow(i18n_text(self.language, "label_theme_group", "テーマ"), self.theme_combo)

        self.restore_session_checkbox = QCheckBox(i18n_text(self.language, "label_restore_session", "起動時に前回セッションを復元する"))
        self.restore_session_checkbox.setChecked(self.settings.get('restore_session', True))
        form.addRow("", self.restore_session_checkbox)

        self.show_status_bar_checkbox = QCheckBox(i18n_text(self.language, "label_show_status", "ステータスバーを表示する"))
        self.show_status_bar_checkbox.setChecked(self.settings.get('show_status_bar', True))
        form.addRow("", self.show_status_bar_checkbox)

        self.stack.addWidget(page)

    def _build_page_privacy_tools(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(12)

        privacy_group = QGroupBox(i18n_text(self.language, "tab_privacy", "プライバシー"))
        privacy_layout = QVBoxLayout(privacy_group)
        self.do_not_track_checkbox = QCheckBox("'Do Not Track' ヘッダーを送信")
        self.do_not_track_checkbox.setChecked(self.settings.get('do_not_track', False))
        self.javascript_enabled_checkbox = QCheckBox("JavaScriptを有効化")
        self.javascript_enabled_checkbox.setChecked(self.settings.get('javascript_enabled', True))
        privacy_layout.addWidget(self.do_not_track_checkbox)
        privacy_layout.addWidget(self.javascript_enabled_checkbox)
        v.addWidget(privacy_group)

        tools_group = QGroupBox(i18n_text(self.language, "tab_tools", "ツール"))
        tools_layout = QVBoxLayout(tools_group)
        tool_flags = self.settings.get('tool_feature_flags', {})
        self.tools_hub_checkbox = QCheckBox("Tools Hubを有効化")
        self.tools_hub_checkbox.setChecked(tool_flags.get('tools_hub', True))
        self.workspace_tools_checkbox = QCheckBox("ワークスペース機能を有効化")
        self.workspace_tools_checkbox.setChecked(tool_flags.get('workspace_tools', True))
        self.url_commands_checkbox = QCheckBox("URLコマンドを有効化（:command）")
        self.url_commands_checkbox.setChecked(tool_flags.get('url_commands', True))
        self.benchmark_tools_checkbox = QCheckBox("ベンチマーク機能を有効化")
        self.benchmark_tools_checkbox.setChecked(tool_flags.get('benchmark_tools', True))
        self.bulk_url_tools_checkbox = QCheckBox("バルクURLオープナーを有効化")
        self.bulk_url_tools_checkbox.setChecked(tool_flags.get('bulk_url_tools', True))
        self.tab_health_tools_checkbox = QCheckBox("タブ健全性レポートを有効化")
        self.tab_health_tools_checkbox.setChecked(tool_flags.get('tab_health_tools', True))
        self.reading_insight_tools_checkbox = QCheckBox("読了時間インサイトを有効化")
        self.reading_insight_tools_checkbox.setChecked(tool_flags.get('reading_insight_tools', True))
        self.command_palette_tools_checkbox = QCheckBox("コマンドパレットを有効化")
        self.command_palette_tools_checkbox.setChecked(tool_flags.get('command_palette_tools', True))
        self.reading_list_tools_checkbox = QCheckBox("リーディングリスト機能を有効化")
        self.reading_list_tools_checkbox.setChecked(tool_flags.get('reading_list_tools', True))
        self.stock_tools_checkbox = QCheckBox("株価表示ツールを有効化")
        self.stock_tools_checkbox.setChecked(tool_flags.get('stock_tools', True))
        tools_layout.addWidget(self.tools_hub_checkbox)
        tools_layout.addWidget(self.workspace_tools_checkbox)
        tools_layout.addWidget(self.url_commands_checkbox)
        tools_layout.addWidget(self.benchmark_tools_checkbox)
        tools_layout.addWidget(self.bulk_url_tools_checkbox)
        tools_layout.addWidget(self.tab_health_tools_checkbox)
        tools_layout.addWidget(self.reading_insight_tools_checkbox)
        tools_layout.addWidget(self.command_palette_tools_checkbox)
        tools_layout.addWidget(self.reading_list_tools_checkbox)
        tools_layout.addWidget(self.stock_tools_checkbox)
        v.addWidget(tools_group)
        v.addStretch()

        self.stack.addWidget(page)

    def _build_page_done(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(12)
        msg = QLabel(i18n_text(self.language, "onb_done", "これで初期設定は完了です。"))
        msg.setStyleSheet("font-size: 18px; font-weight: bold;")
        msg2 = QLabel(i18n_text(self.language, "onb_done_sub", "「完了」を押すと設定が保存されます。後からでも設定画面で変更できます。"))
        msg2.setWordWrap(True)
        msg2.setStyleSheet("color: #a0a0a0;")
        v.addWidget(msg)
        v.addWidget(msg2)
        v.addStretch()
        self.stack.addWidget(page)

    def go_back(self):
        i = self.stack.currentIndex()
        if i > 0:
            self.stack.setCurrentIndex(i - 1)
        self.update_nav()

    def go_next(self):
        i = self.stack.currentIndex()
        if i < self.stack.count() - 1:
            self.stack.setCurrentIndex(i + 1)
        self.update_nav()

    def update_nav(self):
        i = self.stack.currentIndex()
        last = self.stack.count() - 1
        self.back_btn.setEnabled(i > 0)
        self.next_btn.setVisible(i < last)
        self.finish_btn.setVisible(i == last)

    def get_settings(self):
        out = dict(self.settings)
        out['new_tab_url'] = self.new_tab_url_input.text().strip() or DEFAULT_URL
        out['search_engine'] = self.search_engine_combo.currentText()
        out['language'] = 'ja' if self.language_combo.currentIndex() == 0 else 'en'
        out['theme'] = 'dark' if self.theme_combo.currentIndex() == 0 else 'light'
        out['restore_session'] = self.restore_session_checkbox.isChecked()
        out['show_status_bar'] = self.show_status_bar_checkbox.isChecked()
        out['do_not_track'] = self.do_not_track_checkbox.isChecked()
        out['javascript_enabled'] = self.javascript_enabled_checkbox.isChecked()

        tool_flags = DEFAULT_TOOL_FEATURE_FLAGS.copy()
        existing_flags = self.settings.get('tool_feature_flags', {})
        if isinstance(existing_flags, dict):
            for key in tool_flags.keys():
                if key in existing_flags:
                    tool_flags[key] = bool(existing_flags.get(key))
        tool_flags['tools_hub'] = self.tools_hub_checkbox.isChecked()
        tool_flags['workspace_tools'] = self.workspace_tools_checkbox.isChecked()
        tool_flags['url_commands'] = self.url_commands_checkbox.isChecked()
        tool_flags['benchmark_tools'] = self.benchmark_tools_checkbox.isChecked()
        tool_flags['bulk_url_tools'] = self.bulk_url_tools_checkbox.isChecked()
        tool_flags['tab_health_tools'] = self.tab_health_tools_checkbox.isChecked()
        tool_flags['reading_insight_tools'] = self.reading_insight_tools_checkbox.isChecked()
        tool_flags['command_palette_tools'] = self.command_palette_tools_checkbox.isChecked()
        tool_flags['reading_list_tools'] = self.reading_list_tools_checkbox.isChecked()
        tool_flags['stock_tools'] = self.stock_tools_checkbox.isChecked()
        out['tool_feature_flags'] = tool_flags
        return out

# ============================================================
# 履歴ダイアログ
# ============================================================
class HistoryDialog(QDialog):
    history_selected = Signal(QUrl)

    def __init__(self, history_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("履歴")
        self.resize(800, 600)
        self.history_data = sorted(history_data, key=lambda item: item['timestamp'], reverse=True)

        layout = QVBoxLayout(self)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("履歴を検索...")
        self.search_input.textChanged.connect(self.search_history)
        layout.addWidget(self.search_input)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["タイトル", "URL", "日時"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(self.on_item_double_clicked)
        layout.addWidget(self.table)

        self.populate_history(self.history_data)

    def populate_history(self, data):
        self.table.setRowCount(0)
        for item in data:
            row_position = self.table.rowCount()
            self.table.insertRow(row_position)
            title_item = QTableWidgetItem(item.get("title", ""))
            url_item = QTableWidgetItem(item.get("url", ""))
            try:
                timestamp = datetime.fromisoformat(item.get("timestamp", "")).strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, TypeError):
                timestamp = ""
            date_item = QTableWidgetItem(timestamp)
            self.table.setItem(row_position, 0, title_item)
            self.table.setItem(row_position, 1, url_item)
            self.table.setItem(row_position, 2, date_item)
            url_item.setData(Qt.ItemDataRole.UserRole, item.get("url", ""))

    def search_history(self, query):
        if not query:
            filtered_data = self.history_data
        else:
            query = query.lower()
            filtered_data = [
                item for item in self.history_data
                if query in item.get("title", "").lower() or query in item.get("url", "").lower()
            ]
        self.populate_history(filtered_data)

    def on_item_double_clicked(self, item):
        url = self.table.item(item.row(), 1).data(Qt.ItemDataRole.UserRole)
        if url:
            self.history_selected.emit(QUrl(url))
            self.accept()

# ============================================================
# ブックマーク管理ダイアログ
# ============================================================
class BookmarkManagerDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("ブックマーク管理")
        self.resize(840, 560)

        layout = QVBoxLayout(self)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("ブックマークを検索（タイトル / URL / 保存先）")
        self.search_input.textChanged.connect(self.populate)
        layout.addWidget(self.search_input)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["タイトル", "URL", "保存先"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(self.open_selected)
        layout.addWidget(self.table)

        row = QHBoxLayout()
        open_btn = QPushButton("開く")
        open_btn.clicked.connect(self.open_selected)
        row.addWidget(open_btn)
        edit_btn = QPushButton("編集")
        edit_btn.setObjectName("secondary_btn")
        edit_btn.clicked.connect(self.edit_selected)
        row.addWidget(edit_btn)
        move_btn = QPushButton("保存先切替")
        move_btn.setObjectName("secondary_btn")
        move_btn.clicked.connect(self.toggle_location_selected)
        row.addWidget(move_btn)
        delete_btn = QPushButton("選択削除")
        delete_btn.setObjectName("danger_btn")
        delete_btn.clicked.connect(self.delete_selected)
        row.addWidget(delete_btn)
        refresh_btn = QPushButton("更新")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(self.populate)
        row.addWidget(refresh_btn)
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        layout.addLayout(row)

        self.populate()

    def _location_label(self, location):
        return "ブックマークバー" if str(location).lower() == "bar" else "ブックマーク一覧"

    def _selected_indexes(self):
        indexes = []
        for item in self.table.selectedItems():
            if item.column() != 0:
                continue
            idx = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(idx, int):
                indexes.append(idx)
        return sorted(set(indexes))

    def _selected_index(self):
        indexes = self._selected_indexes()
        return indexes[0] if indexes else -1

    def populate(self):
        q = (self.search_input.text() or "").strip().lower()
        rows = []
        for idx, b in enumerate(self.main_window.bookmarks):
            title = str(b.get("title", "Untitled"))
            url = str(b.get("url", ""))
            location = str(b.get("location", "menu"))
            blob = f"{title} {url} {location} {self._location_label(location)}".lower()
            if q and q not in blob:
                continue
            rows.append((idx, title, url, location))

        self.table.setRowCount(0)
        for idx, title, url, location in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            title_item = QTableWidgetItem(title)
            title_item.setData(Qt.ItemDataRole.UserRole, idx)
            self.table.setItem(row, 0, title_item)
            self.table.setItem(row, 1, QTableWidgetItem(url))
            self.table.setItem(row, 2, QTableWidgetItem(self._location_label(location)))

    def open_selected(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.bookmarks):
            return
        url = str(self.main_window.bookmarks[idx].get("url", "")).strip()
        if not url:
            return
        self.main_window.add_new_tab(QUrl.fromUserInput(url), "ブックマーク")
        self.accept()

    def edit_selected(self):
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.bookmarks):
            return
        item = self.main_window.bookmarks[idx]
        title = str(item.get("title", "Untitled"))
        url = str(item.get("url", ""))
        new_title, ok = QInputDialog.getText(self, "タイトル編集", "タイトル:", text=title)
        if not ok:
            return
        new_title = new_title.strip() or title
        new_url, ok = QInputDialog.getText(self, "URL編集", "URL:", text=url)
        if not ok:
            return
        new_url = new_url.strip() or url
        if not new_url:
            return
        item["title"] = new_title
        item["url"] = new_url
        self.main_window.save_bookmarks()
        self.main_window.refresh_bookmark_bar()
        self.populate()

    def toggle_location_selected(self):
        indexes = self._selected_indexes()
        if not indexes:
            return
        for idx in indexes:
            if idx < 0 or idx >= len(self.main_window.bookmarks):
                continue
            b = self.main_window.bookmarks[idx]
            cur = str(b.get("location", "menu")).lower()
            b["location"] = "menu" if cur == "bar" else "bar"
        self.main_window.save_bookmarks()
        self.main_window.refresh_bookmark_bar()
        self.populate()

    def delete_selected(self):
        indexes = self._selected_indexes()
        if not indexes:
            return
        reply = QMessageBox.question(
            self, "ブックマーク削除",
            f"{len(indexes)}件のブックマークを削除しますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        for idx in sorted(indexes, reverse=True):
            if 0 <= idx < len(self.main_window.bookmarks):
                self.main_window.bookmarks.pop(idx)
        self.main_window.save_bookmarks()
        self.main_window.refresh_bookmark_bar()
        self.populate()

# ============================================================
# WebEngineView (カスタム)
# ============================================================
class WebEngineView(QWebEngineView):
    loadFinishedSignal = Signal(dict)
    download_item_created = Signal(object, str)
    _handled_download_items = set()
    GESTURE_TRIGGER_DISTANCE = 80

    def __init__(self, is_private=False, download_panel=None, main_window=None, parent=None):
        super().__init__(parent)
        self.is_private = is_private
        self.download_panel = download_panel
        self.main_window = main_window
        self._gesture_origin = QPoint()
        self._gesture_path = []
        self._gesture_active = False
        self._suppress_context_menu_once = False
        self.auto_refresh_timer = QTimer(self)
        self.auto_refresh_timer.timeout.connect(self.reload)

        if is_private:
            private_profile = QWebEngineProfile(self)
            private_profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
            private_profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            if self.main_window and hasattr(self.main_window, "resolve_user_agent"):
                try:
                    private_profile.setHttpUserAgent(self.main_window.resolve_user_agent())
                except Exception:
                    pass
            page = QWebEnginePage(private_profile, self)
            self.setPage(page)
            private_profile.downloadRequested.connect(self.handle_download)
        else:
            self.page().profile().downloadRequested.connect(self.handle_download)

        self.loadFinished.connect(self.on_load_finished)

    def on_load_finished(self, ok):
        if ok:
            self.loadFinishedSignal.emit({
                "url": self.url().toString(),
                "title": self.page().title()
            })

    def _mouse_gestures_enabled(self):
        return bool(getattr(self.main_window, "mouse_gestures_enabled", True))

    def _owns_widget(self, widget):
        if widget is None or not isinstance(widget, QWidget):
            return False
        return widget is self or self.isAncestorOf(widget)

    def _append_gesture_direction(self, pos):
        delta = pos - self._gesture_origin
        if delta.manhattanLength() < self.GESTURE_TRIGGER_DISTANCE:
            return
        if abs(delta.x()) >= abs(delta.y()):
            direction = "R" if delta.x() > 0 else "L"
        else:
            direction = "D" if delta.y() > 0 else "U"
        if not self._gesture_path or self._gesture_path[-1] != direction:
            self._gesture_path.append(direction)
            self._gesture_origin = QPoint(pos)

    def _trigger_mouse_gesture(self):
        if not self.main_window or not self._gesture_path:
            return False
        sequence = "".join(self._gesture_path)
        bindings = getattr(self.main_window, "mouse_gesture_bindings", DEFAULT_MOUSE_GESTURE_BINDINGS)
        for item in sanitize_mouse_gesture_bindings(bindings):
            if item.get("gesture") != sequence:
                continue
            ok, message = self.main_window.execute_mouse_gesture_action(item.get("action"), browser=self)
            if message:
                self.main_window.status_bar.showMessage(message, 2200 if not ok else 1800)
            return ok
        return False

    def _handle_gesture_press(self, pos):
        self._gesture_origin = QPoint(pos)
        self._gesture_path = []
        self._gesture_active = True
        self._suppress_context_menu_once = False

    def _handle_gesture_move(self, pos, buttons):
        if self._gesture_active and (buttons & Qt.MouseButton.RightButton):
            self._append_gesture_direction(QPoint(pos))

    def _handle_gesture_release(self):
        gesture_triggered = False
        if self._gesture_active:
            gesture_triggered = self._trigger_mouse_gesture()
            self._suppress_context_menu_once = gesture_triggered
        self._gesture_active = False
        self._gesture_path = []
        return gesture_triggered

    def route_mouse_gesture_event(self, watched, event):
        if not self._mouse_gestures_enabled() or not self._owns_widget(watched):
            return False
        event_type = event.type()
        if event_type == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            self._handle_gesture_press(event.position().toPoint())
            return False
        if event_type == QEvent.Type.MouseMove:
            self._handle_gesture_move(event.position().toPoint(), event.buttons())
            return False
        if event_type == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.RightButton:
            return self._handle_gesture_release()
        if event_type == QEvent.Type.ContextMenu and self._suppress_context_menu_once:
            self._suppress_context_menu_once = False
            return True
        return False

    def mousePressEvent(self, event):
        if (
            self._mouse_gestures_enabled()
            and event.button() == Qt.MouseButton.RightButton
        ):
            self._handle_gesture_press(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._handle_gesture_move(event.position().toPoint(), event.buttons())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        gesture_triggered = False
        if self._gesture_active and event.button() == Qt.MouseButton.RightButton:
            gesture_triggered = self._handle_gesture_release()
        super().mouseReleaseEvent(event)
        if gesture_triggered:
            event.accept()

    def contextMenuEvent(self, event):
        if self._suppress_context_menu_once:
            self._suppress_context_menu_once = False
            event.accept()
            return
        super().contextMenuEvent(event)

    def _download_is_finished(self, download_item):
        try:
            fn = getattr(download_item, "isFinished", None)
            if callable(fn):
                return bool(fn())
        except Exception:
            pass
        try:
            state_text = str(download_item.state()).lower()
            return ("complete" in state_text) or ("cancel" in state_text) or ("interrupt" in state_text)
        except Exception:
            return False

    def _connect_download_finished(self, download_item, callback):
        finished_signal = getattr(download_item, "finished", None)
        if finished_signal is not None:
            finished_signal.connect(callback)
            return
        state_changed = getattr(download_item, "stateChanged", None)
        if state_changed is not None:
            fired = {"done": False}

            def _on_state_changed(*_args):
                if fired["done"]:
                    return
                if self._download_is_finished(download_item):
                    fired["done"] = True
                    callback()

            state_changed.connect(_on_state_changed)
            _on_state_changed()
            return

        # Fallback for bindings without finished/stateChanged.
        poller = QTimer(self)
        poller.setInterval(250)

        def _poll_finished():
            if self._download_is_finished(download_item):
                try:
                    poller.stop()
                except Exception:
                    pass
                callback()

        poller.timeout.connect(_poll_finished)
        poller.start()
        _poll_finished()

    def handle_download(self, download_item):
        # Non-private tabs share one profile; the same signal can reach multiple tab instances.
        item_key = id(download_item)
        if item_key in WebEngineView._handled_download_items:
            return
        WebEngineView._handled_download_items.add(item_key)
        try:
            self._connect_download_finished(
                download_item,
                lambda k=item_key: WebEngineView._handled_download_items.discard(k)
            )
        except Exception:
            pass

        filename = download_item.downloadFileName()
        downloads_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        save_path = ""
        auto_sorted = False
        user_selected_path = False
        source_url = ""
        open_pdf_after_download = False
        try:
            source_url = download_item.url().toString()
        except Exception:
            source_url = ""
        is_pdf_download = False
        try:
            mime_fn = getattr(download_item, "mimeType", None)
            mime = str(mime_fn() if callable(mime_fn) else "").lower().strip()
            if "pdf" in mime:
                is_pdf_download = True
        except Exception:
            pass
        if not is_pdf_download:
            lower_name = str(filename or "").lower()
            lower_url = str(source_url or "").lower()
            is_pdf_download = lower_name.endswith(".pdf") or ".pdf" in lower_url
        if self.main_window and not self.is_private and bool(getattr(self.main_window, "download_auto_sort_enabled", False)):
            ext = os.path.splitext(filename)[1].lower()
            rules = getattr(self.main_window, "download_auto_sort_rules", {}) or {}
            for folder, ext_list in rules.items():
                try:
                    norm = [str(x).lower() for x in ext_list]
                except Exception:
                    norm = []
                if ext and ext in norm:
                    target_dir = os.path.join(downloads_dir, folder)
                    try:
                        os.makedirs(target_dir, exist_ok=True)
                        save_path = os.path.join(target_dir, filename)
                        auto_sorted = True
                    except Exception:
                        save_path = ""
                    break
        if not save_path:
            if is_pdf_download:
                # Open PDFs in-tab: download once to a temp file and navigate to it.
                pdf_dir = os.path.join(tempfile.gettempdir(), "verx-pdf-view")
                try:
                    os.makedirs(pdf_dir, exist_ok=True)
                except Exception:
                    pdf_dir = downloads_dir
                base_name = filename if str(filename or "").lower().endswith(".pdf") else "document.pdf"
                if not base_name:
                    base_name = "document.pdf"
                stem, ext = os.path.splitext(base_name)
                if not ext:
                    ext = ".pdf"
                candidate = os.path.join(pdf_dir, f"{stem}{ext}")
                if os.path.exists(candidate):
                    candidate = os.path.join(pdf_dir, f"{stem}-{int(time.time() * 1000)}{ext}")
                save_path = candidate
                open_pdf_after_download = True
            else:
                suggested_path = os.path.join(downloads_dir, filename)
                save_path, _ = QFileDialog.getSaveFileName(
                    self, "Save File", suggested_path, "All Files (*)"
                )
                user_selected_path = bool(save_path)
        if save_path and (not user_selected_path):
            save_path = self._ensure_unique_download_path(save_path)
        if save_path:
            download_item.setDownloadDirectory(os.path.dirname(save_path))
            download_item.setDownloadFileName(os.path.basename(save_path))
            download_item.accept()

            if self.download_panel:
                dl_widget = self.download_panel.add_download(
                    os.path.basename(save_path),
                    source_url=source_url,
                    retry_callback=self._retry_download_request
                )
                progress_signal = getattr(download_item, "downloadProgress", None)
                if progress_signal is not None:
                    progress_signal.connect(dl_widget.update_progress)
                else:
                    def _push_download_progress(_value=None, item=download_item, widget=dl_widget):
                        try:
                            widget.update_progress(int(item.receivedBytes()), int(item.totalBytes()))
                        except Exception:
                            pass
                    received_changed = getattr(download_item, "receivedBytesChanged", None)
                    total_changed = getattr(download_item, "totalBytesChanged", None)
                    if received_changed is not None:
                        received_changed.connect(_push_download_progress)
                    if total_changed is not None:
                        total_changed.connect(_push_download_progress)
                self._connect_download_finished(
                    download_item,
                    lambda item=download_item, w=dl_widget, path=save_path, open_pdf=open_pdf_after_download:
                    self._on_download_finished(item, w, path, open_pdf=open_pdf)
                )
            else:
                self._connect_download_finished(
                    download_item,
                    lambda item=download_item, path=save_path, open_pdf=open_pdf_after_download:
                    self._on_download_finished(item, None, path, open_pdf=open_pdf)
                )
            if auto_sorted and self.main_window and hasattr(self.main_window, "status_bar"):
                self.main_window.status_bar.showMessage(f"自動仕分け保存: {save_path}", 2500)
        else:
            download_item.cancel()

    def _ensure_unique_download_path(self, path):
        path = str(path or "").strip()
        if not path:
            return path
        if not os.path.exists(path):
            return path
        base_dir = os.path.dirname(path)
        base_name = os.path.basename(path)
        stem, ext = os.path.splitext(base_name)
        if not stem:
            stem = "download"
        for i in range(1, 1000):
            candidate = os.path.join(base_dir, f"{stem} ({i}){ext}")
            if not os.path.exists(candidate):
                return candidate
        return os.path.join(base_dir, f"{stem}-{int(time.time() * 1000)}{ext}")

    def _retry_download_request(self, source_url):
        url = str(source_url or "").strip()
        if not url or not self.main_window:
            return
        self.main_window.add_new_tab(QUrl.fromUserInput(url), "Download Retry")
        if hasattr(self.main_window, "status_bar"):
            self.main_window.status_bar.showMessage(f"ダウンロード再試行: {url}", 2500)

    def _download_failure_reason(self, download_item):
        for attr in ("interruptReasonString", "errorString"):
            fn = getattr(download_item, attr, None)
            if callable(fn):
                try:
                    text = str(fn() or "").strip()
                    if text:
                        return text
                except Exception:
                    pass
        for attr in ("interruptReason", "downloadInterruptReason"):
            fn = getattr(download_item, attr, None)
            if callable(fn):
                try:
                    val = fn()
                    text = str(val or "").strip()
                    if text and text != "0":
                        return text
                except Exception:
                    pass
        return "unknown error"

    def _finalize_download_widget(self, download_item, dl_widget, save_path):
        if not dl_widget:
            return
        state_text = ""
        try:
            state_text = str(download_item.state()).lower()
        except Exception:
            state_text = ""

        if "cancel" in state_text:
            dl_widget.mark_cancelled()
            return
        if "interrupt" in state_text:
            dl_widget.mark_failed(self._download_failure_reason(download_item), save_path)
            return
        if "complete" in state_text:
            dl_widget.mark_finished(save_path)
            return

        # Fallback when enum string is unavailable on some bindings.
        try:
            total = int(download_item.totalBytes())
            received = int(download_item.receivedBytes())
            if total > 0 and received < total:
                dl_widget.mark_failed(self._download_failure_reason(download_item), save_path)
                return
        except Exception:
            pass
        dl_widget.mark_finished(save_path)

    def _on_download_finished(self, download_item, dl_widget, save_path, open_pdf=False):
        if dl_widget:
            self._finalize_download_widget(download_item, dl_widget, save_path)
        if not open_pdf:
            return
        try:
            state_text = str(download_item.state()).lower()
            if "complete" not in state_text and not os.path.exists(save_path):
                return
        except Exception:
            if not os.path.exists(save_path):
                return
        QTimer.singleShot(0, lambda p=save_path: self.setUrl(QUrl.fromLocalFile(p)))

    def set_auto_refresh(self, seconds):
        self.auto_refresh_timer.stop()
        if seconds > 0:
            self.auto_refresh_timer.start(seconds * 1000)

    def get_auto_refresh_interval(self):
        if self.auto_refresh_timer.isActive():
            return self.auto_refresh_timer.interval() // 1000
        return 0

    def createWindow(self, window_type):
        if not self.main_window:
            return super().createWindow(window_type)
        page = QWebEnginePage
        tab_types = {
            page.WebWindowType.WebBrowserTab,
            page.WebWindowType.WebBrowserBackgroundTab,
            page.WebWindowType.WebBrowserWindow,
            page.WebWindowType.WebDialog,
        }
        if window_type not in tab_types:
            return super().createWindow(window_type)

        current_index = self.main_window.tabs.currentIndex()
        if self.is_private:
            self.main_window.add_private_tab(QUrl("about:blank"))
        else:
            self.main_window.add_new_tab(QUrl("about:blank"), "新しいタブ")
        new_browser = self.main_window.tabs.currentWidget()

        if window_type == page.WebWindowType.WebBrowserBackgroundTab and current_index >= 0:
            self.main_window.tabs.setCurrentIndex(current_index)

        if isinstance(new_browser, QWebEngineView):
            return new_browser
        return super().createWindow(window_type)

# ============================================================
# ページ内検索ウィジェット
# ============================================================
class FindWidget(QWidget):
    find_text_changed = Signal(str)
    find_next = Signal()
    find_previous = Signal()
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FindWidget")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        self.find_input = QLineEdit(self)
        self.find_input.setPlaceholderText("ページ内を検索...")
        self.find_input.textChanged.connect(self.find_text_changed.emit)
        self.find_input.returnPressed.connect(self.find_next.emit)

        self.match_label = QLabel("")
        self.match_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")

        prev_btn = QPushButton(qta.icon('fa5s.arrow-up'), "", self)
        prev_btn.setFixedWidth(36)
        prev_btn.clicked.connect(self.find_previous.emit)
        next_btn = QPushButton(qta.icon('fa5s.arrow-down'), "", self)
        next_btn.setFixedWidth(36)
        next_btn.clicked.connect(self.find_next.emit)
        close_btn = QPushButton(qta.icon('fa5s.times'), "", self)
        close_btn.setFixedWidth(36)
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.closed.emit)

        layout.addWidget(self.find_input)
        layout.addWidget(self.match_label)
        layout.addWidget(prev_btn)
        layout.addWidget(next_btn)
        layout.addWidget(close_btn)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(event)

class HorizontalLabelTabBar(QTabBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._side_tab_width = 200

    def set_side_tab_width(self, width):
        try:
            w = int(width)
        except Exception:
            w = 200
        self._side_tab_width = max(80, min(w, 400))
        self.updateGeometry()
        self.update()

    def _is_side_position(self):
        return self.shape() in (
            QTabBar.Shape.RoundedWest,
            QTabBar.Shape.RoundedEast,
            QTabBar.Shape.TriangularWest,
            QTabBar.Shape.TriangularEast,
        )

    def paintEvent(self, event):
        if not self._is_side_position():
            super().paintEvent(event)
            return
        painter = QStylePainter(self)
        for i in range(self.count()):
            option = QStyleOptionTab()
            self.initStyleOption(option, i)
            painter.drawControl(QStyle.ControlElement.CE_TabBarTabShape, option)
            text_rect = option.rect.adjusted(8, 0, -24, 0)
            if not self.tabIcon(i).isNull():
                icon_rect = text_rect.adjusted(0, 0, -(text_rect.width() - 14), 0)
                self.tabIcon(i).paint(painter, icon_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                text_rect = text_rect.adjusted(18, 0, 0, 0)
            if i == self.currentIndex():
                painter.setPen(option.palette.color(option.palette.ColorRole.BrightText))
            else:
                painter.setPen(option.palette.color(option.palette.ColorRole.WindowText))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.tabText(i))
        self._reposition_close_buttons()

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        if not self._is_side_position():
            return size
        width = max(80, min(int(self._side_tab_width), 400))
        return QSize(width, 32)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._is_side_position():
            self._reposition_close_buttons()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        if self._is_side_position():
            self._reposition_close_buttons()

    def _reposition_close_buttons(self):
        if not self.tabsClosable():
            return
        for i in range(self.count()):
            btn = self.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if not btn:
                continue
            rect = self.tabRect(i)
            hint = btn.sizeHint()
            x = rect.right() - hint.width() - 6
            y = rect.center().y() - (hint.height() // 2)
            btn.move(x, y)
            btn.raise_()

# ============================================================
# サイドパネル
# ============================================================
class BookmarkSidePanel(QWidget):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("ブックマークを検索...")
        self.search_input.textChanged.connect(self.refresh)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.open_selected)
        layout.addWidget(self.list_widget)

        row = QHBoxLayout()
        open_btn = QPushButton("開く")
        open_btn.clicked.connect(self.open_selected)
        row.addWidget(open_btn)
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("danger_btn")
        delete_btn.clicked.connect(self.delete_selected)
        row.addWidget(delete_btn)
        refresh_btn = QPushButton("更新")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(self.refresh)
        row.addWidget(refresh_btn)
        layout.addLayout(row)

    def refresh(self):
        self.list_widget.clear()
        if not self.main_window:
            return
        query = (self.search_input.text() or "").strip().lower()
        for idx, b in enumerate(self.main_window.bookmarks):
            title = str(b.get("title", "Untitled"))
            url = str(b.get("url", ""))
            location = "バー" if str(b.get("location", "menu")).lower() == "bar" else "一覧"
            blob = f"{title} {url} {location}".lower()
            if query and query not in blob:
                continue
            item = QListWidgetItem(f"[{location}] {title}")
            item.setToolTip(url)
            item.setData(Qt.ItemDataRole.UserRole, idx)
            self.list_widget.addItem(item)

    def _selected_index(self):
        item = self.list_widget.currentItem()
        if not item:
            return -1
        idx = item.data(Qt.ItemDataRole.UserRole)
        return idx if isinstance(idx, int) else -1

    def open_selected(self):
        if not self.main_window:
            return
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.bookmarks):
            return
        url = str(self.main_window.bookmarks[idx].get("url", "")).strip()
        if not url:
            return
        self.main_window.add_new_tab(QUrl.fromUserInput(url), "ブックマーク")

    def delete_selected(self):
        if not self.main_window:
            return
        idx = self._selected_index()
        if idx < 0 or idx >= len(self.main_window.bookmarks):
            return
        self.main_window.bookmarks.pop(idx)
        self.main_window.save_bookmarks()
        self.main_window.refresh_bookmark_bar()
        self.refresh()


class HistorySidePanel(QWidget):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("履歴を検索...")
        self.search_input.textChanged.connect(self.refresh)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.open_selected)
        layout.addWidget(self.list_widget)

        row = QHBoxLayout()
        open_btn = QPushButton("開く")
        open_btn.clicked.connect(self.open_selected)
        row.addWidget(open_btn)
        refresh_btn = QPushButton("更新")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(self.refresh)
        row.addWidget(refresh_btn)
        layout.addLayout(row)

    def refresh(self):
        self.list_widget.clear()
        if not self.main_window:
            return
        query = (self.search_input.text() or "").strip().lower()
        history_data = sorted(self.main_window.history, key=lambda item: item.get("timestamp", ""), reverse=True)[:300]
        for h in history_data:
            title = str(h.get("title", "Untitled"))
            url = str(h.get("url", ""))
            blob = f"{title} {url}".lower()
            if query and query not in blob:
                continue
            item = QListWidgetItem(title)
            item.setToolTip(url)
            item.setData(Qt.ItemDataRole.UserRole, url)
            self.list_widget.addItem(item)

    def open_selected(self):
        if not self.main_window:
            return
        item = self.list_widget.currentItem()
        if not item:
            return
        url = str(item.data(Qt.ItemDataRole.UserRole) or "").strip()
        if not url:
            return
        self.main_window.add_new_tab(QUrl.fromUserInput(url), "履歴")


class SiteRuleSidePanel(QWidget):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("example.com")
        top_row.addWidget(self.host_input, 1)
        current_btn = QPushButton("現在")
        current_btn.setObjectName("secondary_btn")
        current_btn.clicked.connect(self.load_current_site)
        top_row.addWidget(current_btn)
        refresh_btn = QPushButton("読込")
        refresh_btn.setObjectName("secondary_btn")
        refresh_btn.clicked.connect(lambda: self.refresh(self.host_input.text()))
        top_row.addWidget(refresh_btn)
        layout.addLayout(top_row)

        form = QFormLayout()
        self.js_checkbox = QCheckBox("JavaScriptを許可")
        self.mute_checkbox = QCheckBox("このサイトをミュート")
        self.notifications_checkbox = QCheckBox("通知を許可")
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(25, 500)
        self.zoom_spin.setSuffix("%")
        form.addRow("", self.js_checkbox)
        form.addRow("", self.mute_checkbox)
        form.addRow("", self.notifications_checkbox)
        form.addRow("ズーム:", self.zoom_spin)
        layout.addLayout(form)

        perm_group = QGroupBox("権限")
        perm_layout = QVBoxLayout(perm_group)
        self.permission_checks = {}
        for permission_key, (_feature, label) in SITE_PERMISSION_FEATURES.items():
            cb = QCheckBox(label)
            self.permission_checks[permission_key] = cb
            perm_layout.addWidget(cb)
        layout.addWidget(perm_group)

        auto_group = QGroupBox("自動化")
        auto_layout = QVBoxLayout(auto_group)
        self.auto_mute_checkbox = QCheckBox("自動ミュート")
        self.auto_reader_checkbox = QCheckBox("自動Reader")
        self.auto_split_checkbox = QCheckBox("自動Split")
        auto_layout.addWidget(self.auto_mute_checkbox)
        auto_layout.addWidget(self.auto_reader_checkbox)
        auto_layout.addWidget(self.auto_split_checkbox)
        layout.addWidget(auto_group)

        self.summary_view = QTextEdit()
        self.summary_view.setReadOnly(True)
        layout.addWidget(self.summary_view, 1)

        row = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self.save_current_host)
        row.addWidget(save_btn)
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("danger_btn")
        delete_btn.clicked.connect(self.delete_current_host)
        row.addWidget(delete_btn)
        dialog_btn = QPushButton("ダイアログ")
        dialog_btn.setObjectName("secondary_btn")
        dialog_btn.clicked.connect(self.open_dialog)
        row.addWidget(dialog_btn)
        row.addStretch(1)
        layout.addLayout(row)

    def load_current_site(self):
        if not self.main_window:
            return
        browser = self.main_window.tabs.currentWidget()
        host = self.main_window._normalize_host_key(self.main_window._site_key_from_qurl(browser.url())) if browser else ""
        self.refresh(host)

    def refresh(self, host_text=None):
        if not self.main_window:
            return
        host = self.main_window._normalize_host_key(host_text if host_text is not None else self.host_input.text())
        state_host, state = self.main_window._site_rule_state(host)
        self.host_input.setText(state_host)
        self.js_checkbox.setChecked(bool(state.get("javascript_enabled", True)))
        self.mute_checkbox.setChecked(bool(state.get("mute_audio", False)))
        self.notifications_checkbox.setChecked(bool(state.get("notifications_enabled", True)))
        self.zoom_spin.setValue(int(round(float(state.get("zoom_factor", 1.0)) * 100)))
        for key, cb in self.permission_checks.items():
            cb.setChecked(bool(state.get("permissions", {}).get(key, False)))
        self.auto_mute_checkbox.setChecked(bool(state.get("automation", {}).get("mute", False)))
        self.auto_reader_checkbox.setChecked(bool(state.get("automation", {}).get("reader", False)))
        self.auto_split_checkbox.setChecked(bool(state.get("automation", {}).get("split", False)))
        hosts = self.main_window._collect_site_rule_hosts()
        lines = []
        for item_host in hosts:
            _host, item_state = self.main_window._site_rule_state(item_host)
            tags = []
            if item_state.get("mute_audio", False):
                tags.append("mute")
            if not item_state.get("javascript_enabled", True):
                tags.append("no-js")
            if not item_state.get("notifications_enabled", True):
                tags.append("notify-block")
            for key, enabled in item_state.get("automation", {}).items():
                if enabled:
                    tags.append(key)
            lines.append(f"- {item_host}: {', '.join(tags) if tags else '(default)'}")
        self.summary_view.setPlainText("\n".join(lines) if lines else "(ルールなし)")

    def _current_state(self):
        return {
            "javascript_enabled": self.js_checkbox.isChecked(),
            "mute_audio": self.mute_checkbox.isChecked(),
            "notifications_enabled": self.notifications_checkbox.isChecked(),
            "zoom_factor": self.zoom_spin.value() / 100.0,
            "permissions": {key: cb.isChecked() for key, cb in self.permission_checks.items()},
            "automation": {
                "mute": self.auto_mute_checkbox.isChecked(),
                "reader": self.auto_reader_checkbox.isChecked(),
                "split": self.auto_split_checkbox.isChecked(),
            },
        }

    def save_current_host(self):
        if not self.main_window:
            return
        host = self.host_input.text().strip()
        if not host:
            self.main_window.status_bar.showMessage("ドメインを入力してください", 2500)
            return
        if self.main_window._save_site_rule_state(host, self._current_state()):
            self.refresh(host)
            self.main_window.status_bar.showMessage(f"サイトルールを保存しました: {self.host_input.text().strip()}", 2500)

    def delete_current_host(self):
        if not self.main_window:
            return
        host = self.host_input.text().strip()
        if not host:
            return
        if self.main_window._delete_site_rule_state(host):
            self.refresh("")
            self.main_window.status_bar.showMessage(f"サイトルールを削除しました: {host}", 2500)

    def open_dialog(self):
        if self.main_window:
            self.main_window.open_site_rule_center_dialog()


class SidePanel(QWidget):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setObjectName("SidePanel")
        self.setMinimumWidth(250)
        self.setMaximumWidth(1200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Tab switcher for side panel
        self.panel_tabs = QTabWidget()
        self.panel_tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.panel_tabs.tabBar().setExpanding(False)
        self.panel_tabs.tabBar().setUsesScrollButtons(True)
        self.panel_tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)

        self.notes_panel = NotesPanel()
        self.download_panel = DownloadManagerPanel()
        self.bookmark_panel = BookmarkSidePanel(main_window=self.main_window)
        self.history_panel = HistorySidePanel(main_window=self.main_window)
        self.site_rule_panel = SiteRuleSidePanel(main_window=self.main_window)
        self.tools_panel = None
        self.tools_placeholder = QWidget()

        self.panel_tabs.addTab(self.notes_panel, qta.icon('fa5s.sticky-note'), "メモ")
        self.panel_tabs.addTab(self.download_panel, qta.icon('fa5s.download'), "ダウンロード")
        self.panel_tabs.addTab(self.bookmark_panel, qta.icon('fa5s.star'), "ブックマーク")
        self.panel_tabs.addTab(self.history_panel, qta.icon('fa5s.history'), "履歴")
        self.panel_tabs.addTab(self.site_rule_panel, qta.icon('fa5s.user-cog'), "サイトルール")
        self.panel_tabs.addTab(self.tools_placeholder, qta.icon('fa5s.toolbox'), "Tools Hub")
        self.tools_tab_index = self.panel_tabs.indexOf(self.tools_placeholder)
        self.panel_tabs.currentChanged.connect(self._on_tab_changed)

        layout.addWidget(self.panel_tabs)

    def _on_tab_changed(self, index):
        if index == self.panel_tabs.indexOf(self.bookmark_panel):
            self.bookmark_panel.refresh()
        if index == self.panel_tabs.indexOf(self.history_panel):
            self.history_panel.refresh()
        if index == self.panel_tabs.indexOf(self.site_rule_panel):
            self.site_rule_panel.load_current_site()
        if index != self.tools_tab_index or self.tools_panel is not None:
            return
        if self.main_window and not self.main_window.is_tool_feature_enabled('tools_hub'):
            return
        self.ensure_tools_panel()

    def ensure_tools_panel(self):
        if self.tools_panel is not None:
            return self.tools_panel
        current_index = self.panel_tabs.currentIndex()
        placeholder_index = self.panel_tabs.indexOf(self.tools_placeholder)
        if placeholder_index != -1:
            self.tools_tab_index = placeholder_index
        self.tools_panel = ToolsHubPanel(main_window=self.main_window)
        if placeholder_index != -1:
            self.panel_tabs.removeTab(placeholder_index)
        self.panel_tabs.insertTab(self.tools_tab_index, self.tools_panel, qta.icon('fa5s.toolbox'), "Tools Hub")
        if current_index == self.tools_tab_index:
            self.panel_tabs.setCurrentWidget(self.tools_panel)
        return self.tools_panel


class UpdateCheckWorker(QThread):
    update_available = Signal(dict)
    up_to_date = Signal(str)
    failed = Signal(str)

    def __init__(self, current_version, repo, parent=None):
        super().__init__(parent)
        self.current_version = str(current_version or "")
        self.repo = str(repo or "").strip()

    def run(self):
        if not self.repo:
            self.failed.emit("GitHubリポジトリ設定が空です。")
            return
        api_url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        try:
            req = Request(
                api_url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": f"VerX/{APP_VERSION}",
                },
            )
            with urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if not isinstance(data, dict):
                self.failed.emit("GitHubレスポンスが不正です。")
                return
            latest_tag = str(data.get("tag_name") or data.get("name") or "").strip()
            release_url = str(data.get("html_url") or "").strip()
            assets = data.get("assets")
            if not isinstance(assets, list):
                assets = []
            first_asset_url = ""
            first_asset_name = ""
            for item in assets:
                if not isinstance(item, dict):
                    continue
                dl = str(item.get("browser_download_url") or "").strip()
                if dl:
                    first_asset_url = dl
                    first_asset_name = str(item.get("name") or "").strip()
                    break
            if not latest_tag:
                self.failed.emit("最新バージョンのタグ取得に失敗しました。")
                return
            payload = {
                "latest_version": latest_tag,
                "release_url": release_url,
                "asset_url": first_asset_url,
                "asset_name": first_asset_name,
                "repo": self.repo,
            }
            if _is_newer_version(latest_tag, self.current_version):
                self.update_available.emit(payload)
            else:
                self.up_to_date.emit(latest_tag)
        except Exception as e:
            self.failed.emit(str(e))


def sanitize_extension_key(value, fallback="extension"):
    key = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower())
    key = key.strip("-_")
    return key or fallback


class VerxExtensionAPI:
    def __init__(self, manager, extension_id, manifest=None):
        self.manager = manager
        self.main_window = manager.main_window
        self.extension_id = sanitize_extension_key(extension_id)
        self.manifest = manifest if isinstance(manifest, dict) else {}

    def register_command(self, name, handler, description="", usage="", aliases=None, arg_schema=None, completion_provider=None):
        return self.manager.register_command(
            self.extension_id,
            name,
            handler,
            description=description,
            usage=usage,
            aliases=aliases,
            arg_schema=arg_schema,
            completion_provider=completion_provider,
        )

    def register_page(self, slug, title, renderer, description=""):
        return self.manager.register_page(
            self.extension_id,
            slug,
            title,
            renderer,
            description=description,
        )

    def show_message(self, text, timeout=3500):
        if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
            self.main_window.status_bar.showMessage(str(text), int(timeout))

    def show_info(self, title, text):
        if not self.manager.check_extension_permission(self.extension_id, "ui.dialog"):
            self.show_message("この拡張には dialog 権限がありません", 4500)
            return False
        QMessageBox.information(self.main_window, str(title or "Info"), str(text or ""))
        return True

    def show_warning(self, title, text):
        if not self.manager.check_extension_permission(self.extension_id, "ui.dialog"):
            self.show_message("この拡張には dialog 権限がありません", 4500)
            return False
        QMessageBox.warning(self.main_window, str(title or "Warning"), str(text or ""))
        return True

    def show_error(self, title, text):
        if not self.manager.check_extension_permission(self.extension_id, "ui.dialog"):
            self.show_message("この拡張には dialog 権限がありません", 4500)
            return False
        QMessageBox.critical(self.main_window, str(title or "Error"), str(text or ""))
        return True

    def ask_confirm(self, title, text, default=False):
        if not self.manager.check_extension_permission(self.extension_id, "ui.dialog"):
            self.show_message("この拡張には dialog 権限がありません", 4500)
            return False
        buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        default_button = QMessageBox.StandardButton.Yes if default else QMessageBox.StandardButton.No
        result = QMessageBox.question(self.main_window, str(title or "Confirm"), str(text or ""), buttons, default_button)
        return result == QMessageBox.StandardButton.Yes

    def ask_text(self, title, label, default_text=""):
        if not self.manager.check_extension_permission(self.extension_id, "ui.dialog"):
            self.show_message("この拡張には dialog 権限がありません", 4500)
            return {"accepted": False, "value": ""}
        value, ok = QInputDialog.getText(
            self.main_window,
            str(title or "Input"),
            str(label or "Value"),
            text=str(default_text or ""),
        )
        return {
            "accepted": bool(ok),
            "value": str(value or ""),
        }

    def open_url(self, url, new_tab=True, label="Extension"):
        if not self.manager.check_extension_permission(self.extension_id, "network.open_url"):
            self.show_message("この拡張には open_url 権限がありません", 4500)
            return False
        qurl = url if isinstance(url, QUrl) else QUrl.fromUserInput(str(url or ""))
        if not qurl.isValid() or not qurl.toString().strip():
            return False
        if new_tab:
            self.main_window.add_new_tab(qurl, label)
        else:
            browser = self.main_window.tabs.currentWidget()
            if browser:
                browser.setUrl(qurl)
        return True

    def open_private_url(self, url, label="Private Extension"):
        if not self.manager.check_extension_permission(self.extension_id, "network.open_url"):
            self.show_message("この拡張には open_url 権限がありません", 4500)
            return False
        qurl = url if isinstance(url, QUrl) else QUrl.fromUserInput(str(url or ""))
        if not qurl.isValid() or not qurl.toString().strip():
            return False
        self.main_window.add_private_tab(qurl)
        return True

    def get_manifest(self):
        return dict(self.manifest)

    def get_permissions(self):
        return self.manager.get_extension_permissions(self.extension_id)

    def has_permission(self, name):
        return self.manager.check_extension_permission(self.extension_id, name)

    def make_extension_url(self, slug="", query=None):
        return self.manager.build_extension_url(self.extension_id, slug, query=query)

    def open_extension_page(self, slug, new_tab=True, query=None):
        page_id = self.manager.make_page_id(self.extension_id, slug)
        return self.manager.open_extension_page(page_id, new_tab=new_tab, query=query)

    def render_html_page(self, title="", body="", head="", lang="ja"):
        page_title = html.escape(str(title or self.manifest.get("name") or self.extension_id))
        body_html = str(body or "")
        head_html = str(head or "").strip()
        return f"""<!doctype html>
<html lang="{html.escape(str(lang or 'ja'))}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title}</title>
  {head_html}
</head>
<body>{body_html}</body>
</html>"""

    def get_current_tab_info(self):
        return self.manager.get_current_tab_info()

    def list_tabs(self):
        return self.manager.list_tabs()

    def get_tab_info(self, index=None):
        return self.manager.get_tab_info(index=index)

    def switch_tab(self, index):
        return self.manager.switch_tab(index)

    def close_tab(self, index=None):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.close_tab(index=index)

    def reload_tab(self, index=None, hard=False):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.reload_tab(index=index, hard=hard)

    def navigate_tab(self, url, index=None):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.navigate_tab(url, index=index)

    def set_tab_html(self, html_text, base_url="about:blank", index=None):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.set_tab_html(html_text, base_url=base_url, index=index)

    def go_back(self, index=None):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.go_back(index=index)

    def go_forward(self, index=None):
        if not self.manager.check_extension_permission(self.extension_id, "tabs.control"):
            self.show_message("この拡張には tabs.control 権限がありません", 4500)
            return False
        return self.manager.go_forward(index=index)

    def add_menu_action(self, title, handler, menu_path="拡張機能", tooltip="", shortcut=""):
        if not self.manager.check_extension_permission(self.extension_id, "ui.menu"):
            self.show_message("この拡張には ui.menu 権限がありません", 4500)
            return False
        return self.manager.register_menu_action(
            self.extension_id,
            menu_path,
            title,
            handler,
            tooltip=tooltip,
            shortcut=shortcut,
        )

    def add_toolbar_action(self, title, handler, tooltip="", shortcut="", toolbar_name="拡張"):
        if not self.manager.check_extension_permission(self.extension_id, "ui.toolbar"):
            self.show_message("この拡張には ui.toolbar 権限がありません", 4500)
            return False
        return self.manager.register_toolbar_action(
            self.extension_id,
            toolbar_name,
            title,
            handler,
            tooltip=tooltip,
            shortcut=shortcut,
        )

    def get_settings_schema(self):
        return self.manager.get_extension_settings_schema(self.extension_id)

    def get_settings(self):
        return self.manager.load_extension_settings(self.extension_id)

    def get_setting(self, key, default=None):
        settings = self.get_settings()
        if not isinstance(settings, dict):
            return default
        return settings.get(str(key), default)

    def set_setting(self, key, value):
        settings = self.get_settings()
        if not isinstance(settings, dict):
            settings = {}
        settings[str(key)] = value
        self.manager.save_extension_settings(self.extension_id, settings)
        return value

    def open_settings_dialog(self):
        if not self.manager.check_extension_permission(self.extension_id, "storage.settings"):
            self.show_message("この拡張には storage.settings 権限がありません", 4500)
            return False
        return self.manager.open_extension_settings_dialog(self.extension_id)

    def select_open_file(self, title="ファイルを選択", directory="", file_filter="All Files (*.*)"):
        if not self.manager.check_extension_permission(self.extension_id, "files.dialog"):
            self.show_message("この拡張には files.dialog 権限がありません", 4500)
            return ""
        path, _selected = QFileDialog.getOpenFileName(
            self.main_window,
            str(title or "ファイルを選択"),
            str(directory or ""),
            str(file_filter or "All Files (*.*)"),
        )
        return str(path or "")

    def select_save_file(self, title="保存先を選択", directory="", file_filter="All Files (*.*)"):
        if not self.manager.check_extension_permission(self.extension_id, "files.dialog"):
            self.show_message("この拡張には files.dialog 権限がありません", 4500)
            return ""
        path, _selected = QFileDialog.getSaveFileName(
            self.main_window,
            str(title or "保存先を選択"),
            str(directory or ""),
            str(file_filter or "All Files (*.*)"),
        )
        return str(path or "")

    def select_directory(self, title="フォルダを選択", directory=""):
        if not self.manager.check_extension_permission(self.extension_id, "files.dialog"):
            self.show_message("この拡張には files.dialog 権限がありません", 4500)
            return ""
        path = QFileDialog.getExistingDirectory(
            self.main_window,
            str(title or "フォルダを選択"),
            str(directory or ""),
        )
        return str(path or "")

    def notify(self, title, text="", level="info", timeout=5000):
        if not self.manager.check_extension_permission(self.extension_id, "notifications.send"):
            self.show_message("この拡張には notifications.send 権限がありません", 4500)
            return False
        return self.manager.notify_extension(
            self.extension_id,
            title=title,
            text=text,
            level=level,
            timeout=timeout,
        )

    def log(self, message, level="info"):
        return self.manager.add_extension_log(self.extension_id, message, level=level)

    def get_logs(self, limit=50):
        return self.manager.get_extension_logs(self.extension_id, limit=limit)

    def clear_logs(self):
        return self.manager.clear_extension_logs(self.extension_id)

    def open_log_dialog(self):
        return self.manager.open_extension_log_dialog(self.extension_id)

    def run_in_background(self, name, handler, payload=None, notify=True):
        return self.manager.run_extension_background_task(
            self.extension_id,
            name,
            handler,
            payload=payload,
            notify=notify,
        )

    def get_app_info(self):
        return {
            "app_name": "VERX",
            "app_version": APP_VERSION,
            "extension_id": self.extension_id,
            "profile": getattr(self.main_window, "active_profile_name", DEFAULT_PROFILE_NAME),
        }

    def get_extension_dir(self):
        return self.manager.get_extension_dir(self.extension_id)

    def get_asset_path(self, relative_path=""):
        return self.manager.get_extension_asset_path(self.extension_id, relative_path)

    def make_asset_url(self, relative_path=""):
        return self.manager.build_extension_asset_url(self.extension_id, relative_path)

    def http_get_text(self, url, headers=None, timeout=8.0, encoding="utf-8"):
        if not self.manager.check_extension_permission(self.extension_id, "network.http"):
            self.show_message("この拡張には network.http 権限がありません", 4500)
            return ""
        return self.manager.http_get_text(url, headers=headers, timeout=timeout, encoding=encoding)

    def http_get_json(self, url, headers=None, timeout=8.0):
        if not self.manager.check_extension_permission(self.extension_id, "network.http"):
            self.show_message("この拡張には network.http 権限がありません", 4500)
            return {}
        return self.manager.http_get_json(url, headers=headers, timeout=timeout)

    def read_asset_text(self, relative_path, encoding="utf-8"):
        return self.manager.read_extension_asset_text(self.extension_id, relative_path, encoding=encoding)

    def get_storage(self, default=None):
        return self.manager.load_extension_storage(self.extension_id, default=default)

    def save_storage(self, payload):
        return self.manager.save_extension_storage(self.extension_id, payload)

    def get_value(self, key, default=None):
        storage = self.get_storage(default={})
        if not isinstance(storage, dict):
            return default
        return storage.get(str(key), default)

    def set_value(self, key, value):
        storage = self.get_storage(default={})
        if not isinstance(storage, dict):
            storage = {}
        storage[str(key)] = value
        self.save_storage(storage)
        return value

    def delete_value(self, key):
        storage = self.get_storage(default={})
        if not isinstance(storage, dict):
            return False
        removed = str(key) in storage
        if removed:
            del storage[str(key)]
            self.save_storage(storage)
        return removed

    def list_extensions(self):
        return self.manager.list_extensions()

    def list_commands(self):
        return self.manager.list_commands()

    def get_command_suggestions(self, prefix=""):
        return self.manager.get_command_suggestions(prefix=prefix)

    def parse_command_args(self, arg, schema):
        return self.manager.parse_command_args(arg, schema)

    def list_pages(self):
        return self.manager.list_pages()

    def execute_command(self, name, arg="", show_message=False):
        result = self.manager.execute_command_with_result(name, arg=arg, show_message=show_message)
        if not result["handled"]:
            raise KeyError(f"command not found: {name}")
        if result["error"]:
            raise RuntimeError(result["error"])
        return result["result"]

    def on_event(self, name, handler):
        return self.manager.register_event_listener(self.extension_id, name, handler)

    def emit_event(self, name, payload=None):
        return self.manager.emit_event(name, payload=payload, source_extension_id=self.extension_id)

    def reload_extensions(self):
        return self.main_window.reload_verx_extensions(show_status=True)

    def refresh_api_home(self):
        browser = self.main_window.tabs.currentWidget() if hasattr(self.main_window, "tabs") else None
        if browser and browser.url().scheme().lower() == "verx" and browser.url().host().strip().lower() == "api":
            browser.setHtml(self.manager.build_api_home_html(), QUrl("verx://api"))
            return True
        return False


class VerxApiManager:
    def __init__(self, main_window):
        self.main_window = main_window
        self.commands = {}
        self.command_aliases = {}
        self.pages = {}
        self.extensions = {}
        self.load_errors = []
        self.event_listeners = {}
        self.menu_actions = []
        self.toolbar_actions = []
        self._live_ui_actions = []
        self._extension_menu_cache = {}
        self._extension_toolbars = {}
        self.background_tasks = {}

    def make_page_id(self, extension_id, slug):
        return f"{sanitize_extension_key(extension_id)}/{sanitize_extension_key(slug, 'page')}"

    def extension_directories(self):
        return [PROJECT_EXTENSIONS_DIR, USER_EXTENSIONS_DIR]

    def user_extension_dir(self):
        return USER_EXTENSIONS_DIR

    def extension_storage_key(self, extension_id):
        return f"{DATA_KEY_EXTENSION_STORAGE}:{sanitize_extension_key(extension_id)}"

    def extension_settings_key(self, extension_id):
        return f"{DATA_KEY_EXTENSION_SETTINGS}:{sanitize_extension_key(extension_id)}"

    def extension_logs_key(self, extension_id):
        return f"{DATA_KEY_EXTENSION_LOGS}:{sanitize_extension_key(extension_id)}"

    def get_extension_permissions(self, extension_id):
        ext = self.extensions.get(sanitize_extension_key(extension_id), {})
        return list(ext.get("permissions", []))

    def check_extension_permission(self, extension_id, name):
        permissions = self.get_extension_permissions(extension_id)
        if not permissions:
            return True
        key = str(name or "").strip().lower()
        return "*" in permissions or key in permissions

    def get_extension_settings_schema(self, extension_id):
        ext = self.extensions.get(sanitize_extension_key(extension_id), {})
        schema = ext.get("settings_schema", [])
        return [dict(item) for item in schema if isinstance(item, dict)]

    def add_extension_log(self, extension_id, message, level="info"):
        ext_id = sanitize_extension_key(extension_id)
        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "level": str(level or "info").strip().lower() or "info",
            "message": str(message or "").strip(),
        }
        items = _data_load(self.extension_logs_key(ext_id), default=[], legacy_path=None)
        if not isinstance(items, list):
            items = []
        items.append(entry)
        if len(items) > 300:
            items = items[-300:]
        _data_save(self.extension_logs_key(ext_id), items, legacy_path=None)
        return entry

    def get_extension_logs(self, extension_id, limit=50):
        ext_id = sanitize_extension_key(extension_id)
        items = _data_load(self.extension_logs_key(ext_id), default=[], legacy_path=None)
        if not isinstance(items, list):
            items = []
        try:
            count = max(1, int(limit))
        except Exception:
            count = 50
        return items[-count:]

    def clear_extension_logs(self, extension_id):
        _data_save(self.extension_logs_key(extension_id), [], legacy_path=None)
        return True

    def notify_extension(self, extension_id, title, text="", level="info", timeout=5000):
        ext_id = sanitize_extension_key(extension_id)
        title_text = str(title or "").strip()
        body_text = str(text or "").strip()
        level_text = str(level or "info").strip().lower() or "info"
        line = title_text if not body_text else f"{title_text}: {body_text}"
        self.add_extension_log(ext_id, line, level=level_text)
        if hasattr(self.main_window, "status_bar") and self.main_window.status_bar:
            self.main_window.status_bar.showMessage(f"[{ext_id}] {line}", int(timeout))
        return True

    def make_browser_event_payload(self, browser, **extra):
        payload = self.get_current_tab_info()
        if browser and hasattr(self.main_window, "tabs"):
            index = self.main_window.tabs.indexOf(browser)
            if index >= 0:
                payload = self.get_tab_info(index=index)
        payload.update(extra)
        return payload

    def _get_browser_by_index(self, index=None):
        if not hasattr(self.main_window, "tabs"):
            return None, -1
        if index is None:
            resolved_index = self.main_window.tabs.currentIndex()
        else:
            try:
                resolved_index = int(index)
            except Exception:
                return None, -1
        if resolved_index < 0 or resolved_index >= self.main_window.tabs.count():
            return None, -1
        return self.main_window.tabs.widget(resolved_index), resolved_index

    def get_tab_info(self, index=None):
        browser, resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return {"index": -1, "title": "", "url": "", "is_private": False, "active": False}
        try:
            title = browser.page().title() or self.main_window.tabs.tabText(resolved_index) or ""
        except Exception:
            title = ""
        try:
            url = browser.url().toString()
        except Exception:
            url = ""
        return {
            "index": resolved_index,
            "title": title,
            "url": url,
            "is_private": bool(getattr(browser, "is_private", False)),
            "active": resolved_index == self.main_window.tabs.currentIndex(),
        }

    def get_current_tab_info(self):
        return self.get_tab_info(index=None)

    def list_tabs(self):
        items = []
        if not hasattr(self.main_window, "tabs"):
            return items
        for i in range(self.main_window.tabs.count()):
            items.append(self.get_tab_info(index=i))
        return items

    def switch_tab(self, index):
        browser, resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        self.main_window.tabs.setCurrentIndex(resolved_index)
        return True

    def close_tab(self, index=None):
        browser, resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        self.main_window.close_current_tab(resolved_index)
        return True

    def reload_tab(self, index=None, hard=False):
        browser, _resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        if hard:
            browser.page().triggerAction(QWebEnginePage.WebAction.ReloadAndBypassCache)
        else:
            browser.reload()
        return True

    def navigate_tab(self, url, index=None):
        browser, _resolved_index = self._get_browser_by_index(index=index)
        qurl = url if isinstance(url, QUrl) else QUrl.fromUserInput(str(url or ""))
        if not browser or not qurl.isValid() or not qurl.toString().strip():
            return False
        browser.setUrl(qurl)
        return True

    def set_tab_html(self, html_text, base_url="about:blank", index=None):
        browser, _resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        qurl = base_url if isinstance(base_url, QUrl) else QUrl.fromUserInput(str(base_url or "about:blank"))
        browser.setHtml(str(html_text or ""), qurl)
        return True

    def go_back(self, index=None):
        browser, _resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        browser.back()
        return True

    def go_forward(self, index=None):
        browser, _resolved_index = self._get_browser_by_index(index=index)
        if not browser:
            return False
        browser.forward()
        return True

    def _normalize_menu_path(self, menu_path):
        if isinstance(menu_path, str):
            parts = [x.strip() for x in menu_path.split("/") if x.strip()]
        elif isinstance(menu_path, (list, tuple)):
            parts = [str(x).strip() for x in menu_path if str(x).strip()]
        else:
            parts = []
        return parts or ["拡張機能"]

    def _ensure_menu_path(self, menu_path):
        if not hasattr(self.main_window, "main_menu") or self.main_window.main_menu is None:
            return None
        current_menu = self.main_window.main_menu
        cache_key_parts = []
        for label in self._normalize_menu_path(menu_path):
            cache_key_parts.append(label)
            cache_key = "/".join(cache_key_parts)
            cached = self._extension_menu_cache.get(cache_key)
            if cached is not None:
                current_menu = cached
                continue
            next_menu = current_menu.addMenu(label)
            self._extension_menu_cache[cache_key] = next_menu
            current_menu = next_menu
        return current_menu

    def _ensure_extension_toolbar(self, toolbar_name):
        key = str(toolbar_name or "拡張").strip() or "拡張"
        toolbar = self._extension_toolbars.get(key)
        if toolbar is not None:
            return toolbar
        toolbar = QToolBar(key)
        self.main_window.addToolBar(toolbar)
        self._extension_toolbars[key] = toolbar
        return toolbar

    def _invoke_ui_handler(self, extension_id, handler):
        ext = self.extensions.get(sanitize_extension_key(extension_id))
        api = ext.get("api") if ext else None
        try:
            return handler(api)
        except Exception as e:
            self.load_errors.append({
                "path": ext.get("source_path", "") if ext else "",
                "error": f"ui-action:{extension_id}: {e}",
            })
            if api:
                api.show_message(f"拡張UIアクションエラー: {e}", 5000)
            return None

    def _attach_menu_action(self, info):
        if not hasattr(self.main_window, "main_menu") or self.main_window.main_menu is None:
            return None
        menu = self._ensure_menu_path(info.get("menu_path"))
        if menu is None:
            return None
        action = QAction(str(info.get("title") or "Action"), self.main_window)
        tip = str(info.get("tooltip") or "").strip()
        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)
        shortcut = str(info.get("shortcut") or "").strip()
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda _checked=False, ext_id=info["extension_id"], handler=info["handler"]: self._invoke_ui_handler(ext_id, handler))
        menu.addAction(action)
        info["qaction"] = action
        info["menu_obj"] = menu
        self._live_ui_actions.append(action)
        return action

    def _attach_toolbar_action(self, info):
        if not hasattr(self.main_window, "addToolBar"):
            return None
        toolbar = self._ensure_extension_toolbar(info.get("toolbar_name") or "拡張")
        action = QAction(str(info.get("title") or "Action"), self.main_window)
        tip = str(info.get("tooltip") or "").strip()
        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)
        shortcut = str(info.get("shortcut") or "").strip()
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(lambda _checked=False, ext_id=info["extension_id"], handler=info["handler"]: self._invoke_ui_handler(ext_id, handler))
        toolbar.addAction(action)
        info["qaction"] = action
        info["toolbar_obj"] = toolbar
        self._live_ui_actions.append(action)
        return action

    def _clear_extension_ui_actions(self):
        for info in self.menu_actions:
            action = info.get("qaction")
            menu = info.get("menu_obj")
            if action is not None and menu is not None:
                try:
                    menu.removeAction(action)
                except Exception:
                    pass
                try:
                    action.deleteLater()
                except Exception:
                    pass
            info.pop("qaction", None)
            info.pop("menu_obj", None)
        for info in self.toolbar_actions:
            action = info.get("qaction")
            toolbar = info.get("toolbar_obj")
            if action is not None and toolbar is not None:
                try:
                    toolbar.removeAction(action)
                except Exception:
                    pass
                try:
                    action.deleteLater()
                except Exception:
                    pass
            info.pop("qaction", None)
            info.pop("toolbar_obj", None)
        self._live_ui_actions = []

    def refresh_extension_ui_actions(self):
        self._clear_extension_ui_actions()
        for info in self.menu_actions:
            self._attach_menu_action(info)
        for info in self.toolbar_actions:
            self._attach_toolbar_action(info)
        return {
            "menu_actions": len(self.menu_actions),
            "toolbar_actions": len(self.toolbar_actions),
        }

    def get_extension_dir(self, extension_id):
        ext = self.extensions.get(sanitize_extension_key(extension_id))
        if ext is None:
            return ""
        source_path = os.path.abspath(str(ext.get("source_path") or ""))
        if not source_path:
            return ""
        return os.path.dirname(source_path)

    def _normalize_extension_query(self, query=None):
        if query is None:
            return ""
        if isinstance(query, str):
            return query.lstrip("?")
        if not isinstance(query, dict):
            raise TypeError("query must be dict, str, or None")
        pairs = []
        for key, value in query.items():
            key_text = str(key or "").strip()
            if not key_text:
                continue
            if isinstance(value, (list, tuple)):
                values = value
            else:
                values = [value]
            for item in values:
                if item is None:
                    pairs.append((key_text, ""))
                else:
                    pairs.append((key_text, str(item)))
        return urlencode(pairs, doseq=True)

    def build_extension_url(self, extension_id, slug="", query=None):
        page_id = self.make_page_id(extension_id, slug or "page")
        base = f"verx://extension/{page_id}"
        query_text = self._normalize_extension_query(query)
        return f"{base}?{query_text}" if query_text else base

    def build_extension_asset_url(self, extension_id, relative_path=""):
        asset_path = self.get_extension_asset_path(extension_id, relative_path)
        return QUrl.fromLocalFile(asset_path).toString()

    def ensure_extension_directories(self):
        for folder in self.extension_directories():
            try:
                os.makedirs(folder, exist_ok=True)
            except Exception:
                pass

    def iter_extension_files(self):
        seen = set()
        for folder in self.extension_directories():
            if not os.path.isdir(folder):
                continue
            try:
                names = sorted(os.listdir(folder))
            except Exception:
                continue
            for name in names:
                if not name.lower().endswith(".py"):
                    continue
                if name.startswith("_"):
                    continue
                path = os.path.abspath(os.path.join(folder, name))
                if path in seen:
                    continue
                seen.add(path)
                yield path

    def register_extension(self, extension_id, manifest, api, source_path):
        ext_id = sanitize_extension_key(extension_id)
        permissions = []
        raw_permissions = (manifest or {}).get("permissions", [])
        if isinstance(raw_permissions, (list, tuple)):
            permissions = [str(x).strip().lower() for x in raw_permissions if str(x).strip()]
        settings_schema = []
        raw_settings = (manifest or {}).get("settings", [])
        if isinstance(raw_settings, (list, tuple)):
            for item in raw_settings:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("key") or "").strip()
                if not key:
                    continue
                entry = dict(item)
                entry["key"] = key
                entry["type"] = str(item.get("type") or "text").strip().lower() or "text"
                settings_schema.append(entry)
        meta = {
            "id": ext_id,
            "name": str((manifest or {}).get("name") or ext_id),
            "version": str((manifest or {}).get("version") or "0.1.0"),
            "description": str((manifest or {}).get("description") or "").strip(),
            "author": str((manifest or {}).get("author") or "").strip(),
            "manifest": dict(manifest or {}),
            "permissions": permissions,
            "settings_schema": settings_schema,
            "source_path": source_path,
            "api": api,
            "commands": [],
            "pages": [],
        }
        self.extensions[ext_id] = meta
        return meta

    def register_menu_action(self, extension_id, menu_path, title, handler, tooltip="", shortcut=""):
        if not callable(handler):
            raise TypeError("handler must be callable")
        info = {
            "extension_id": sanitize_extension_key(extension_id),
            "menu_path": self._normalize_menu_path(menu_path),
            "title": str(title or "Action").strip() or "Action",
            "handler": handler,
            "tooltip": str(tooltip or "").strip(),
            "shortcut": str(shortcut or "").strip(),
        }
        self.menu_actions.append(info)
        self._attach_menu_action(info)
        return {
            "menu_path": "/".join(info["menu_path"]),
            "title": info["title"],
        }

    def register_toolbar_action(self, extension_id, toolbar_name, title, handler, tooltip="", shortcut=""):
        if not callable(handler):
            raise TypeError("handler must be callable")
        info = {
            "extension_id": sanitize_extension_key(extension_id),
            "toolbar_name": str(toolbar_name or "拡張").strip() or "拡張",
            "title": str(title or "Action").strip() or "Action",
            "handler": handler,
            "tooltip": str(tooltip or "").strip(),
            "shortcut": str(shortcut or "").strip(),
        }
        self.toolbar_actions.append(info)
        self._attach_toolbar_action(info)
        return {
            "toolbar_name": info["toolbar_name"],
            "title": info["title"],
        }

    def list_extensions(self):
        items = []
        for ext_id in sorted(self.extensions.keys()):
            meta = self.extensions.get(ext_id, {})
            source_path = os.path.abspath(str(meta.get("source_path") or ""))
            items.append({
                "id": ext_id,
                "name": str(meta.get("name") or ext_id),
                "version": str(meta.get("version") or "0.1.0"),
                "description": str(meta.get("description") or "").strip(),
                "author": str(meta.get("author") or "").strip(),
                "source_path": source_path,
                "commands": list(meta.get("commands", [])),
                "pages": list(meta.get("pages", [])),
                "permissions": list(meta.get("permissions", [])),
                "settings_schema": [dict(x) for x in meta.get("settings_schema", [])],
                "is_builtin": source_path.startswith(os.path.abspath(PROJECT_EXTENSIONS_DIR)),
                "is_user": source_path.startswith(os.path.abspath(USER_EXTENSIONS_DIR)),
            })
        return items

    def list_commands(self):
        items = []
        for name in sorted(self.commands.keys()):
            info = self.commands.get(name, {})
            items.append({
                "name": name,
                "extension_id": str(info.get("extension_id") or ""),
                "description": str(info.get("description") or "").strip(),
                "usage": str(info.get("usage") or "").strip(),
                "aliases": list(info.get("aliases", [])),
                "command_line": ":" + str(name or ""),
                "arg_schema": copy.deepcopy(info.get("arg_schema", [])),
                "has_completion_provider": bool(info.get("completion_provider")),
            })
        return items

    def _normalize_command_schema(self, schema):
        normalized = []
        if not isinstance(schema, (list, tuple)):
            return normalized
        for item in schema:
            if not isinstance(item, dict):
                continue
            field_name = sanitize_extension_key(item.get("name"))
            if not field_name:
                continue
            field_type = str(item.get("type") or "str").strip().lower()
            if field_type not in ("str", "int", "float", "bool"):
                field_type = "str"
            choices = []
            raw_choices = item.get("choices", [])
            if isinstance(raw_choices, (list, tuple)):
                choices = [str(choice) for choice in raw_choices if str(choice).strip()]
            normalized.append({
                "name": field_name,
                "type": field_type,
                "required": bool(item.get("required", False)),
                "default": item.get("default"),
                "rest": bool(item.get("rest", False)),
                "choices": choices,
                "description": str(item.get("description") or "").strip(),
            })
        return normalized

    def _convert_command_arg_value(self, field, raw_value):
        value = raw_value
        field_type = str(field.get("type") or "str").strip().lower()
        if field_type == "int":
            return int(str(value).strip())
        if field_type == "float":
            return float(str(value).strip())
        if field_type == "bool":
            text = str(value).strip().lower()
            if text in ("1", "true", "yes", "y", "on"):
                return True
            if text in ("0", "false", "no", "n", "off"):
                return False
            raise ValueError(f"invalid bool: {value}")
        return str(value)

    def format_command_schema(self, schema):
        parts = []
        for field in self._normalize_command_schema(schema):
            label = f"{field['name']}:{field['type']}"
            if field.get("choices"):
                label += "[" + "|".join(field.get("choices", [])) + "]"
            if field.get("rest"):
                label += "..."
            if not field.get("required") and field.get("default") is not None:
                label += f"={field.get('default')}"
            parts.append(label)
        return ", ".join(parts)

    def parse_command_args(self, arg, schema):
        fields = self._normalize_command_schema(schema)
        if not fields:
            return {}
        text = str(arg or "").strip()
        tokens = shlex.split(text) if text else []
        parsed = {}
        index = 0
        for field in fields:
            raw_value = None
            if field.get("rest"):
                raw_value = " ".join(tokens[index:]).strip()
                index = len(tokens)
            elif index < len(tokens):
                raw_value = tokens[index]
                index += 1
            if raw_value in (None, ""):
                if field.get("default") is not None:
                    parsed[field["name"]] = field.get("default")
                    continue
                if field.get("required"):
                    raise ValueError(f"missing argument: {field['name']}")
                parsed[field["name"]] = None
                continue
            value = self._convert_command_arg_value(field, raw_value)
            choices = field.get("choices", [])
            if choices and str(value) not in choices:
                raise ValueError(f"invalid value for {field['name']}: {value}")
            parsed[field["name"]] = value
        if index < len(tokens):
            raise ValueError("too many arguments")
        return parsed

    def get_command_suggestions(self, prefix=""):
        text = str(prefix or "").strip()
        if text.startswith("!") or text.startswith(":"):
            text = text[1:].strip()
        cmd_part, sep, arg_part = text.partition(" ")
        cmd_key = sanitize_extension_key(cmd_part)
        items = []
        if sep and cmd_key:
            resolved = self.command_aliases.get(cmd_key, cmd_key)
            info = self.commands.get(resolved)
            if info:
                provider = info.get("completion_provider")
                ext = self.extensions.get(info.get("extension_id", ""))
                api = ext.get("api") if ext else None
                if callable(provider):
                    try:
                        for raw_item in provider(api, arg_part):
                            if isinstance(raw_item, dict):
                                value = str(raw_item.get("value") or "").strip()
                                if not value:
                                    continue
                                desc = str(raw_item.get("description") or "").strip()
                            else:
                                value = str(raw_item or "").strip()
                                if not value:
                                    continue
                                desc = ""
                            command_text = ":" + resolved
                            if value:
                                command_text += " " + value
                            items.append({
                                "name": resolved,
                                "command": command_text,
                                "description": desc or str(info.get("description") or "").strip(),
                                "usage": str(info.get("usage") or "").strip(),
                                "aliases": list(info.get("aliases", [])),
                                "kind": "argument",
                            })
                    except Exception as e:
                        self.log_extension_message(
                            info.get("extension_id", ""),
                            f"completion provider error for {resolved}: {e}",
                            level="error",
                        )
            return items
        for name in sorted(self.commands.keys()):
            info = self.commands.get(name, {})
            aliases = list(info.get("aliases", []))
            haystack = " ".join([name] + aliases + [str(info.get("description") or ""), str(info.get("usage") or "")]).lower()
            if cmd_key and cmd_key not in haystack:
                continue
            items.append({
                "name": name,
                "command": ":" + name,
                "description": str(info.get("description") or "").strip(),
                "usage": str(info.get("usage") or "").strip(),
                "aliases": aliases,
                "arg_schema": copy.deepcopy(info.get("arg_schema", [])),
                "has_completion_provider": bool(info.get("completion_provider")),
                "kind": "command",
            })
        return items

    def list_pages(self):
        items = []
        for page_id in sorted(self.pages.keys()):
            info = self.pages.get(page_id, {})
            items.append({
                "page_id": page_id,
                "extension_id": str(info.get("extension_id") or ""),
                "slug": str(info.get("slug") or ""),
                "title": str(info.get("title") or page_id),
                "description": str(info.get("description") or "").strip(),
            })
        return items

    def get_extension_asset_path(self, extension_id, relative_path=""):
        base_dir = self.get_extension_dir(extension_id)
        if not base_dir:
            raise KeyError("拡張機能が見つかりません")
        rel = str(relative_path or "").replace("\\", "/").strip().lstrip("/")
        if not rel:
            return base_dir
        candidate = os.path.abspath(os.path.join(base_dir, rel))
        base_abs = os.path.abspath(base_dir)
        if os.path.commonpath([base_abs, candidate]) != base_abs:
            raise ValueError("拡張ディレクトリ外のパスにはアクセスできません")
        return candidate

    def read_extension_asset_text(self, extension_id, relative_path, encoding="utf-8"):
        asset_path = self.get_extension_asset_path(extension_id, relative_path)
        if not os.path.isfile(asset_path):
            raise FileNotFoundError("拡張アセットが見つかりません")
        with open(asset_path, "r", encoding=encoding) as f:
            return f.read()

    def http_get_text(self, url, headers=None, timeout=8.0, encoding="utf-8"):
        req_headers = {"User-Agent": "VerX-API/1.0"}
        if isinstance(headers, dict):
            for key, value in headers.items():
                key_text = str(key or "").strip()
                if key_text:
                    req_headers[key_text] = str(value or "")
        req = Request(str(url or "").strip(), headers=req_headers)
        with urlopen(req, timeout=max(0.5, float(timeout))) as response:
            data = response.read()
        return data.decode(str(encoding or "utf-8"), errors="replace")

    def http_get_json(self, url, headers=None, timeout=8.0):
        text = self.http_get_text(url, headers=headers, timeout=timeout, encoding="utf-8")
        parsed = json.loads(text)
        return parsed if isinstance(parsed, (dict, list)) else {"value": parsed}

    def run_extension_background_task(self, extension_id, name, handler, payload=None, notify=True):
        if not callable(handler):
            raise TypeError("handler must be callable")
        ext_id = sanitize_extension_key(extension_id)
        ext = self.extensions.get(ext_id)
        api = ext.get("api") if ext else None
        task_name = str(name or "task").strip() or "task"
        task_id = f"{ext_id}:{task_name}:{int(time.time() * 1000)}"
        self.background_tasks[task_id] = {
            "extension_id": ext_id,
            "name": task_name,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "status": "running",
        }
        self.add_extension_log(ext_id, f"task started: {task_name}", level="info")
        self.emit_event(
            "task-started",
            {"task_id": task_id, "extension_id": ext_id, "name": task_name, "payload": payload},
            source_extension_id=ext_id,
        )

        def _runner():
            try:
                result = handler(api, payload)
                self.background_tasks[task_id]["status"] = "completed"
                self.background_tasks[task_id]["result"] = result if isinstance(result, (str, int, float, bool, type(None), dict, list)) else str(result)
                self.add_extension_log(ext_id, f"task completed: {task_name}", level="info")
                if notify:
                    self.notify_extension(ext_id, f"Task completed", task_name, level="info", timeout=4000)
                self.emit_event(
                    "task-completed",
                    {"task_id": task_id, "extension_id": ext_id, "name": task_name, "result": self.background_tasks[task_id]["result"]},
                    source_extension_id=ext_id,
                )
            except Exception as e:
                self.background_tasks[task_id]["status"] = "failed"
                self.background_tasks[task_id]["error"] = str(e)
                self.add_extension_log(ext_id, f"task failed: {task_name} / {e}", level="error")
                if notify:
                    self.notify_extension(ext_id, f"Task failed", f"{task_name}: {e}", level="error", timeout=5000)
                self.emit_event(
                    "task-failed",
                    {"task_id": task_id, "extension_id": ext_id, "name": task_name, "error": str(e)},
                    source_extension_id=ext_id,
                )

        worker = threading.Thread(target=_runner, daemon=True, name=f"verx-ext-{ext_id}-{task_name}")
        self.background_tasks[task_id]["thread_name"] = worker.name
        worker.start()
        return task_id

    def load_extension_storage(self, extension_id, default=None):
        key = self.extension_storage_key(extension_id)
        return _data_load(key, default=default if default is not None else {}, legacy_path=None)

    def save_extension_storage(self, extension_id, payload):
        key = self.extension_storage_key(extension_id)
        return _data_save(key, payload, legacy_path=None)

    def load_extension_settings(self, extension_id):
        ext_id = sanitize_extension_key(extension_id)
        ext = self.extensions.get(ext_id, {})
        defaults = {}
        for item in ext.get("settings_schema", []):
            if isinstance(item, dict):
                defaults[str(item.get("key") or "")] = item.get("default")
        stored = _data_load(self.extension_settings_key(ext_id), default={}, legacy_path=None)
        if not isinstance(stored, dict):
            stored = {}
        merged = dict(defaults)
        merged.update(stored)
        return merged

    def save_extension_settings(self, extension_id, payload):
        key = self.extension_settings_key(extension_id)
        return _data_save(key, payload if isinstance(payload, dict) else {}, legacy_path=None)

    def open_extension_settings_dialog(self, extension_id):
        ext_id = sanitize_extension_key(extension_id)
        ext = self.extensions.get(ext_id)
        if ext is None:
            return False
        schema = ext.get("settings_schema", [])
        if not schema:
            QMessageBox.information(self.main_window, "拡張設定", "この拡張には設定項目がありません。")
            return False
        current = self.load_extension_settings(ext_id)
        dialog = QDialog(self.main_window)
        dialog.setWindowTitle(f"{ext.get('name', ext_id)} の設定")
        dialog.resize(460, 360)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        widgets = {}
        for item in schema:
            key = str(item.get("key") or "")
            field_type = str(item.get("type") or "text").strip().lower()
            label = str(item.get("label") or key)
            value = current.get(key, item.get("default"))
            if field_type == "bool":
                widget = QCheckBox()
                widget.setChecked(bool(value))
            elif field_type == "int":
                widget = QSpinBox()
                widget.setRange(int(item.get("min", -999999)), int(item.get("max", 999999)))
                try:
                    widget.setValue(int(value if value is not None else item.get("default", 0)))
                except Exception:
                    widget.setValue(int(item.get("default", 0) or 0))
            elif field_type == "select":
                widget = QComboBox()
                options = item.get("options", [])
                if isinstance(options, (list, tuple)):
                    for opt in options:
                        if isinstance(opt, dict):
                            widget.addItem(str(opt.get("label") or opt.get("value") or ""), opt.get("value"))
                        else:
                            widget.addItem(str(opt), str(opt))
                idx = widget.findData(value)
                if idx < 0:
                    idx = widget.findText(str(value or ""))
                if idx >= 0:
                    widget.setCurrentIndex(idx)
            else:
                widget = QLineEdit(str(value if value is not None else ""))
            desc = str(item.get("description") or "").strip()
            if desc:
                widget.setToolTip(desc)
            form.addRow(label, widget)
            widgets[key] = (field_type, widget)
        layout.addLayout(form)
        btn_row = QHBoxLayout()
        save_btn = QPushButton("保存")
        cancel_btn = QPushButton("キャンセル")
        cancel_btn.setObjectName("secondary_btn")
        btn_row.addStretch()
        btn_row.addWidget(save_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)
        save_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        payload = {}
        for key, (field_type, widget) in widgets.items():
            if field_type == "bool":
                payload[key] = bool(widget.isChecked())
            elif field_type == "int":
                payload[key] = int(widget.value())
            elif field_type == "select":
                payload[key] = widget.currentData()
            else:
                payload[key] = widget.text()
        self.save_extension_settings(ext_id, payload)
        self.emit_event(
            "settings-saved",
            {"extension_id": ext_id, "settings": payload},
            source_extension_id=ext_id,
        )
        return True

    def open_extension_log_dialog(self, extension_id):
        ext_id = sanitize_extension_key(extension_id)
        ext = self.extensions.get(ext_id)
        if ext is None:
            return False
        dialog = QDialog(self.main_window)
        dialog.setWindowTitle(f"{ext.get('name', ext_id)} のログ")
        dialog.resize(720, 420)
        layout = QVBoxLayout(dialog)
        viewer = QTextEdit(dialog)
        viewer.setReadOnly(True)
        logs = self.get_extension_logs(ext_id, limit=300)
        if logs:
            viewer.setPlainText(
                "\n".join(
                    f"[{item.get('timestamp', '')}] {item.get('level', 'info').upper()} {item.get('message', '')}"
                    for item in logs
                )
            )
        else:
            viewer.setPlainText("ログはありません。")
        layout.addWidget(viewer, 1)
        btn_row = QHBoxLayout()
        clear_btn = QPushButton("ログを消去")
        clear_btn.setObjectName("secondary_btn")
        close_btn = QPushButton("閉じる")
        btn_row.addWidget(clear_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
        def _clear_logs():
            self.clear_extension_logs(ext_id)
            viewer.setPlainText("ログはありません。")
        clear_btn.clicked.connect(_clear_logs)
        close_btn.clicked.connect(dialog.accept)
        dialog.exec()
        return True

    def register_event_listener(self, extension_id, name, handler):
        if not callable(handler):
            raise TypeError("handler must be callable")
        event_name = str(name or "").strip().lower()
        if not event_name:
            raise ValueError("event name is required")
        listener = {
            "extension_id": sanitize_extension_key(extension_id),
            "handler": handler,
        }
        listeners = self.event_listeners.setdefault(event_name, [])
        listeners.append(listener)
        return event_name

    def emit_event(self, name, payload=None, source_extension_id=""):
        event_name = str(name or "").strip().lower()
        if not event_name:
            return 0
        event_payload = payload if isinstance(payload, dict) else {"value": payload}
        listeners = list(self.event_listeners.get(event_name, [])) + list(self.event_listeners.get("*", []))
        dispatched = 0
        for listener in listeners:
            ext = self.extensions.get(listener.get("extension_id", ""))
            api = ext.get("api") if ext else None
            try:
                listener["handler"](
                    api,
                    {
                        "name": event_name,
                        "payload": event_payload,
                        "source_extension_id": sanitize_extension_key(source_extension_id, ""),
                    },
                )
                dispatched += 1
            except Exception as e:
                self.load_errors.append({
                    "path": ext.get("source_path", "") if ext else "",
                    "error": f"event:{event_name}: {e}",
                })
                if api:
                    api.show_message(f"拡張イベントエラー: {event_name} / {e}", 5000)
        return dispatched

    def _safe_extension_filename(self, path):
        base = os.path.basename(str(path or "").strip()) or "extension.py"
        name, ext = os.path.splitext(base)
        if ext.lower() != ".py":
            ext = ".py"
        safe = sanitize_extension_key(name, "extension")
        return f"{safe}{ext}"

    def _unique_user_extension_path(self, filename):
        self.ensure_extension_directories()
        target = os.path.join(USER_EXTENSIONS_DIR, filename)
        if not os.path.exists(target):
            return target
        stem, ext = os.path.splitext(filename)
        counter = 2
        while True:
            candidate = os.path.join(USER_EXTENSIONS_DIR, f"{stem}-{counter}{ext}")
            if not os.path.exists(candidate):
                return candidate
            counter += 1

    def import_extension_file(self, source_path):
        src = os.path.abspath(str(source_path or "").strip())
        if not src or not os.path.isfile(src):
            raise FileNotFoundError("拡張ファイルが見つかりません")
        if not src.lower().endswith(".py"):
            raise ValueError("Python の拡張ファイル (.py) を選択してください")
        filename = self._safe_extension_filename(src)
        target = self._unique_user_extension_path(filename)
        shutil.copy2(src, target)
        return target

    def export_extension(self, extension_id, destination_path):
        ext = self.extensions.get(sanitize_extension_key(extension_id))
        if ext is None:
            raise KeyError("拡張機能が見つかりません")
        src = os.path.abspath(str(ext.get("source_path") or ""))
        if not src or not os.path.isfile(src):
            raise FileNotFoundError("拡張機能の元ファイルが見つかりません")
        dst = os.path.abspath(str(destination_path or "").strip())
        if not dst:
            raise ValueError("保存先が無効です")
        if os.path.isdir(dst):
            dst = os.path.join(dst, os.path.basename(src))
        if not dst.lower().endswith(".py"):
            dst += ".py"
        shutil.copy2(src, dst)
        return dst

    def register_command(self, extension_id, name, handler, description="", usage="", aliases=None, arg_schema=None, completion_provider=None):
        if not callable(handler):
            raise TypeError("handler must be callable")
        command_name = sanitize_extension_key(name)
        command_info = {
            "extension_id": sanitize_extension_key(extension_id),
            "name": command_name,
            "handler": handler,
            "description": str(description or "").strip(),
            "usage": str(usage or "").strip(),
            "aliases": [],
            "arg_schema": self._normalize_command_schema(arg_schema),
            "completion_provider": completion_provider if callable(completion_provider) else None,
        }
        self.commands[command_name] = command_info
        for alias in aliases or []:
            alias_key = sanitize_extension_key(alias)
            if alias_key and alias_key != command_name:
                self.command_aliases[alias_key] = command_name
                command_info["aliases"].append(alias_key)
        ext = self.extensions.get(command_info["extension_id"])
        if ext is not None:
            ext["commands"].append(command_name)
        return command_name

    def register_page(self, extension_id, slug, title, renderer, description=""):
        if not callable(renderer):
            raise TypeError("renderer must be callable")
        page_id = self.make_page_id(extension_id, slug)
        page_info = {
            "extension_id": sanitize_extension_key(extension_id),
            "slug": sanitize_extension_key(slug, "page"),
            "page_id": page_id,
            "title": str(title or page_id),
            "renderer": renderer,
            "description": str(description or "").strip(),
        }
        self.pages[page_id] = page_info
        ext = self.extensions.get(page_info["extension_id"])
        if ext is not None:
            ext["pages"].append(page_id)
        return page_id

    def _load_extension_from_path(self, path):
        module_name = f"verx_extension_{sanitize_extension_key(os.path.splitext(os.path.basename(path))[0])}_{abs(hash(path))}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("module spec could not be created")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        manifest = getattr(module, "EXTENSION_INFO", {})
        if not isinstance(manifest, dict):
            manifest = {}
        extension_id = sanitize_extension_key(manifest.get("id") or os.path.splitext(os.path.basename(path))[0])
        api = VerxExtensionAPI(self, extension_id, manifest)
        self.register_extension(extension_id, manifest, api, path)
        register = getattr(module, "register", None)
        if not callable(register):
            raise RuntimeError("register(api) が定義されていません")
        register(api)

    def reload_extensions(self):
        self._clear_extension_ui_actions()
        self.commands = {}
        self.command_aliases = {}
        self.pages = {}
        self.extensions = {}
        self.load_errors = []
        self.event_listeners = {}
        self.menu_actions = []
        self.toolbar_actions = []
        self.ensure_extension_directories()
        for path in self.iter_extension_files():
            try:
                self._load_extension_from_path(path)
            except Exception as e:
                self.load_errors.append({"path": path, "error": str(e)})
        self.emit_event(
            "extensions-ready",
            {
                "extensions": len(self.extensions),
                "commands": len(self.commands),
                "pages": len(self.pages),
                "errors": len(self.load_errors),
            },
            source_extension_id="system",
        )
        self.refresh_extension_ui_actions()
        return {
            "extensions": len(self.extensions),
            "commands": len(self.commands),
            "pages": len(self.pages),
            "errors": len(self.load_errors),
        }

    def execute_command_with_result(self, cmd, arg="", show_message=False):
        key = sanitize_extension_key(cmd)
        key = self.command_aliases.get(key, key)
        info = self.commands.get(key)
        if not info:
            return {
                "handled": False,
                "command": key,
                "result": None,
                "error": "",
            }
        ext = self.extensions.get(info["extension_id"])
        api = ext.get("api") if ext else None
        try:
            raw_arg = str(arg or "").strip()
            parsed_arg = self.parse_command_args(raw_arg, info.get("arg_schema", [])) if info.get("arg_schema") else raw_arg
            result = info["handler"](api, parsed_arg)
            self.emit_event(
                "command-executed",
                {
                    "command": key,
                    "argument": raw_arg,
                    "parsed_argument": parsed_arg if isinstance(parsed_arg, (str, int, float, bool, type(None), dict, list)) else str(parsed_arg),
                    "extension_id": info["extension_id"],
                    "result": result if isinstance(result, (str, int, float, bool, type(None), dict, list)) else str(result),
                },
                source_extension_id=info["extension_id"],
            )
            if show_message and isinstance(result, str) and result.strip() and api:
                api.show_message(result)
            return {
                "handled": True,
                "command": key,
                "result": result,
                "error": "",
            }
        except Exception as e:
            self.load_errors.append({
                "path": ext.get("source_path", "") if ext else "",
                "error": f"command:{key}: {e}",
            })
            if api:
                api.show_message(f"拡張コマンドエラー: {key} / {e}", 5000)
            return {
                "handled": True,
                "command": key,
                "result": None,
                "error": str(e),
            }

    def execute_command(self, cmd, arg=""):
        result = self.execute_command_with_result(cmd, arg=arg, show_message=True)
        return result["handled"]

    def resolve_page(self, qurl):
        if not isinstance(qurl, QUrl):
            return None
        if qurl.scheme().lower() != "verx":
            return None
        host = qurl.host().strip().lower()
        if host not in ("extension", "ext"):
            return None
        path = str(qurl.path() or "").strip("/")
        if not path:
            return None
        parts = [sanitize_extension_key(x) for x in path.split("/") if str(x).strip()]
        if len(parts) < 2:
            return None
        page_id = self.make_page_id(parts[0], parts[1])
        return self.pages.get(page_id)

    def open_extension_page(self, page_id, new_tab=True, query=None):
        page = self.pages.get(str(page_id or "").strip().lower())
        if page is None:
            return False
        qurl = QUrl(self.build_extension_url(page["extension_id"], page["slug"], query=query))
        tab_index = None
        if new_tab:
            browser = self.main_window._make_browser(is_private=False)
            tab_index = self.main_window.tabs.addTab(browser, page["title"])
            self.main_window.tabs.setCurrentIndex(tab_index)
            browser.setProperty("verx_base_title", page["title"])
            self.main_window._connect_browser_signals(browser, track_history=False)
            self.main_window._touch_tab_activity(browser)
        else:
            browser = self.main_window.tabs.currentWidget()
            if not browser:
                return False
        self.render_extension_page(browser, qurl, page)
        self.main_window.save_session(dirty=True)
        return tab_index if new_tab else True

    def render_extension_page(self, browser, qurl, page_info=None):
        page = page_info or self.resolve_page(qurl)
        if page is None:
            return False
        ext = self.extensions.get(page["extension_id"])
        api = ext.get("api") if ext else None
        query_items = {}
        try:
            for item in qurl.query().split("&"):
                if "=" not in item:
                    continue
                key, value = item.split("=", 1)
                query_items[unquote_plus(key)] = unquote_plus(value)
        except Exception:
            query_items = {}
        html_body = page["renderer"](api, query_items)
        self.emit_event(
            "page-rendered",
            {
                "page_id": page["page_id"],
                "extension_id": page["extension_id"],
                "query": query_items,
                "url": qurl.toString(),
            },
            source_extension_id=page["extension_id"],
        )
        html_text = str(html_body or "").strip()
        if "<html" not in html_text.lower():
            html_text = f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>{html.escape(page['title'])}</title>
</head>
<body>{html_text}</body>
</html>"""
        browser.setHtml(html_text, qurl)
        return True

    def build_api_home_html(self):
        def esc(value):
            return html.escape(str(value or ""))

        extension_rows = []
        for ext_id in sorted(self.extensions.keys()):
            item = self.extensions[ext_id]
            page_links = "".join(
                f'<li><a href="verx://extension/{esc(page_id)}">{esc(self.pages[page_id]["title"])}</a></li>'
                for page_id in item.get("pages", [])
                if page_id in self.pages
            ) or "<li>なし</li>"
            command_rows = "".join(
                (
                    f"<li><code>:{esc(name)}</code> "
                    f"{esc(self.commands[name].get('description', ''))}"
                    f"{(' <span class=\"meta\">' + esc(self.commands[name].get('usage', '')) + '</span>') if self.commands[name].get('usage', '') else ''}"
                    f"{(' <span class=\"meta\">args: ' + esc(self.format_command_schema(self.commands[name].get('arg_schema', []))) + '</span>') if self.commands[name].get('arg_schema', []) else ''}"
                    f"{(' <span class=\"meta\">alias: ' + esc(', '.join(self.commands[name].get('aliases', []))) + '</span>') if self.commands[name].get('aliases', []) else ''}"
                    f"</li>"
                )
                for name in item.get("commands", [])
                if name in self.commands
            ) or "<li>なし</li>"
            extension_rows.append(
                f"""
                <section class="ext-card">
                  <h2>{esc(item['name'])}</h2>
                  <p class="meta">ID: <code>{esc(ext_id)}</code> / Version: {esc(item['version'])}</p>
                  <p>{esc(item['description']) or '説明なし'}</p>
                  <p class="meta">Permissions: {esc(', '.join(item.get('permissions', [])) or 'legacy-all')} / Settings: {len(item.get('settings_schema', []))}</p>
                  <div class="grid">
                    <div><h3>Commands</h3><ul>{command_rows}</ul></div>
                    <div><h3>Pages</h3><ul>{page_links}</ul></div>
                  </div>
                </section>
                """
            )
        if not extension_rows:
            extension_rows.append(
                """
                <section class="ext-card">
                  <h2>拡張なし</h2>
                  <p><code>VERX/extensions</code> またはユーザーデータ配下の <code>extensions</code> に Python ファイルを置くと読み込まれます。</p>
                </section>
                """
            )

        error_rows = "".join(
            f"<li><code>{esc(os.path.basename(item.get('path', '')))}</code> - {esc(item.get('error', ''))}</li>"
            for item in self.load_errors
        ) or "<li>なし</li>"

        return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>VerX-API</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{ margin: 0; font-family: 'Segoe UI', sans-serif; background: linear-gradient(135deg, #101826, #17263d); color: #eef4ff; }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 32px 20px 48px; }}
    .hero {{ padding: 24px; border-radius: 18px; background: rgba(10, 17, 29, 0.75); border: 1px solid rgba(120, 170, 255, 0.18); }}
    .hero h1 {{ margin: 0 0 8px; font-size: 32px; }}
    .hero p {{ margin: 0; color: #c8d7ef; line-height: 1.7; }}
    .hero code {{ color: #8ed0ff; }}
    .stats {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 18px; }}
    .pill {{ padding: 8px 12px; border-radius: 999px; background: rgba(142, 208, 255, 0.1); border: 1px solid rgba(142, 208, 255, 0.2); }}
    .ext-card {{ margin-top: 18px; padding: 20px; border-radius: 16px; background: rgba(7, 12, 22, 0.82); border: 1px solid rgba(255, 255, 255, 0.08); }}
    .meta {{ color: #9fb6d7; }}
    .grid {{ display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }}
    h2, h3 {{ margin-bottom: 8px; }}
    ul {{ margin-top: 10px; padding-left: 18px; }}
    a {{ color: #8ed0ff; }}
    code {{ background: rgba(255,255,255,0.08); padding: 2px 6px; border-radius: 6px; }}
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <h1>VerX-API</h1>
      <p>VerX の拡張機能 API です。URLバーで <code>:api</code> または <code>verx://api</code> を開くと、読み込み済みの拡張と拡張ページを確認できます。</p>
      <div class="stats">
        <div class="pill">Extensions: {len(self.extensions)}</div>
        <div class="pill">Commands: {len(self.commands)}</div>
        <div class="pill">Pages: {len(self.pages)}</div>
        <div class="pill">Errors: {len(self.load_errors)}</div>
      </div>
    </section>
    {''.join(extension_rows)}
    <section class="ext-card">
      <h2>Load Errors</h2>
      <ul>{error_rows}</ul>
    </section>
  </main>
</body>
</html>"""

# ============================================================
# メインウィンドウ
# ============================================================
class MainWindow(QMainWindow):
    def __init__(self, startup_progress_callback=None):
        super().__init__()
        self._startup_progress_callback = startup_progress_callback
        self._report_startup_progress(3, "起動準備中...")
        self.available_profiles = load_profile_names()
        self.active_profile_name = load_active_profile_name()
        if self.active_profile_name not in self.available_profiles:
            self.available_profiles.append(self.active_profile_name)
        self.available_profiles = save_profile_names(self.available_profiles)
        set_active_profile_name(self.active_profile_name)

        # --- データ初期化 ---
        self.bookmarks = []
        self.history = []
        self.new_tab_url = DEFAULT_URL
        self.adblock_enabled = False
        self.adblock_lists = []
        self.theme = "dark"
        self.accent_color = "#af52de"
        self.language = "ja"
        self.font_size = 10
        self.max_tab_width = 200
        self.tab_bar_position = "top"
        self.search_engine = "Google"
        self.restore_session_on_start = True
        self.show_status_bar_setting = True
        self.startup_splash_style = "studio_nosa"
        self.startup_splash_custom = default_startup_splash_custom()
        self.do_not_track = False
        self.javascript_enabled = True
        self.mouse_gestures_enabled = True
        self.mouse_gesture_bindings = [dict(item) for item in DEFAULT_MOUSE_GESTURE_BINDINGS]
        self.user_agent_mode = "default"
        self.user_agent_custom = ""
        self.default_user_agent = ""
        self.onboarding_completed = False
        self.pinned_tabs = set()
        self.closed_tabs = []  # (url, title) スタック
        self.reader_mode_tabs = set()
        self.page_snapshots = []
        self.workspaces = {}
        self.tab_groups = {}
        self.tab_group_assignments = {}
        self.tab_group_collapsed = {}  # グループの折りたたみ状態
        self.last_workspace_name = ""
        self.reading_list = []
        self.stock_favorites = DEFAULT_STOCK_SYMBOLS[:6]
        self.tool_feature_flags = DEFAULT_TOOL_FEATURE_FLAGS.copy()
        self.site_preferences = {}
        self.site_automation_rules = {}
        self.home_card_visibility = DEFAULT_HOME_CARD_VISIBILITY.copy()
        self.home_pinned_links = []
        self.download_auto_sort_enabled = False
        self.download_auto_sort_rules = {
            "images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"],
            "videos": [".mp4", ".mkv", ".mov", ".webm", ".avi"],
            "audio": [".mp3", ".wav", ".flac", ".m4a", ".ogg"],
            "documents": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt"],
            "archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
        }
        self.app_version = APP_VERSION
        self.update_repo = DEFAULT_UPDATE_REPO
        self.auto_check_updates = True
        self.update_check_interval_hours = DEFAULT_UPDATE_CHECK_INTERVAL_HOURS
        self.last_update_check_ts = 0.0
        self.updater_path = ""
        self._update_check_worker = None
        self._update_check_manual = False
        self._session_dirty = False
        self._crash_recovered = False
        self.tab_sleep_enabled = True
        self.tab_sleep_minutes = 25
        self.tab_sleep_exclude_pinned = True
        self._tab_last_active = {}
        self.split_view_enabled = False
        self.split_view_orientation = "vertical"
        self.split_secondary_browser = None

        self.ad_blocker = AdBlocker(self)
        patch_dialog_i18n()
        app = QApplication.instance()
        if app:
            app.setProperty("verx_lang", self.language)
            app.installEventFilter(self)

        self._report_startup_progress(12, "設定を読み込み中...")
        self.load_settings()
        self.apply_user_agent_settings()
        self._report_startup_progress(20, "ブックマークを読み込み中...")
        self.load_bookmarks()
        self._report_startup_progress(26, "履歴を読み込み中...")
        self.load_history()
        self._report_startup_progress(31, "スナップショットを読み込み中...")
        self.load_snapshots()
        self._report_startup_progress(35, "ワークスペースを読み込み中...")
        self.load_workspaces()
        self._report_startup_progress(39, "リーディングリストを読み込み中...")
        self.load_reading_list()

        # --- ウィンドウ設定 ---
        self._report_startup_progress(46, "ウィンドウを初期化中...")
        self.setWindowTitle("VERX")
        self.setWindowIcon(qta.icon('fa5s.globe-americas'))
        self.resize(1280, 800)

        # --- メインウィジェットとレイアウト ---
        central_widget = QWidget()
        self.main_layout = QVBoxLayout(central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        self.setCentralWidget(central_widget)

        # --- サイドパネル ---
        self.side_panel = SidePanel(main_window=self)
        self.side_panel_visible = False

        # メインコンテンツとサイドパネルのスプリッター
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_layout.addWidget(self.splitter)

        # コンテンツエリア（タブ + 検索バー）
        self.content_area = QWidget()
        content_layout = QVBoxLayout(self.content_area)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # --- メニューバー ---
        self._report_startup_progress(55, "メニューを構成中...")
        self.setup_main_menu()

        # --- ツールバー ---
        self._report_startup_progress(61, "ツールバーを構成中...")
        self.setup_toolbar()
        self.apply_localization_ui()

        # --- タブウィジェット ---
        self._report_startup_progress(67, "タブを準備中...")
        self.tabs = QTabWidget()
        self.tabs.setTabBar(HorizontalLabelTabBar())
        self.tabs.setTabsClosable(True)
        self.tabs.tabBar().setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.on_tab_moved)
        self.tabs.tabCloseRequested.connect(self.close_current_tab)
        self.tabs.currentChanged.connect(self.current_tab_changed)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.show_tab_context_menu)
        self.apply_tab_bar_position()
        self.tabs_page = QWidget()
        self.tabs_page_layout = QVBoxLayout(self.tabs_page)
        self.tabs_page_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs_page_layout.setSpacing(0)
        self.tabs_page_layout.addWidget(self.tabs)

        self.split_view_page = QWidget()
        self.split_view_layout = QVBoxLayout(self.split_view_page)
        self.split_view_layout.setContentsMargins(0, 0, 0, 0)
        self.split_view_layout.setSpacing(0)
        self.split_view_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.split_primary_host = QWidget()
        self.split_primary_layout = QVBoxLayout(self.split_primary_host)
        self.split_primary_layout.setContentsMargins(0, 0, 0, 0)
        self.split_primary_layout.setSpacing(0)
        self.split_secondary_host = QWidget()
        self.split_secondary_layout = QVBoxLayout(self.split_secondary_host)
        self.split_secondary_layout.setContentsMargins(0, 0, 0, 0)
        self.split_secondary_layout.setSpacing(0)
        self.split_secondary_placeholder = QLabel("分割ビューは無効です")
        self.split_secondary_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.split_secondary_layout.addWidget(self.split_secondary_placeholder)
        self.split_view_splitter.addWidget(self.split_primary_host)
        self.split_view_splitter.addWidget(self.split_secondary_host)
        self.split_view_layout.addWidget(self.split_view_splitter)
        self._apply_split_orientation()

        self.browser_stack = QStackedWidget()
        self.browser_stack.addWidget(self.tabs_page)
        self.browser_stack.addWidget(self.split_view_page)
        content_layout.addWidget(self.browser_stack)

        # --- 検索ウィジェット ---
        self.find_widget = FindWidget(self)
        content_layout.addWidget(self.find_widget)
        self.find_widget.closed.connect(self.hide_find_widget)
        self.find_widget.find_text_changed.connect(self.find_text)
        self.find_widget.find_next.connect(self.find_next)
        self.find_widget.find_previous.connect(self.find_previous)
        self.find_widget.hide()

        self.splitter.addWidget(self.content_area)
        self.splitter.addWidget(self.side_panel)
        self.side_panel.hide()

        # --- ステータスバー ---
        self._report_startup_progress(76, "ステータスバーを準備中...")
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self._status_show_message_orig = self.status_bar.showMessage
        self.status_bar.showMessage = lambda msg="", timeout=0: self._status_show_message_orig(
            localize_text_value(str(msg), self.language), timeout
        )

        self.status_url_label = QLabel("")
        self.status_url_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        self.status_url_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_url_label.setMinimumWidth(0)
        self.status_url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status_bar.addWidget(self.status_url_label, 1)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        self.status_bar.addPermanentWidget(self.zoom_label)

        self.load_indicator = QLabel("")
        self.load_indicator.setStyleSheet(f"color: {self.accent_color}; font-size: 9pt;")
        self.status_bar.addPermanentWidget(self.load_indicator)
        self.page_load_progress = QProgressBar()
        self.page_load_progress.setRange(0, 100)
        self.page_load_progress.setTextVisible(False)
        self.page_load_progress.setFixedWidth(130)
        self.page_load_progress.setFixedHeight(10)
        self.page_load_progress.setStyleSheet(
            f"""
            QProgressBar {{
                border: 1px solid #3a3a3a;
                border-radius: 5px;
                background-color: #1b1b1b;
            }}
            QProgressBar::chunk {{
                background-color: {self.accent_color};
                border-radius: 4px;
            }}
            """
        )
        self.page_load_progress.hide()
        self.status_bar.addPermanentWidget(self.page_load_progress)
        self._browser_load_state = {}
        self.verx_api = VerxApiManager(self)
        self._notify_json_db_migration_result()

        if not self.show_status_bar_setting:
            self.status_bar.hide()
        self._report_startup_progress(84, "テーマを適用中...")
        self.apply_theme()
        self.apply_localization_ui()

        # --- Developer Tools ---
        self.dev_tools_view = None

        self._report_startup_progress(88, "VerX-API を読み込み中...")
        self.reload_verx_extensions(show_status=False)

        # セッション復元 or 新規タブ
        self._report_startup_progress(90, "タブを復元中...")
        if self.restore_session_on_start:
            self.restore_session()
        else:
            self.add_new_tab(QUrl(self.new_tab_url), "ホーム")

        # ショートカット設定
        self._report_startup_progress(96, "最終設定を適用中...")
        self.setup_shortcuts()
        self.apply_tool_settings_ui()
        self.session_timer = QTimer(self)
        self.session_timer.setInterval(15000)
        self.session_timer.timeout.connect(lambda: self.save_session(dirty=True))
        self.session_timer.start()
        self.tab_sleep_timer = QTimer(self)
        self.tab_sleep_timer.setInterval(60000)
        self.tab_sleep_timer.timeout.connect(self._auto_sleep_inactive_tabs)
        self.tab_sleep_timer.start()
        QTimer.singleShot(3500, lambda: self.check_for_updates(manual=False))
        if not self.onboarding_completed:
            QTimer.singleShot(0, self.show_welcome_and_initial_settings)
        self._set_window_title_for_current_tab()
        self._report_startup_progress(100, "起動完了")

    def _report_startup_progress(self, value, message):
        if not callable(self._startup_progress_callback):
            return
        try:
            self._startup_progress_callback(int(value), str(message))
        except Exception:
            pass

    def _find_updater_path(self):
        configured = str(self.updater_path or "").strip()
        if configured and os.path.exists(configured):
            return configured
        app_dir = os.path.dirname(os.path.abspath(__file__))
        for name in DEFAULT_UPDATER_CANDIDATES:
            candidate = os.path.join(app_dir, name)
            if os.path.exists(candidate):
                return candidate
        return ""

    def _launch_updater(self, payload):
        payload = payload if isinstance(payload, dict) else {}
        updater = self._find_updater_path()
        latest = str(payload.get("latest_version", "") or "").strip()
        release_url = str(payload.get("release_url", "") or "").strip()
        if updater:
            args = [
                "--repo", str(self.update_repo or DEFAULT_UPDATE_REPO),
                "--current-version", self.app_version,
                "--latest-version", latest,
                "--release-url", release_url,
            ]
            cmd = [updater] + args
            if updater.lower().endswith(".py"):
                cmd = [sys.executable, updater] + args
            try:
                subprocess.Popen(cmd, cwd=os.path.dirname(updater) or None)
                self.status_bar.showMessage("アップデーターを起動しました", 2500)
                return True
            except Exception as e:
                QMessageBox.warning(self, "アップデーター起動失敗", f"アップデーターを起動できませんでした。\n{e}")
        if release_url:
            self.add_new_tab(QUrl(release_url), f"Update {latest or ''}".strip())
        QMessageBox.information(
            self,
            "アップデーター未検出",
            "アップデーター本体が見つからないため、リリースページを開きました。"
        )
        return False

    def _should_auto_check_updates(self):
        if not self.auto_check_updates:
            return False
        if not str(self.update_repo or "").strip():
            return False
        now_ts = time.time()
        interval_sec = max(3600, int(self.update_check_interval_hours * 3600))
        return (now_ts - float(self.last_update_check_ts or 0.0)) >= interval_sec

    def check_for_updates(self, manual=False):
        if self._update_check_worker is not None and self._update_check_worker.isRunning():
            if manual:
                self.status_bar.showMessage("アップデート確認を実行中です", 1800)
            return
        if not manual and not self._should_auto_check_updates():
            return
        self._update_check_manual = bool(manual)
        self.last_update_check_ts = time.time()
        self.save_settings()
        self._update_check_worker = UpdateCheckWorker(self.app_version, self.update_repo, self)
        self._update_check_worker.update_available.connect(self._on_update_available)
        self._update_check_worker.up_to_date.connect(self._on_update_up_to_date)
        self._update_check_worker.failed.connect(self._on_update_check_failed)
        self._update_check_worker.finished.connect(self._on_update_check_finished)
        self._update_check_worker.start()
        if manual:
            self.status_bar.showMessage("アップデートを確認しています...", 2000)

    def _on_update_check_finished(self):
        if self._update_check_worker is not None:
            self._update_check_worker.deleteLater()
            self._update_check_worker = None

    def _on_update_up_to_date(self, latest):
        if self._update_check_manual:
            current = self.app_version
            QMessageBox.information(
                self,
                "アップデート確認",
                f"現在のバージョンは最新です。\nCurrent: {current}\nLatest: {latest}"
            )

    def _on_update_check_failed(self, message):
        if self._update_check_manual:
            QMessageBox.warning(self, "アップデート確認失敗", f"更新確認に失敗しました。\n{message}")

    def _on_update_available(self, payload):
        latest = str(payload.get("latest_version", "") or "").strip()
        current = self.app_version
        release_url = str(payload.get("release_url", "") or "").strip()
        text = (
            "新しいバージョンを検出しました。\n"
            f"Current: {current}\n"
            f"Latest: {latest}\n\n"
            "アップデーターを起動しますか？"
        )
        if release_url:
            text += f"\n\nRelease: {release_url}"
        answer = QMessageBox.question(self, "アップデートがあります", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            self._launch_updater(payload)

    # ============================================================
    # セットアップ
    # ============================================================
    def setup_shortcuts(self):
        def make_action(shortcut, fn):
            a = QAction(self)
            a.setShortcut(shortcut)
            a.triggered.connect(fn)
            self.addAction(a)

        make_action("Ctrl+T", lambda: self.add_new_tab())
        make_action("Ctrl+W", self.close_tab_shortcut)
        make_action("Ctrl+Shift+T", self.reopen_closed_tab)
        make_action("Ctrl+Tab", self.next_tab)
        make_action("Ctrl+Shift+Tab", self.prev_tab)
        make_action("Alt+Left", self.navigate_back)
        make_action("Alt+Right", self.navigate_forward)
        make_action("F5", self.reload_page)
        make_action("Ctrl+R", self.reload_page)
        make_action("Ctrl+Shift+R", self.hard_reload)
        make_action("Ctrl+L", self.focus_url_bar)
        make_action("Ctrl+F", self.show_find_widget)
        make_action(QKeySequence.ZoomIn, self.zoom_in)
        make_action(QKeySequence.ZoomOut, self.zoom_out)
        make_action("Ctrl+0", self.reset_zoom)
        make_action("F11", self.toggle_fullscreen)
        make_action("F12", self.open_dev_tools)
        make_action("Ctrl+U", self.view_page_source)
        make_action("Ctrl+Shift+N", self.add_private_tab)
        make_action("Ctrl+D", self.add_bookmark)
        make_action("Ctrl+H", self.show_history_dialog)
        make_action("Ctrl+Shift+S", self.toggle_side_panel)
        make_action("Ctrl+Shift+P", self.take_screenshot)
        make_action("Ctrl+Shift+K", self.pin_current_tab)
        make_action("Ctrl+J", self.toggle_downloads_panel)
        make_action("Ctrl+Shift+Y", self.open_tools_panel)
        make_action("Ctrl+Shift+M", self.toggle_reader_mode)
        make_action("Ctrl+Shift+C", self.copy_page_markdown_link)
        make_action("Ctrl+Shift+B", self.capture_page_snapshot)
        make_action("Ctrl+Shift+L", self.show_tab_manager_dialog)
        make_action("Ctrl+Alt+W", self.show_workspace_manager_dialog)
        make_action("Ctrl+Alt+S", self.save_current_as_workspace)
        make_action("Ctrl+Alt+R", self.reload_all_tabs)
        make_action("Ctrl+Alt+M", self.mute_all_tabs)
        make_action("Ctrl+Alt+U", self.unmute_all_tabs)
        make_action("Ctrl+Shift+E", self.open_dashboard_tab)
        make_action("Ctrl+Alt+H", self.open_verx_home)
        make_action("Ctrl+Alt+Shift+H", self.customize_verx_home)
        make_action("Ctrl+K", self.open_command_palette)
        make_action("Ctrl+Alt+L", self.show_reading_list_dialog)
        make_action("Ctrl+Alt+B", self.open_benchmark_dialog)
        make_action("Ctrl+Alt+/", self.open_verx_help)
        make_action("F1", self.open_verx_help)
        make_action("Ctrl+Shift+D", self.duplicate_current_tab)
        make_action("Ctrl+\\", self.toggle_split_view)

    def setup_main_menu(self):
        self.main_menu = QMenu(self)

        # Bookmarks Menu
        self.bookmarks_menu = self.main_menu.addMenu("ブックマーク")
        self.bookmarks_menu.setIcon(qta.icon('fa5s.star'))
        self.bookmarks_menu.aboutToShow.connect(self.build_bookmarks_menu)
        self.bookmarks_menu.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bookmarks_menu.customContextMenuRequested.connect(self.show_bookmark_context_menu)

        # History Menu
        self.history_menu = self.main_menu.addMenu("履歴")
        self.history_menu.setIcon(qta.icon('fa5s.history'))
        self.history_menu.aboutToShow.connect(self.build_history_menu)

        # Workspace Menu
        self.workspace_menu = self.main_menu.addMenu("ワークスペース")
        self.workspace_menu.setIcon(qta.icon('fa5s.layer-group'))
        self.workspace_menu.aboutToShow.connect(self.build_workspace_menu)

        # Tools Menu
        tools_menu = self.main_menu.addMenu("ツール")
        tools_menu.setIcon(qta.icon('fa5s.tools'))
        page_tools_menu = tools_menu.addMenu("ページ操作")
        page_tools_menu.setIcon(qta.icon('fa5s.globe'))
        save_share_menu = tools_menu.addMenu("保存・共有")
        save_share_menu.setIcon(qta.icon('fa5s.share-alt'))
        tab_view_menu = tools_menu.addMenu("タブ・表示")
        tab_view_menu.setIcon(qta.icon('fa5s.window-maximize'))
        library_menu = tools_menu.addMenu("ライブラリ")
        library_menu.setIcon(qta.icon('fa5s.book'))
        workspace_tools_menu = tools_menu.addMenu("ワークスペース")
        workspace_tools_menu.setIcon(qta.icon('fa5s.layer-group'))
        manage_tools_menu = tools_menu.addMenu("管理・分析")
        manage_tools_menu.setIcon(qta.icon('fa5s.cogs'))

        find_action = QAction(qta.icon('fa5s.search'), "ページ内検索...", self)
        find_action.triggered.connect(self.show_find_widget)
        page_tools_menu.addAction(find_action)

        dev_tools_action = QAction(qta.icon('fa5s.code'), "開発者ツール", self)
        dev_tools_action.triggered.connect(self.open_dev_tools)
        page_tools_menu.addAction(dev_tools_action)

        page_tools_menu.addSeparator()

        screenshot_action = QAction(qta.icon('fa5s.camera'), "スクリーンショット", self)
        screenshot_action.triggered.connect(self.take_screenshot)
        page_tools_menu.addAction(screenshot_action)

        view_source_action = QAction(qta.icon('fa5s.file-code'), "ページソース表示", self)
        view_source_action.triggered.connect(self.view_page_source)
        page_tools_menu.addAction(view_source_action)

        translate_action = QAction(qta.icon('fa5s.language'), "ページ翻訳", self)
        translate_action.triggered.connect(self.translate_page)
        page_tools_menu.addAction(translate_action)

        site_rule_center_action = QAction(qta.icon('fa5s.user-cog'), "サイトルールセンター", self)
        site_rule_center_action.triggered.connect(self.open_site_rule_panel)
        manage_tools_menu.addAction(site_rule_center_action)

        site_perm_action = QAction(qta.icon('fa5s.user-shield'), "サイト権限マネージャ", self)
        site_perm_action.triggered.connect(self.open_site_permissions_dialog)
        manage_tools_menu.addAction(site_perm_action)

        automation_action = QAction(qta.icon('fa5s.cogs'), "ルール自動化", self)
        automation_action.triggered.connect(self.open_automation_rules_dialog)
        manage_tools_menu.addAction(automation_action)

        copy_url_action = QAction(qta.icon('fa5s.copy'), "ページURLをコピー", self)
        copy_url_action.triggered.connect(self.copy_page_url)
        save_share_menu.addAction(copy_url_action)

        copy_title_url_action = QAction(qta.icon('fa5s.share-alt'), "タイトル + URLをコピー", self)
        copy_title_url_action.triggered.connect(self.copy_page_title_and_url)
        save_share_menu.addAction(copy_title_url_action)

        save_html_action = QAction(qta.icon('fa5s.file-alt'), "HTMLとして保存", self)
        save_html_action.triggered.connect(self.save_current_page_html)
        save_share_menu.addAction(save_html_action)

        save_pdf_action = QAction(qta.icon('fa5s.file-pdf'), "PDFとして保存", self)
        save_pdf_action.triggered.connect(self.save_current_page_pdf)
        save_share_menu.addAction(save_pdf_action)

        save_share_menu.addSeparator()

        reader_mode_action = QAction(qta.icon('fa5s.book-open'), "リーダーモード切替", self)
        reader_mode_action.triggered.connect(self.toggle_reader_mode)
        page_tools_menu.addAction(reader_mode_action)

        md_link_action = QAction(qta.icon('fa5s.link'), "Markdownリンクをコピー", self)
        md_link_action.triggered.connect(self.copy_page_markdown_link)
        save_share_menu.addAction(md_link_action)

        snapshot_action = QAction(qta.icon('fa5s.camera-retro'), "ページスナップショット保存", self)
        snapshot_action.triggered.connect(self.capture_page_snapshot)
        save_share_menu.addAction(snapshot_action)

        snapshots_list_action = QAction(qta.icon('fa5s.images'), "スナップショット管理を開く", self)
        snapshots_list_action.triggered.connect(self.show_snapshot_dialog)
        library_menu.addAction(snapshots_list_action)

        zoom_in_action = QAction(qta.icon('fa5s.search-plus'), "拡大", self)
        zoom_in_action.triggered.connect(self.zoom_in)
        tab_view_menu.addAction(zoom_in_action)

        zoom_out_action = QAction(qta.icon('fa5s.search-minus'), "縮小", self)
        zoom_out_action.triggered.connect(self.zoom_out)
        tab_view_menu.addAction(zoom_out_action)

        reset_zoom_action = QAction("ズームをリセット", self)
        reset_zoom_action.triggered.connect(self.reset_zoom)
        tab_view_menu.addAction(reset_zoom_action)

        auto_refresh_action = QAction(qta.icon('fa5s.sync-alt'), "自動更新タイマー...", self)
        auto_refresh_action.triggered.connect(self.show_auto_refresh_dialog)
        tab_view_menu.addAction(auto_refresh_action)

        pin_action = QAction(qta.icon('fa5s.thumbtack'), "タブをピン留め/解除", self)
        pin_action.triggered.connect(self.pin_current_tab)
        tab_view_menu.addAction(pin_action)

        duplicate_tab_action = QAction(qta.icon('fa5s.clone'), "現在タブを複製 (Ctrl+Shift+D)", self)
        duplicate_tab_action.triggered.connect(self.duplicate_current_tab)
        tab_view_menu.addAction(duplicate_tab_action)

        reload_all_action = QAction(qta.icon('fa5s.sync'), "全タブを再読み込み", self)
        reload_all_action.triggered.connect(self.reload_all_tabs)
        tab_view_menu.addAction(reload_all_action)

        mute_all_action = QAction(qta.icon('fa5s.volume-mute'), "全タブをミュート", self)
        mute_all_action.triggered.connect(self.mute_all_tabs)
        tab_view_menu.addAction(mute_all_action)

        unmute_all_action = QAction(qta.icon('fa5s.volume-up'), "全タブのミュート解除", self)
        unmute_all_action.triggered.connect(self.unmute_all_tabs)
        tab_view_menu.addAction(unmute_all_action)

        command_help_action = QAction(qta.icon('fa5s.terminal'), "URLコマンドヘルプ", self)
        command_help_action.triggered.connect(self.show_url_command_help)
        manage_tools_menu.addAction(command_help_action)

        profile_manage_action = QAction(qta.icon('fa5s.user-circle'), "プロファイル管理", self)
        profile_manage_action.triggered.connect(self.open_profile_manager_dialog)
        manage_tools_menu.addAction(profile_manage_action)

        tab_view_menu.addSeparator()

        fullscreen_action = QAction("全画面表示", self)
        fullscreen_action.triggered.connect(self.toggle_fullscreen)
        tab_view_menu.addAction(fullscreen_action)

        shortcuts_action = QAction(qta.icon('fa5s.keyboard'), "キーボードショートカット", self)
        shortcuts_action.triggered.connect(self.show_shortcuts_dialog)
        tab_view_menu.addAction(shortcuts_action)

        tab_manager_action = QAction(qta.icon('fa5s.window-restore'), "タブマネージャー", self)
        tab_manager_action.triggered.connect(self.show_tab_manager_dialog)
        tab_view_menu.addAction(tab_manager_action)

        split_view_action = QAction(qta.icon('fa5s.columns'), "分割ビュー切替 (Ctrl+\\)", self)
        split_view_action.triggered.connect(self.toggle_split_view)
        tab_view_menu.addAction(split_view_action)

        tools_hub_action = QAction(qta.icon('fa5s.toolbox'), "Tools Hubを開く", self)
        tools_hub_action.triggered.connect(self.open_tools_panel)
        manage_tools_menu.addAction(tools_hub_action)

        verx_home_action = QAction(qta.icon('fa5s.home'), "VerX Homeを開く", self)
        verx_home_action.triggered.connect(self.open_verx_home)
        workspace_tools_menu.addAction(verx_home_action)

        extension_manager_action = QAction(qta.icon('fa5s.puzzle-piece'), "拡張機能マネージャー", self)
        extension_manager_action.triggered.connect(self.open_extension_manager_dialog)
        manage_tools_menu.addAction(extension_manager_action)

        reading_list_action = QAction(qta.icon('fa5s.book-reader'), "リーディングリストを開く (Ctrl+Alt+L)", self)
        reading_list_action.triggered.connect(self.show_reading_list_dialog)
        library_menu.addAction(reading_list_action)

        sleeping_tabs_action = QAction(qta.icon('fa5s.moon'), "休止中のタブを管理", self)
        sleeping_tabs_action.triggered.connect(self.show_sleeping_tabs_dialog)
        library_menu.addAction(sleeping_tabs_action)

        add_reading_action = QAction(qta.icon('fa5s.bookmark'), "現在ページをリーディングリストへ追加", self)
        add_reading_action.triggered.connect(self.add_current_to_reading_list)
        library_menu.addAction(add_reading_action)

        palette_action = QAction(qta.icon('fa5s.search'), "コマンドパレット (Ctrl+K)", self)
        palette_action.triggered.connect(self.open_command_palette)
        manage_tools_menu.addAction(palette_action)

        download_sort_action = QAction(qta.icon('fa5s.sort-amount-down'), "ダウンロード自動仕分け設定", self)
        download_sort_action.triggered.connect(self.configure_download_auto_sort)
        manage_tools_menu.addAction(download_sort_action)

        benchmark_action = QAction(qta.icon('fa5s.tachometer-alt'), "PCベンチマーク (Ctrl+Alt+B)", self)
        benchmark_action.triggered.connect(self.open_benchmark_dialog)
        manage_tools_menu.addAction(benchmark_action)
        stock_action = QAction(qta.icon('fa5s.chart-line'), "株価表示ツール", self)
        stock_action.triggered.connect(self.open_stock_quotes_tool)
        manage_tools_menu.addAction(stock_action)
        update_action = QAction(qta.icon('fa5s.cloud-download-alt'), "アップデートを確認", self)
        update_action.triggered.connect(lambda: self.check_for_updates(manual=True))
        manage_tools_menu.addAction(update_action)
        bulk_open_action = QAction(qta.icon('fa5s.stream'), "バルクURLオープナー", self)
        bulk_open_action.triggered.connect(self.open_bulk_url_dialog)
        save_share_menu.addAction(bulk_open_action)
        tab_health_action = QAction(qta.icon('fa5s.heartbeat'), "タブ健全性レポート", self)
        tab_health_action.triggered.connect(self.show_tab_health_report)
        tab_view_menu.addAction(tab_health_action)
        reading_time_action = QAction(qta.icon('fa5s.hourglass-half'), "読了時間インサイト", self)
        reading_time_action.triggered.connect(self.analyze_current_page_read_time)
        page_tools_menu.addAction(reading_time_action)

        random_bookmark_action = QAction(qta.icon('fa5s.star'), "ランダムなブックマークを開く", self)
        random_bookmark_action.triggered.connect(self.open_random_bookmark)
        library_menu.addAction(random_bookmark_action)

        cleanup_tabs_action = QAction(qta.icon('fa5s.broom'), "重複タブを整理", self)
        cleanup_tabs_action.triggered.connect(self.cleanup_duplicate_tabs)
        tab_view_menu.addAction(cleanup_tabs_action)

        tab_roulette_action = QAction(qta.icon('fa5s.dice'), "タブルーレット", self)
        tab_roulette_action.triggered.connect(self.tab_roulette)
        tab_view_menu.addAction(tab_roulette_action)

        focus_mode_action = QAction(qta.icon('fa5s.bullseye'), "フォーカスモード開始", self)
        focus_mode_action.triggered.connect(self.enter_focus_mode)
        workspace_tools_menu.addAction(focus_mode_action)

        session_report_action = QAction(qta.icon('fa5s.chart-pie'), "セッション分析レポートを作成", self)
        session_report_action.triggered.connect(self.show_session_insight_report)
        manage_tools_menu.addAction(session_report_action)

        customize_home_action = QAction(qta.icon('fa5s.sliders-h'), "ホームをカスタマイズ", self)
        customize_home_action.triggered.connect(self.customize_verx_home)
        workspace_tools_menu.addAction(customize_home_action)

        workspace_manager_action = QAction(qta.icon('fa5s.layer-group'), "ワークスペース管理", self)
        workspace_manager_action.triggered.connect(self.show_workspace_manager_dialog)
        workspace_tools_menu.addAction(workspace_manager_action)

        # Side Panel
        side_panel_action = QAction(qta.icon('fa5s.columns'), "サイドパネル切替", self)
        side_panel_action.triggered.connect(self.toggle_side_panel)
        self.main_menu.addAction(side_panel_action)

        # Private Tab
        private_action = QAction(qta.icon('fa5s.user-secret'), "新しいプライベートタブ", self)
        private_action.triggered.connect(self.add_private_tab)
        self.main_menu.addAction(private_action)

        # Downloads
        downloads_action = QAction(qta.icon('fa5s.download'), "ダウンロードパネル切替", self)
        downloads_action.triggered.connect(self.toggle_downloads_panel)
        self.main_menu.addAction(downloads_action)

        self.main_menu.addSeparator()

        settings_action = QAction(qta.icon('fa5s.cog'), "設定", self)
        settings_action.triggered.connect(self.open_settings_dialog)
        self.main_menu.addAction(settings_action)

        help_action = QAction(qta.icon('fa5s.question-circle'), "ヘルプ", self)
        help_action.triggered.connect(self.open_verx_help)
        self.main_menu.addAction(help_action)

        extension_manager_action = QAction(qta.icon('fa5s.puzzle-piece'), "拡張機能マネージャー", self)
        extension_manager_action.triggered.connect(self.open_extension_manager_dialog)
        self.main_menu.addAction(extension_manager_action)
        if hasattr(self, "verx_api"):
            try:
                self.verx_api.refresh_extension_ui_actions()
            except Exception:
                pass

        about_action = QAction(qta.icon('fa5s.info-circle'), "VERXについて", self)
        about_action.triggered.connect(lambda: self.open_settings_dialog(open_to_tab="about"))
        self.main_menu.addAction(about_action)

    def show_main_menu(self):
        self.main_menu.exec(self.main_menu_button.mapToGlobal(self.main_menu_button.rect().bottomLeft()))

    def setup_toolbar(self):
        self.toolbar = QToolBar("ナビゲーション")
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(QSize(16, 16))
        self.addToolBar(self.toolbar)

        back_btn = QAction(qta.icon('fa5s.arrow-left'), "戻る (Alt+Left)", self)
        back_btn.triggered.connect(self.navigate_back)
        self.toolbar.addAction(back_btn)

        forward_btn = QAction(qta.icon('fa5s.arrow-right'), "進む (Alt+Right)", self)
        forward_btn.triggered.connect(self.navigate_forward)
        self.toolbar.addAction(forward_btn)

        reload_btn = QAction(qta.icon('fa5s.redo'), "再読み込み (F5)", self)
        reload_btn.triggered.connect(self.reload_page)
        self.toolbar.addAction(reload_btn)

        new_tab_btn = QAction(qta.icon('fa5s.plus'), "新しいタブ (Ctrl+T)", self)
        new_tab_btn.triggered.connect(lambda: self.add_new_tab())
        self.toolbar.addAction(new_tab_btn)

        private_btn = QAction(qta.icon('fa5s.user-secret'), "新しいプライベートタブ (Ctrl+Shift+N)", self)
        private_btn.triggered.connect(self.add_private_tab)
        self.toolbar.addAction(private_btn)

        self.toolbar.addSeparator()

        self.security_icon_label = QLabel()
        self.security_icon_label.setPixmap(qta.icon('fa5s.globe').pixmap(QSize(16, 16)))
        self.toolbar.addWidget(self.security_icon_label)

        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText(i18n_text(self.language, "url_placeholder", "URLまたは検索語を入力して Enter"))
        self.url_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.url_bar.setMinimumWidth(260)
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        self.toolbar.addWidget(self.url_bar)

        translate_btn = QAction(qta.icon('fa5s.language'), "ページ翻訳", self)
        translate_btn.triggered.connect(self.translate_page)
        self.toolbar.addAction(translate_btn)

        add_bookmark_btn = QAction(qta.icon('fa5s.star'), "このページをブックマーク (Ctrl+D)", self)
        add_bookmark_btn.triggered.connect(self.add_bookmark)
        self.toolbar.addAction(add_bookmark_btn)

        side_panel_btn = QAction(qta.icon('fa5s.columns'), "サイドパネル切替 (Ctrl+Shift+S)", self)
        side_panel_btn.triggered.connect(self.toggle_side_panel)
        self.toolbar.addAction(side_panel_btn)

        tools_hub_btn = QAction(qta.icon('fa5s.toolbox'), "Tools Hubを開く (Ctrl+Shift+Y)", self)
        tools_hub_btn.triggered.connect(self.open_tools_panel)
        self.toolbar.addAction(tools_hub_btn)

        verx_home_btn = QAction(qta.icon('fa5s.home'), "VerX Homeを開く (Ctrl+Alt+H)", self)
        verx_home_btn.triggered.connect(self.open_verx_home)
        self.toolbar.addAction(verx_home_btn)

        workspace_btn = QAction(qta.icon('fa5s.layer-group'), "ワークスペース管理 (Ctrl+Alt+W)", self)
        workspace_btn.triggered.connect(self.show_workspace_manager_dialog)
        self.toolbar.addAction(workspace_btn)

        self.main_menu_button = QToolButton(self)
        self.main_menu_button.setIcon(qta.icon('fa5s.bars'))
        self.main_menu_button.setObjectName("main_menu_button")
        self.main_menu_button.clicked.connect(self.show_main_menu)
        self.toolbar.addWidget(self.main_menu_button)

        self.bookmark_bar = QToolBar("ブックマークバー")
        self.bookmark_bar.setMovable(False)
        self.bookmark_bar.setIconSize(QSize(14, 14))
        self.bookmark_bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.bookmark_bar)
        self.refresh_bookmark_bar()
        if hasattr(self, "verx_api"):
            try:
                self.verx_api.refresh_extension_ui_actions()
            except Exception:
                pass

    # ============================================================
    # データ I/O
    # ============================================================
    def _notify_json_db_migration_result(self):
        # JSON migration policy is disabled (fresh DB-only policy).
        return

    def migrate_json_data_to_db(self, force=False, notify=False):
        _ = force
        summary = {"migrated": 0, "skipped": len(LEGACY_JSON_DATASETS), "migrated_keys": [], "skipped_keys": list(LEGACY_JSON_DATASETS.keys())}
        if notify and hasattr(self, "status_bar") and self.status_bar:
            self.status_bar.showMessage(
                "JSON→DB移行ポリシーは無効です。新規DBで初期化済みです。",
                5000,
            )
        return summary

    def resolve_user_agent(self):
        mode = normalize_user_agent_mode(self.user_agent_mode)
        custom = sanitize_custom_user_agent(self.user_agent_custom)
        if mode == "custom":
            return custom or self.default_user_agent
        preset = USER_AGENT_PRESETS.get(mode, ("", ""))[1]
        if preset:
            return preset
        return self.default_user_agent

    def apply_user_agent_settings(self):
        profile = QWebEngineProfile.defaultProfile()
        if not self.default_user_agent:
            try:
                self.default_user_agent = str(profile.httpUserAgent() or "")
            except Exception:
                self.default_user_agent = ""
        ua = self.resolve_user_agent()
        try:
            profile.setHttpUserAgent(ua)
        except Exception:
            pass
        if hasattr(self, "tabs"):
            for i in range(self.tabs.count()):
                browser = self.tabs.widget(i)
                if not browser or not getattr(browser, "is_private", False):
                    continue
                try:
                    browser.page().profile().setHttpUserAgent(ua)
                except Exception:
                    pass

    def _display_name_for_user_agent_mode(self, mode):
        key = normalize_user_agent_mode(mode)
        return USER_AGENT_PRESETS.get(key, ("default", ""))[0]

    def _set_user_agent_mode_from_command(self, mode_text, custom_ua=""):
        raw_mode = str(mode_text or "").strip().lower().replace("-", "_")
        if raw_mode in USER_AGENT_PRESETS:
            mode_key = raw_mode
        else:
            mode_key = USER_AGENT_MODE_ALIASES.get(raw_mode, "")
        mode_key = normalize_user_agent_mode(mode_key or "default")
        if mode_key == "custom":
            custom_text = sanitize_custom_user_agent(custom_ua)
            if not custom_text:
                return False, "カスタムUA文字列が空です。Usage: :ua set custom <ua>"
            self.user_agent_custom = custom_text
        self.user_agent_mode = mode_key
        self.apply_user_agent_settings()
        self.save_settings()
        mode_label = self._display_name_for_user_agent_mode(mode_key)
        if mode_key == "custom":
            return True, f"User-Agentを変更しました: {mode_label}"
        return True, f"User-Agentを変更しました: {mode_label}"

    def load_settings(self):
        try:
            settings = _data_load(DATA_KEY_SETTINGS, default={}, legacy_path=SETTINGS_FILE)
            if not isinstance(settings, dict):
                settings = {}
            self.new_tab_url = settings.get('new_tab_url', DEFAULT_URL)
            self.adblock_enabled = settings.get('adblock_enabled', True)
            self.adblock_lists = settings.get('adblock_lists', ["https://easylist.to/easylist/easylist.txt"])
            self.theme = settings.get('theme', 'dark')
            self.accent_color = _normalize_hex_color(settings.get('accent_color', '#af52de'))
            loaded_language = settings.get('language', 'ja')
            self.language = loaded_language if loaded_language in SUPPORTED_LANGUAGES else 'ja'
            self.font_size = settings.get('font_size', 10)
            self.max_tab_width = settings.get('max_tab_width', 200)
            self.tab_bar_position = settings.get('tab_bar_position', 'top')
            self.search_engine = settings.get('search_engine', 'Google')
            self.restore_session_on_start = settings.get('restore_session', True)
            self.show_status_bar_setting = settings.get('show_status_bar', True)
            self.startup_splash_style = normalize_startup_splash_style(
                settings.get('startup_splash_style', 'studio_nosa')
            )
            self.startup_splash_custom = sanitize_startup_splash_custom(
                settings.get('startup_splash_custom', {})
            )
            self.do_not_track = settings.get('do_not_track', False)
            self.javascript_enabled = settings.get('javascript_enabled', True)
            self.mouse_gestures_enabled = bool(settings.get('mouse_gestures_enabled', True))
            self.mouse_gesture_bindings = sanitize_mouse_gesture_bindings(
                settings.get('mouse_gesture_bindings', DEFAULT_MOUSE_GESTURE_BINDINGS)
            )
            self.user_agent_mode = normalize_user_agent_mode(settings.get('user_agent_mode', 'default'))
            self.user_agent_custom = sanitize_custom_user_agent(settings.get('user_agent_custom', ''))
            self.onboarding_completed = settings.get('onboarding_completed', False)
            self.last_workspace_name = str(settings.get('last_workspace_name', '') or '').strip()
            self.tab_sleep_enabled = bool(settings.get('tab_sleep_enabled', True))
            try:
                self.tab_sleep_minutes = max(2, min(240, int(settings.get('tab_sleep_minutes', 25))))
            except Exception:
                self.tab_sleep_minutes = 25
            self.tab_sleep_exclude_pinned = bool(settings.get('tab_sleep_exclude_pinned', True))
            self.tab_group_collapsed = dict(settings.get('tab_group_collapsed', {}))
            self.split_view_orientation = "horizontal" if str(settings.get('split_view_orientation', 'vertical')).lower() == "horizontal" else "vertical"
            self.download_auto_sort_enabled = bool(settings.get('download_auto_sort_enabled', False))
            loaded_flags = settings.get('tool_feature_flags', {})
            self.tool_feature_flags = DEFAULT_TOOL_FEATURE_FLAGS.copy()
            if isinstance(loaded_flags, dict):
                for key in self.tool_feature_flags.keys():
                    if key in loaded_flags:
                        self.tool_feature_flags[key] = bool(loaded_flags.get(key))
            loaded_rules = settings.get('download_auto_sort_rules', {})
            if isinstance(loaded_rules, dict):
                clean_rules = {}
                for folder, ext_list in loaded_rules.items():
                    if isinstance(folder, str) and isinstance(ext_list, list):
                        clean_ext = []
                        for ext in ext_list:
                            if isinstance(ext, str) and ext.strip():
                                ex = ext.strip().lower()
                                if not ex.startswith("."):
                                    ex = "." + ex
                                clean_ext.append(ex)
                        if clean_ext:
                            clean_rules[folder.strip()] = clean_ext
                if clean_rules:
                    self.download_auto_sort_rules = clean_rules
            loaded_site_prefs = settings.get('site_preferences', {})
            self.site_preferences = {}
            if isinstance(loaded_site_prefs, dict):
                for host, pref in loaded_site_prefs.items():
                    if isinstance(host, str) and isinstance(pref, dict):
                        clean_pref = {}
                        if 'javascript_enabled' in pref:
                            clean_pref['javascript_enabled'] = bool(pref.get('javascript_enabled'))
                        if 'zoom_factor' in pref:
                            try:
                                z = float(pref.get('zoom_factor'))
                                clean_pref['zoom_factor'] = max(0.25, min(5.0, z))
                            except Exception:
                                pass
                        if 'mute_audio' in pref:
                            clean_pref['mute_audio'] = bool(pref.get('mute_audio'))
                        for permission_key in SITE_PERMISSION_FEATURES.keys():
                            if permission_key in pref:
                                clean_pref[permission_key] = bool(pref.get(permission_key))
                        self.site_preferences[host.lower()] = clean_pref
            loaded_automation_rules = settings.get('site_automation_rules', {})
            self.site_automation_rules = {}
            if isinstance(loaded_automation_rules, dict):
                for host, rule in loaded_automation_rules.items():
                    if not isinstance(host, str) or not isinstance(rule, dict):
                        continue
                    key = self._normalize_host_key(host)
                    if not key:
                        continue
                    self.site_automation_rules[key] = {
                        "mute": bool(rule.get("mute", False)),
                        "reader": bool(rule.get("reader", False)),
                        "split": bool(rule.get("split", False)),
                    }
            loaded_home_visibility = settings.get('home_card_visibility', {})
            self.home_card_visibility = DEFAULT_HOME_CARD_VISIBILITY.copy()
            if isinstance(loaded_home_visibility, dict):
                for key in self.home_card_visibility.keys():
                    if key in loaded_home_visibility:
                        self.home_card_visibility[key] = bool(loaded_home_visibility.get(key))
            loaded_home_pins = settings.get('home_pinned_links', [])
            self.home_pinned_links = []
            if isinstance(loaded_home_pins, list):
                for item in loaded_home_pins:
                    if isinstance(item, dict):
                        n = str(item.get('name', '')).strip()
                        u = str(item.get('url', '')).strip()
                        if n and u:
                            self.home_pinned_links.append({'name': n, 'url': u})
            self.stock_favorites = self._sanitize_stock_favorites(
                settings.get('stock_favorites', DEFAULT_STOCK_SYMBOLS[:6])
            )
            self.auto_check_updates = bool(settings.get('auto_check_updates', True))
            self.update_repo = str(settings.get('update_repo', DEFAULT_UPDATE_REPO) or DEFAULT_UPDATE_REPO).strip()
            if not self.update_repo:
                self.update_repo = DEFAULT_UPDATE_REPO
            try:
                self.update_check_interval_hours = max(
                    1, int(settings.get('update_check_interval_hours', DEFAULT_UPDATE_CHECK_INTERVAL_HOURS))
                )
            except Exception:
                self.update_check_interval_hours = DEFAULT_UPDATE_CHECK_INTERVAL_HOURS
            try:
                self.last_update_check_ts = float(settings.get('last_update_check_ts', 0.0) or 0.0)
            except Exception:
                self.last_update_check_ts = 0.0
            self.updater_path = str(settings.get('updater_path', '') or '').strip()
        except Exception as e:
            print(f"Settings load failed: {e}, using defaults")
            self.adblock_enabled = True
            self.adblock_lists = ["https://easylist.to/easylist/easylist.txt"]
            self.tool_feature_flags = DEFAULT_TOOL_FEATURE_FLAGS.copy()
            self.site_preferences = {}
            self.site_automation_rules = {}
            self.home_card_visibility = DEFAULT_HOME_CARD_VISIBILITY.copy()
            self.home_pinned_links = []
            self.stock_favorites = DEFAULT_STOCK_SYMBOLS[:6]
            self.download_auto_sort_enabled = False
            self.startup_splash_style = "studio_nosa"
            self.startup_splash_custom = default_startup_splash_custom()
            self.mouse_gestures_enabled = True
            self.mouse_gesture_bindings = [dict(item) for item in DEFAULT_MOUSE_GESTURE_BINDINGS]
            self.user_agent_mode = "default"
            self.user_agent_custom = ""
            self.last_workspace_name = ""
            self.tab_sleep_enabled = True
            self.tab_sleep_minutes = 25
            self.tab_sleep_exclude_pinned = True
            self.split_view_orientation = "vertical"
            self.auto_check_updates = True
            self.update_repo = DEFAULT_UPDATE_REPO
            self.update_check_interval_hours = DEFAULT_UPDATE_CHECK_INTERVAL_HOURS
            self.last_update_check_ts = 0.0
            self.updater_path = ""

        self.ad_blocker.set_enabled(self.adblock_enabled)
        self.ad_blocker.set_blocklists(self.adblock_lists)
        self.ad_blocker.set_do_not_track(self.do_not_track)

    def _settings_snapshot(self):
        return {
            'new_tab_url': self.new_tab_url,
            'adblock_enabled': self.adblock_enabled,
            'adblock_lists': self.adblock_lists,
            'theme': self.theme,
            'accent_color': self.accent_color,
            'language': self.language,
            'font_size': self.font_size,
            'max_tab_width': self.max_tab_width,
            'tab_bar_position': self.tab_bar_position,
            'search_engine': self.search_engine,
            'restore_session': self.restore_session_on_start,
            'show_status_bar': self.show_status_bar_setting,
            'startup_splash_style': self.startup_splash_style,
            'startup_splash_custom': sanitize_startup_splash_custom(self.startup_splash_custom),
            'do_not_track': self.do_not_track,
            'javascript_enabled': self.javascript_enabled,
            'mouse_gestures_enabled': self.mouse_gestures_enabled,
            'mouse_gesture_bindings': sanitize_mouse_gesture_bindings(self.mouse_gesture_bindings),
            'user_agent_mode': normalize_user_agent_mode(self.user_agent_mode),
            'user_agent_custom': sanitize_custom_user_agent(self.user_agent_custom),
            'onboarding_completed': self.onboarding_completed,
            'last_workspace_name': self.last_workspace_name,
            'tab_sleep_enabled': self.tab_sleep_enabled,
            'tab_sleep_minutes': self.tab_sleep_minutes,
            'tab_sleep_exclude_pinned': self.tab_sleep_exclude_pinned,
            'tab_group_collapsed': self.tab_group_collapsed,
            'split_view_orientation': self.split_view_orientation,
            'tool_feature_flags': self.tool_feature_flags,
            'site_preferences': self.site_preferences,
            'site_automation_rules': self.site_automation_rules,
            'home_card_visibility': self.home_card_visibility,
            'home_pinned_links': self.home_pinned_links,
            'stock_favorites': self.stock_favorites,
            'download_auto_sort_enabled': self.download_auto_sort_enabled,
            'download_auto_sort_rules': self.download_auto_sort_rules,
            'auto_check_updates': self.auto_check_updates,
            'update_repo': self.update_repo,
            'update_check_interval_hours': self.update_check_interval_hours,
            'last_update_check_ts': self.last_update_check_ts,
            'updater_path': self.updater_path,
        }

    def save_settings(self):
        settings = self._settings_snapshot()
        try:
            _data_save(DATA_KEY_SETTINGS, settings, legacy_path=SETTINGS_FILE)
        except Exception as e:
            print(f"Failed to save settings: {e}")

    def load_bookmarks(self):
        try:
            raw = _data_load(DATA_KEY_BOOKMARKS, default=[], legacy_path=BOOKMARKS_FILE)
            if isinstance(raw, list):
                clean = []
                for item in raw:
                    if not isinstance(item, dict):
                        continue
                    normalized = self._normalize_bookmark_entry(item)
                    if normalized:
                        clean.append(normalized)
                self.bookmarks = clean
            else:
                self.bookmarks = []
        except Exception as e:
            print(f"ブックマーク読込失敗: {e}")
            self.bookmarks = []

    def save_bookmarks(self):
        try:
            _data_save(DATA_KEY_BOOKMARKS, self.bookmarks, legacy_path=BOOKMARKS_FILE)
        except Exception as e:
            print(f"Failed to save bookmarks: {e}")

    def _normalize_bookmark_entry(self, item):
        title = str(item.get("title", "")).strip() or "Untitled"
        url = str(item.get("url", "")).strip()
        if not url:
            return None
        location = str(item.get("location", "menu")).strip().lower()
        if location not in ("menu", "bar"):
            location = "menu"
        return {"title": title, "url": url, "location": location}

    def _bookmarks_by_location(self, location):
        key = str(location or "menu").strip().lower()
        return [b for b in self.bookmarks if str(b.get("location", "menu")).lower() == key]

    def load_history(self):
        try:
            self.history = _data_load(DATA_KEY_HISTORY, default=[], legacy_path=HISTORY_FILE)
            if isinstance(self.history, list) and len(self.history) > MAX_HISTORY_ENTRIES:
                self.history = self.history[-MAX_HISTORY_ENTRIES:]
        except Exception as e:
            print(f"履歴読込失敗: {e}")
            self.history = []

    def save_history(self):
        try:
            _data_save(DATA_KEY_HISTORY, self.history, legacy_path=HISTORY_FILE)
        except Exception as e:
            print(f"履歴保存失敗: {e}")

    def load_snapshots(self):
        try:
            data = _data_load(DATA_KEY_SNAPSHOTS, default=[], legacy_path=SNAPSHOTS_FILE)
            if isinstance(data, list):
                clean = []
                for item in data:
                    normalized = self._normalize_snapshot_entry(item)
                    if normalized:
                        clean.append(normalized)
                self.page_snapshots = clean
            else:
                self.page_snapshots = []
        except Exception:
            self.page_snapshots = []

    def save_snapshots(self):
        try:
            _data_save(DATA_KEY_SNAPSHOTS, self.page_snapshots, legacy_path=SNAPSHOTS_FILE)
        except Exception as e:
            print(f"スナップショット保存失敗: {e}")

    def _normalize_snapshot_entry(self, entry):
        if not isinstance(entry, dict):
            return None
        url = str(entry.get("url", "")).strip()
        if not url:
            return None
        title = str(entry.get("title", "")).replace("\r", " ").replace("\n", " ").strip() or "Untitled"
        timestamp = str(entry.get("timestamp", "")).strip() or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        content_text = str(entry.get("content_text", "") or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if len(content_text) > 50000:
            content_text = content_text[:50000]
        diff_summary = str(entry.get("diff_summary", "") or "").replace("\r", " ").replace("\n", " ").strip()
        try:
            content_length = max(0, int(entry.get("content_length", len(content_text)) or 0))
        except Exception:
            content_length = len(content_text)
        content_hash = str(entry.get("content_hash", "") or "").strip()
        if content_text and not content_hash:
            content_hash = hashlib.sha256(content_text.encode("utf-8")).hexdigest()[:16]
        return {
            "title": title[:160],
            "url": url,
            "timestamp": timestamp,
            "content_text": content_text,
            "content_hash": content_hash[:64],
            "content_length": content_length,
            "diff_summary": diff_summary[:240],
        }

    def _snapshot_extract_text_js(self):
        return """
            (() => {
                const pick = document.querySelector('article, main, [role="main"]') || document.body;
                const raw = pick ? (pick.innerText || pick.textContent || '') : '';
                const normalized = raw.replace(/\\s+/g, ' ').trim().slice(0, 50000);
                return {
                    title: (document.title || '').trim(),
                    text: normalized,
                    length: normalized.length,
                };
            })();
        """

    def _make_snapshot_entry(self, url, title, content_text="", diff_summary=""):
        clean_text = str(content_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        clean_text = clean_text[:50000]
        return self._normalize_snapshot_entry({
            "title": title,
            "url": url,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "content_text": clean_text,
            "content_hash": hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:16] if clean_text else "",
            "content_length": len(clean_text),
            "diff_summary": diff_summary,
        })

    def _find_previous_snapshot_index(self, url, before_index=None):
        target = str(url or "").strip()
        if not target:
            return -1
        limit = len(self.page_snapshots) if before_index is None else max(0, int(before_index))
        for idx in range(limit - 1, -1, -1):
            snap = self.page_snapshots[idx]
            if str(snap.get("url", "")).strip() == target:
                return idx
        return -1

    def _build_snapshot_diff_payload(self, previous_entry, current_entry):
        previous_text = str((previous_entry or {}).get("content_text", "") or "").strip()
        current_text = str((current_entry or {}).get("content_text", "") or "").strip()
        if not previous_text and not current_text:
            return {
                "summary": "本文が取得できなかったため差分は計算できません",
                "diff_text": "No extracted content available.",
            }
        if previous_text == current_text:
            return {
                "summary": "本文差分なし",
                "diff_text": "No content change detected.",
            }
        before_lines = previous_text.splitlines() or [previous_text]
        after_lines = current_text.splitlines() or [current_text]
        diff_lines = list(
            difflib.unified_diff(
                before_lines,
                after_lines,
                fromfile=(previous_entry or {}).get("timestamp", "before"),
                tofile=(current_entry or {}).get("timestamp", "after"),
                lineterm="",
                n=2,
            )
        )
        additions = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
        deletions = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
        summary = f"変更あり (+{additions} / -{deletions})"
        limited = diff_lines[:400]
        if len(diff_lines) > len(limited):
            limited.append(f"... ({len(diff_lines) - len(limited)} more lines)")
        return {
            "summary": summary,
            "diff_text": "\n".join(limited) if limited else "Change detected, but diff is empty.",
        }

    def show_snapshot_diff_dialog(self, snapshot_index=None, left_index=None, right_index=None, payload=None):
        if payload is None:
            if snapshot_index is not None:
                right_index = int(snapshot_index)
                if not (0 <= right_index < len(self.page_snapshots)):
                    self.status_bar.showMessage("差分対象のスナップショットが見つかりません", 2500)
                    return
                current_entry = self.page_snapshots[right_index]
                left_index = self._find_previous_snapshot_index(current_entry.get("url", ""), before_index=right_index)
                if left_index < 0:
                    QMessageBox.information(self, "スナップショット差分", "同じURLの比較元スナップショットがありません。")
                    return
                previous_entry = self.page_snapshots[left_index]
            else:
                if left_index is None or right_index is None:
                    return
                previous_entry = self.page_snapshots[int(left_index)]
                current_entry = self.page_snapshots[int(right_index)]
            payload = self._build_snapshot_diff_payload(previous_entry, current_entry)
        else:
            previous_entry = payload.get("previous_entry", {}) or {}
            current_entry = payload.get("current_entry", {}) or {}

        dialog = QDialog(self)
        dialog.setWindowTitle("スナップショット差分")
        dialog.resize(900, 640)
        layout = QVBoxLayout(dialog)
        header = QLabel(
            f"{current_entry.get('title', 'Untitled')}\n"
            f"{current_entry.get('url', '')}\n"
            f"比較: {previous_entry.get('timestamp', 'before')} -> {current_entry.get('timestamp', 'after')}  |  {payload.get('summary', '')}"
        )
        header.setWordWrap(True)
        header.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(header)
        editor = QTextEdit()
        editor.setReadOnly(True)
        editor.setFont(QFont("Courier New", 10))
        editor.setPlainText(str(payload.get("diff_text", "")))
        layout.addWidget(editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def load_workspaces(self):
        try:
            data = _data_load(DATA_KEY_WORKSPACES, default={}, legacy_path=WORKSPACES_FILE)
            if isinstance(data, dict):
                clean = {}
                for name, items in data.items():
                    if not isinstance(name, str):
                        continue
                    record = self._normalize_workspace_record(name, items)
                    if record.get("tabs"):
                        clean[name] = record
                self.workspaces = clean
            else:
                self.workspaces = {}
        except Exception:
            self.workspaces = {}

    def save_workspaces(self):
        try:
            payload = {}
            for name, record in self.workspaces.items():
                if not isinstance(name, str):
                    continue
                normalized = self._normalize_workspace_record(name, record)
                if normalized.get("tabs"):
                    normalized["meta"]["updated_at"] = datetime.now().isoformat()
                    payload[name] = normalized
            self.workspaces = payload
            _data_save(DATA_KEY_WORKSPACES, payload, legacy_path=WORKSPACES_FILE)
        except Exception as e:
            print(f"ワークスペース保存失敗: {e}")

    def load_reading_list(self):
        try:
            data = _data_load(DATA_KEY_READING_LIST, default=[], legacy_path=READING_LIST_FILE)
            if isinstance(data, list):
                clean = []
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url", "")).strip()
                    title = str(item.get("title", "")).strip() or "Untitled"
                    if not url:
                        continue
                    clean.append({
                        "url": url,
                        "title": title,
                        "added_at": str(item.get("added_at", "")),
                        "is_read": bool(item.get("is_read", False)),
                        "priority": int(item.get("priority", 0)),
                    })
                self.reading_list = clean
            else:
                self.reading_list = []
        except Exception:
            self.reading_list = []

    def save_reading_list(self):
        try:
            _data_save(DATA_KEY_READING_LIST, self.reading_list, legacy_path=READING_LIST_FILE)
        except Exception as e:
            print(f"リーディングリスト保存失敗: {e}")

    def _set_window_title_for_current_tab(self):
        browser = self.tabs.currentWidget() if hasattr(self, "tabs") else None
        base = (browser.page().title() if browser else "") or "VERX"
        prefix = "[Private] " if (browser and getattr(browser, "is_private", False)) else ""
        profile_tag = f"[{self.active_profile_name}] "
        self.setWindowTitle(f"{profile_tag}{prefix}{base} - VERX")

    def _force_close_all_tabs(self):
        if not hasattr(self, "tabs"):
            return
        for i in range(self.tabs.count() - 1, -1, -1):
            w = self.tabs.widget(i)
            self.tabs.removeTab(i)
            if w:
                try:
                    w.deleteLater()
                except Exception:
                    pass
        self.pinned_tabs = set()
        self.tab_group_assignments = {}
        self.tab_groups = {}
        self.reader_mode_tabs = set()
        self.closed_tabs = []
        self._browser_load_state = {}
        self._tab_last_active = {}

    def _reload_profile_data(self):
        self.load_settings()
        self.apply_user_agent_settings()
        self.load_bookmarks()
        self.load_history()
        self.load_snapshots()
        self.load_workspaces()
        self.load_reading_list()
        self.refresh_bookmark_bar()

    def switch_profile(self, name, recreate_tabs=True):
        target = sanitize_profile_name(name)
        if target == self.active_profile_name:
            self.status_bar.showMessage(f"既にプロファイル {target} を使用中です", 2200)
            return True
        if target not in self.available_profiles:
            self.available_profiles.append(target)
            self.available_profiles = save_profile_names(self.available_profiles)

        if hasattr(self, "side_panel"):
            self.side_panel.notes_panel.save_notes()
        self.save_settings()
        self.save_bookmarks()
        self.save_history()
        self.save_snapshots()
        self.save_workspaces()
        self.save_reading_list()
        self.save_session(dirty=False)

        self.active_profile_name = target
        set_active_profile_name(target)
        self._reload_profile_data()
        self.apply_theme()
        self.apply_localization_ui()
        self.apply_tool_settings_ui()
        self.apply_tab_bar_style()
        self.apply_tab_bar_position()
        if self.show_status_bar_setting:
            self.status_bar.show()
        else:
            self.status_bar.hide()

        if recreate_tabs:
            self._force_close_all_tabs()
            if self.restore_session_on_start:
                self.restore_session()
            else:
                self.add_new_tab(QUrl(self.new_tab_url), "ホーム")
        self._set_window_title_for_current_tab()
        self.status_bar.showMessage(f"プロファイルを切替: {target}", 2600)
        return True

    def create_profile(self, name):
        target = sanitize_profile_name(name)
        if target in self.available_profiles:
            self.status_bar.showMessage(f"既存プロファイルです: {target}", 2500)
            return False
        self.available_profiles.append(target)
        self.available_profiles = save_profile_names(self.available_profiles)
        self.status_bar.showMessage(f"プロファイルを作成しました: {target}", 2500)
        return True

    def delete_profile(self, name):
        target = sanitize_profile_name(name)
        if target == DEFAULT_PROFILE_NAME:
            self.status_bar.showMessage("default プロファイルは削除できません", 2800)
            return False
        if target not in self.available_profiles:
            self.status_bar.showMessage(f"プロファイルが見つかりません: {target}", 2800)
            return False
        self.available_profiles = [x for x in self.available_profiles if x != target]
        self.available_profiles = save_profile_names(self.available_profiles)
        if self.active_profile_name == target:
            self.switch_profile(DEFAULT_PROFILE_NAME, recreate_tabs=True)
        self.status_bar.showMessage(f"プロファイルを削除しました: {target}", 2600)
        return True

    def open_profile_manager_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("プロファイル管理")
        dialog.resize(420, 320)
        layout = QVBoxLayout(dialog)

        info = QLabel(f"現在のプロファイル: {self.active_profile_name}")
        info.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(info)

        profile_list = QListWidget()
        for name in self.available_profiles:
            item = QListWidgetItem(name)
            if name == self.active_profile_name:
                item.setText(f"{name} (active)")
            profile_list.addItem(item)
        layout.addWidget(profile_list)

        row = QHBoxLayout()
        create_btn = QPushButton("新規作成")
        switch_btn = QPushButton("切替")
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("secondary_btn")
        row.addWidget(create_btn)
        row.addWidget(switch_btn)
        row.addWidget(delete_btn)
        layout.addLayout(row)

        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        layout.addWidget(close_btn)

        def _selected_name():
            item = profile_list.currentItem()
            if not item:
                return ""
            return str(item.text()).replace(" (active)", "").strip()

        def _refresh():
            profile_list.clear()
            for n in self.available_profiles:
                txt = f"{n} (active)" if n == self.active_profile_name else n
                profile_list.addItem(txt)
            info.setText(f"現在のプロファイル: {self.active_profile_name}")

        def _create():
            name, ok = QInputDialog.getText(dialog, "新規プロファイル", "プロファイル名 (英数字/-/_):")
            if ok and str(name).strip():
                self.create_profile(name)
                _refresh()

        def _switch():
            n = _selected_name()
            if n:
                self.switch_profile(n, recreate_tabs=True)
                _refresh()

        def _delete():
            n = _selected_name()
            if not n:
                return
            ans = QMessageBox.question(
                dialog,
                "プロファイル削除",
                f"プロファイル {n} を削除しますか？\n(保存データはDB上に残る場合があります)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self.delete_profile(n)
                _refresh()

        create_btn.clicked.connect(_create)
        switch_btn.clicked.connect(_switch)
        delete_btn.clicked.connect(_delete)
        close_btn.clicked.connect(dialog.accept)
        dialog.exec()

    def _default_export_root_dir(self):
        export_dir = os.path.join(APP_DATA_DIR, "exports")
        try:
            os.makedirs(export_dir, exist_ok=True)
        except Exception:
            pass
        return export_dir

    def _build_export_json_path(self, stem):
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(stem or "verx-export")).strip("-")
        if not safe_stem:
            safe_stem = "verx-export"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return os.path.join(self._default_export_root_dir(), f"{safe_stem}-{stamp}.json")

    def export_user_data_snapshot(self, scope_text="all"):
        key = str(scope_text or "all").strip().lower()
        aliases = {
            "all": "all",
            "history": "history",
            "bookmarks": "bookmarks",
            "bookmark": "bookmarks",
            "reading": "reading_list",
            "reading-list": "reading_list",
            "reading_list": "reading_list",
            "workspaces": "workspaces",
            "workspace": "workspaces",
            "snapshots": "snapshots",
            "snapshot": "snapshots",
            "settings": "settings",
        }
        scope = aliases.get(key, "")
        if not scope:
            return "", ""
        payload = {
            "app": "VERX",
            "version": str(self.app_version),
            "profile": self.active_profile_name,
            "exported_at": datetime.now().isoformat(),
            "scope": scope,
            "counts": {},
            "data": {},
        }
        datasets = {
            "settings": self._settings_snapshot(),
            "bookmarks": list(self.bookmarks),
            "history": list(self.history),
            "reading_list": list(self.reading_list),
            "workspaces": dict(self.workspaces),
            "snapshots": list(self.page_snapshots),
        }
        include_keys = list(datasets.keys()) if scope == "all" else [scope]
        for name in include_keys:
            value = datasets.get(name)
            payload["data"][name] = value
            if isinstance(value, dict):
                payload["counts"][name] = len(value.keys())
            elif isinstance(value, list):
                payload["counts"][name] = len(value)
            else:
                payload["counts"][name] = 1 if value is not None else 0
        save_path = self._build_export_json_path(f"verx-{scope}")
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return save_path, scope

    def _collect_session_tabs(self):
        tabs = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser or browser.is_private:
                continue
            snapshot = self._tab_state_snapshot(browser, i)
            u = snapshot.get("url", "")
            if u and u != "about:blank":
                tabs.append({
                    "url": u,
                    "title": snapshot.get("title", "Untitled"),
                })
        return tabs

    def save_session(self, dirty=True):
        tabs = self._collect_session_tabs()
        urls = [item.get("url", "") for item in tabs if item.get("url")]
        session_state = {
            "dirty": bool(dirty),
            "saved_at": datetime.now().isoformat(),
            "current_index": max(self.tabs.currentIndex(), 0),
            "tabs": tabs,
        }
        try:
            _data_save(DATA_KEY_SESSION_URLS, urls, legacy_path=SESSION_FILE)
        except Exception as e:
            print(f"Failed to save session: {e}")
        try:
            _data_save(DATA_KEY_SESSION_STATE, session_state, legacy_path=SESSION_STATE_FILE)
        except Exception as e:
            print(f"Failed to save session state: {e}")
        self._session_dirty = bool(dirty)

    def _normalize_session_restore_url(self, raw_url):
        text = str(raw_url or "").strip()
        if not text:
            return None, ""
        qurl = QUrl.fromUserInput(text)
        if not qurl.isValid() or not qurl.toString().strip():
            return None, ""
        key_url = QUrl(qurl)
        key_url.setFragment("")
        key_url.setUserName("")
        key_url.setPassword("")
        key = key_url.toString().strip().lower()
        return qurl, key

    def restore_session(self):
        restored = False
        restored_index = 0
        state = _data_load(DATA_KEY_SESSION_STATE, default=None, legacy_path=SESSION_STATE_FILE)
        seen_keys = set()
        restored_count = 0
        if isinstance(state, dict):
            tab_items = state.get("tabs", [])
            if isinstance(tab_items, list) and tab_items:
                for item in tab_items:
                    if isinstance(item, dict):
                        url = str(item.get("url", "")).strip()
                        title = str(item.get("title", "")).strip() or "新しいタブ"
                        qurl, key = self._normalize_session_restore_url(url)
                        if not qurl or not key or key in seen_keys:
                            continue
                        seen_keys.add(key)
                        self.add_new_tab(qurl, title)
                        restored = True
                        restored_count += 1
                        if restored_count >= MAX_SESSION_RESTORE_TABS:
                            break
                if restored:
                    restored_index = int(state.get("current_index", 0) or 0)
                    if state.get("dirty", False):
                        self._crash_recovered = True
        if not restored:
            try:
                urls = _data_load(DATA_KEY_SESSION_URLS, default=[], legacy_path=SESSION_FILE)
                if urls and isinstance(urls, list):
                    for url in urls:
                        qurl, key = self._normalize_session_restore_url(url)
                        if not qurl or not key or key in seen_keys:
                            continue
                        seen_keys.add(key)
                        self.add_new_tab(qurl)
                        restored = True
                        restored_count += 1
                        if restored_count >= MAX_SESSION_RESTORE_TABS:
                            break
            except Exception as e:
                print(f"セッション復元失敗: {e}")
        if restored:
            if self.tabs.count() > 0:
                self.tabs.setCurrentIndex(min(max(restored_index, 0), self.tabs.count() - 1))
            self.save_session(dirty=True)
            if restored_count >= MAX_SESSION_RESTORE_TABS:
                self.status_bar.showMessage(
                    f"セッション復元は上限 {MAX_SESSION_RESTORE_TABS} タブまでに制限しました",
                    3200
                )
            if self._crash_recovered:
                QMessageBox.information(self, "セッション復元", "前回の終了が異常だったため、タブを復元しました。")
            return
        self.add_new_tab(QUrl(self.new_tab_url), "Home")
        self.save_session(dirty=True)

    def closeEvent(self, event):
        # メモを自動保存
        if hasattr(self, 'side_panel'):
            self.side_panel.notes_panel.save_notes()
        if hasattr(self, "session_timer") and self.session_timer:
            self.session_timer.stop()
        if hasattr(self, "tab_sleep_timer") and self.tab_sleep_timer:
            self.tab_sleep_timer.stop()
        self.save_snapshots()
        self.save_workspaces()
        self.save_reading_list()
        self.save_session(dirty=False)
        event.accept()

    # ============================================================
    # ダイアログ
    # ============================================================
    def open_settings_dialog(self, open_to_tab=None):
        current_settings = {
            'new_tab_url': self.new_tab_url,
            'adblock_enabled': self.adblock_enabled,
            'adblock_lists': self.adblock_lists,
            'theme': self.theme,
            'accent_color': self.accent_color,
            'language': self.language,
            'font_size': self.font_size,
            'max_tab_width': self.max_tab_width,
            'tab_bar_position': self.tab_bar_position,
            'search_engine': self.search_engine,
            'restore_session': self.restore_session_on_start,
            'show_status_bar': self.show_status_bar_setting,
            'tab_sleep_enabled': self.tab_sleep_enabled,
            'tab_sleep_minutes': self.tab_sleep_minutes,
            'tab_sleep_exclude_pinned': self.tab_sleep_exclude_pinned,
            'startup_splash_style': self.startup_splash_style,
            'startup_splash_custom': self.startup_splash_custom,
            'do_not_track': self.do_not_track,
            'javascript_enabled': self.javascript_enabled,
            'mouse_gestures_enabled': self.mouse_gestures_enabled,
            'mouse_gesture_bindings': sanitize_mouse_gesture_bindings(self.mouse_gesture_bindings),
            'user_agent_mode': self.user_agent_mode,
            'user_agent_custom': self.user_agent_custom,
            'tool_feature_flags': self.tool_feature_flags,
        }
        dialog = SettingsDialog(self, settings=current_settings)

        if open_to_tab == "about":
            if hasattr(dialog, "tab_widget") and hasattr(dialog, "about_tab_index"):
                dialog.tab_widget.setCurrentIndex(int(dialog.about_tab_index))

        if dialog.exec():
            new_settings = dialog.get_settings()

            old_theme = self.theme
            self.new_tab_url = new_settings['new_tab_url']
            self.adblock_enabled = new_settings['adblock_enabled']
            self.adblock_lists = new_settings['adblock_lists']
            self.theme = new_settings['theme']
            self.accent_color = _normalize_hex_color(new_settings.get('accent_color', '#af52de'))
            self.language = new_settings.get('language', 'ja')
            self.font_size = new_settings['font_size']
            self.max_tab_width = new_settings['max_tab_width']
            self.tab_bar_position = new_settings.get('tab_bar_position', 'top')
            self.search_engine = new_settings['search_engine']
            self.restore_session_on_start = new_settings['restore_session']
            self.show_status_bar_setting = new_settings['show_status_bar']
            self.tab_sleep_enabled = bool(new_settings.get('tab_sleep_enabled', self.tab_sleep_enabled))
            self.tab_sleep_minutes = max(2, min(240, int(new_settings.get('tab_sleep_minutes', self.tab_sleep_minutes))))
            self.tab_sleep_exclude_pinned = bool(new_settings.get('tab_sleep_exclude_pinned', self.tab_sleep_exclude_pinned))
            self.startup_splash_style = normalize_startup_splash_style(
                new_settings.get('startup_splash_style', self.startup_splash_style)
            )
            self.startup_splash_custom = sanitize_startup_splash_custom(
                new_settings.get('startup_splash_custom', self.startup_splash_custom)
            )
            self.do_not_track = new_settings['do_not_track']
            self.javascript_enabled = new_settings['javascript_enabled']
            self.mouse_gestures_enabled = bool(new_settings.get('mouse_gestures_enabled', self.mouse_gestures_enabled))
            self.mouse_gesture_bindings = sanitize_mouse_gesture_bindings(
                new_settings.get('mouse_gesture_bindings', self.mouse_gesture_bindings)
            )
            self.user_agent_mode = normalize_user_agent_mode(new_settings.get('user_agent_mode', self.user_agent_mode))
            self.user_agent_custom = sanitize_custom_user_agent(new_settings.get('user_agent_custom', self.user_agent_custom))
            self.tool_feature_flags = new_settings.get('tool_feature_flags', DEFAULT_TOOL_FEATURE_FLAGS.copy())

            self.save_settings()
            self.apply_user_agent_settings()

            self.ad_blocker.set_enabled(self.adblock_enabled)
            self.ad_blocker.set_blocklists(self.adblock_lists)
            self.ad_blocker.set_do_not_track(self.do_not_track)

            # テーマ変更
            if old_theme != self.theme:
                self.apply_theme()

            # ステータスバー表示切り替え
            if self.show_status_bar_setting:
                self.status_bar.show()
            else:
                self.status_bar.hide()

            # タブ幅更新
            self.apply_tab_bar_style()
            self.apply_tab_bar_position()
            self.apply_localization_ui()
            self.apply_tool_settings_ui()
            for idx in range(self.tabs.count()):
                b = self.tabs.widget(idx)
                if b:
                    self.apply_site_preferences(b, b.url())
            self.save_session(dirty=True)

    def show_history_dialog(self):
        dialog = HistoryDialog(self.history, self)
        dialog.history_selected.connect(self.add_new_tab)
        dialog.exec()

    def show_bookmark_manager_dialog(self):
        dialog = BookmarkManagerDialog(self, self)
        dialog.exec()

    def show_shortcuts_dialog(self):
        dialog = ShortcutsDialog(self)
        dialog.exec()

    def show_tab_manager_dialog(self):
        if not self.require_tool_feature('tab_manager', "タブマネージャー"):
            return
        dialog = TabManagerDialog(self, self)
        dialog.exec()

    def show_snapshot_dialog(self):
        if not self.require_tool_feature('snapshots', "スナップショット"):
            return
        dialog = SnapshotDialog(self, self)
        dialog.exec()

    def show_workspace_manager_dialog(self):
        if not self.require_tool_feature('workspace_tools', "ワークスペース機能"):
            return
        dialog = WorkspaceManagerDialog(self, self)
        dialog.exec()

    def show_auto_refresh_dialog(self):
        if not self.require_tool_feature('bulk_tab_tools', "一括タブ機能"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        current_interval = browser.get_auto_refresh_interval()
        dialog = AutoRefreshDialog(self, current_interval)
        if dialog.exec():
            interval = dialog.get_interval()
            browser.set_auto_refresh(interval)
            if interval > 0:
                self.status_bar.showMessage(f"Auto-refresh set to every {interval} seconds", 3000)
            else:
                self.status_bar.showMessage("Auto-refresh disabled", 3000)

    # ============================================================
    # テーマ
    # ============================================================
    def apply_theme(self):
        if self.theme == 'dark':
            QApplication.instance().setStyleSheet(themed_stylesheet(DARK_STYLESHEET, self.accent_color))
        else:
            QApplication.instance().setStyleSheet(themed_stylesheet(LIGHT_STYLESHEET, self.accent_color))
        if hasattr(self, 'load_indicator') and self.load_indicator:
            self.load_indicator.setStyleSheet(f"color: {self.accent_color}; font-size: 9pt;")

    def apply_localization_ui(self):
        app = QApplication.instance()
        if app:
            app.setProperty("verx_lang", self.language)
        if hasattr(self, 'url_bar') and self.url_bar:
            self.url_bar.setPlaceholderText(i18n_text(self.language, "url_placeholder", "URLまたは検索語を入力して Enter"))
        localize_widget_tree(self, self.language)

    def eventFilter(self, obj, event):
        try:
            browser = self.tabs.currentWidget() if hasattr(self, "tabs") else None
            if (
                browser
                and isinstance(browser, WebEngineView)
                and browser.route_mouse_gesture_event(obj, event)
            ):
                return True
            if event and event.type() in (QEvent.Type.Show, QEvent.Type.LanguageChange):
                if isinstance(obj, QWidget):
                    localize_widget_tree(obj, self.language)
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def apply_tab_bar_position(self):
        pos_map = {
            'top': QTabWidget.TabPosition.North,
            'bottom': QTabWidget.TabPosition.South,
            'left': QTabWidget.TabPosition.West,
            'right': QTabWidget.TabPosition.East,
        }
        pos_key = self.tab_bar_position if self.tab_bar_position in pos_map else 'top'
        self.tab_bar_position = pos_key
        if hasattr(self, 'tabs') and self.tabs:
            self.tabs.setTabPosition(pos_map[pos_key])
            tab_bar = self.tabs.tabBar()
            tab_bar.setExpanding(False)
            tab_bar.setUsesScrollButtons(True)
            tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
            self.apply_tab_bar_style()

    def apply_tab_bar_style(self):
        if not hasattr(self, 'tabs') or not self.tabs:
            return
        tab_bar = self.tabs.tabBar()
        if hasattr(tab_bar, "set_side_tab_width"):
            tab_bar.set_side_tab_width(int(self.max_tab_width))
        is_vertical = self.tab_bar_position in ('left', 'right')
        if is_vertical:
            vertical_width = max(80, min(int(self.max_tab_width), 400))
            style = (
                "QTabBar::tab { "
                f"max-width: {vertical_width}px; "
                f"min-width: {vertical_width}px; "
                "min-height: 30px; "
                "max-height: 34px; "
                "padding: 4px 24px 4px 10px; "
                "}"
                "QTabBar::close-button { "
                "width: 14px; "
                "height: 14px; "
                "margin-right: 6px; "
                "}"
            )
        else:
            style = f"QTabBar::tab {{ max-width: {int(self.max_tab_width)}px; }}"
        self.tabs.tabBar().setStyleSheet(style)

    def is_tool_feature_enabled(self, key):
        return bool(self.tool_feature_flags.get(key, True))

    def require_tool_feature(self, key, label):
        if self.is_tool_feature_enabled(key):
            return True
        msg = f"{label} は設定で無効化されています。"
        if hasattr(self, 'status_bar') and self.status_bar:
            self.status_bar.showMessage(msg, 3000)
        return False

    def apply_tool_settings_ui(self):
        if hasattr(self, 'side_panel') and hasattr(self.side_panel, 'panel_tabs') and hasattr(self.side_panel, 'tools_tab_index'):
            enabled = self.is_tool_feature_enabled('tools_hub')
            self.side_panel.panel_tabs.setTabEnabled(self.side_panel.tools_tab_index, enabled)
            if not enabled and self.side_panel.panel_tabs.currentIndex() == self.side_panel.tools_tab_index:
                self.side_panel.panel_tabs.setCurrentWidget(self.side_panel.notes_panel)

    # ============================================================
    # メニュー構築
    # ============================================================
    def build_workspace_menu(self):
        self.workspace_menu.clear()

        if not self.is_tool_feature_enabled('workspace_tools'):
            disabled_action = self.workspace_menu.addAction("ワークスペース機能は設定で無効化されています")
            disabled_action.setEnabled(False)
            return

        manage_ws_action = self.workspace_menu.addAction("ワークスペース管理")
        manage_ws_action.setIcon(qta.icon('fa5s.window-restore'))
        manage_ws_action.triggered.connect(self.show_workspace_manager_dialog)

        save_ws_action = self.workspace_menu.addAction("現在のタブをワークスペース保存")
        save_ws_action.setIcon(qta.icon('fa5s.save'))
        save_ws_action.triggered.connect(self.save_current_as_workspace)

        if self.last_workspace_name and self.last_workspace_name in self.workspaces:
            resume_action = self.workspace_menu.addAction(f"前回のワークスペースを再開: {self.last_workspace_name}")
            resume_action.setIcon(qta.icon('fa5s.history'))
            resume_action.triggered.connect(self.resume_last_workspace)

        dashboard_action = self.workspace_menu.addAction("ダッシュボードを開く")
        dashboard_action.setIcon(qta.icon('fa5s.tachometer-alt'))
        dashboard_action.triggered.connect(self.open_dashboard_tab)

        home_action = self.workspace_menu.addAction("VerX Homeを開く")
        home_action.setIcon(qta.icon('fa5s.home'))
        home_action.triggered.connect(self.open_verx_home)

        if self.workspaces:
            self.workspace_menu.addSeparator()
            recent_names = self._recent_workspace_names(limit=4)
            if recent_names:
                recent_menu = self.workspace_menu.addMenu("最近使ったワークスペース")
                recent_menu.setIcon(qta.icon('fa5s.history'))
                for name in recent_names:
                    recent_action = recent_menu.addAction(name)
                    recent_action.triggered.connect(partial(self.open_workspace, name, False))
                self.workspace_menu.addSeparator()
            for name in sorted(self.workspaces.keys(), key=lambda x: x.lower()):
                open_action = self.workspace_menu.addAction(f"開く: {name}")
                open_action.triggered.connect(partial(self.open_workspace, name, False))
                append_action = self.workspace_menu.addAction(f"追加で開く: {name}")
                append_action.triggered.connect(partial(self.open_workspace, name, True))

    def build_bookmarks_menu(self):
        self.bookmarks_menu.clear()
        add_action = self.bookmarks_menu.addAction("このページをブックマーク")
        add_action.setIcon(qta.icon('fa5s.star'))
        add_action.triggered.connect(self.add_bookmark)
        manage_action = self.bookmarks_menu.addAction("ブックマークを管理...")
        manage_action.setIcon(qta.icon('fa5s.folder-open'))
        manage_action.triggered.connect(self.show_bookmark_manager_dialog)
        self.bookmarks_menu.addSeparator()
        menu_bookmarks = self._bookmarks_by_location("menu")
        if not menu_bookmarks:
            empty_action = self.bookmarks_menu.addAction("ブックマーク一覧は空です")
            empty_action.setEnabled(False)
            return
        for bookmark in sorted(menu_bookmarks, key=lambda item: item['title']):
            action = self.bookmarks_menu.addAction(bookmark['title'])
            action.setData(bookmark)
            action.triggered.connect(partial(self.open_url_in_current_tab, bookmark['url']))

    def refresh_bookmark_bar(self):
        if not hasattr(self, "bookmark_bar") or not self.bookmark_bar:
            return
        self.bookmark_bar.clear()
        bar_items = self._bookmarks_by_location("bar")
        if not bar_items:
            self.bookmark_bar.hide()
            return
        self.bookmark_bar.show()
        for bookmark in bar_items:
            title = str(bookmark.get("title", "")).strip() or str(bookmark.get("url", ""))
            text = title[:18] + "..." if len(title) > 18 else title
            action = self.bookmark_bar.addAction(text)
            action.setToolTip(str(bookmark.get("url", "")))
            action.triggered.connect(partial(self.open_url_in_current_tab, bookmark.get("url", "")))

    def build_history_menu(self):
        self.history_menu.clear()
        def _menu_label(title, url, limit=72):
            t = str(title or "").replace("\r", " ").replace("\n", " ").strip()
            u = str(url or "").strip()
            if not t:
                t = u or "Untitled"
            text = t
            if len(text) > int(limit):
                text = text[:max(0, int(limit) - 1)].rstrip() + "…"
            return text
        recent_history = sorted(self.history, key=lambda item: item['timestamp'], reverse=True)[:20]
        for item in recent_history:
            label = _menu_label(item.get('title', ''), item.get('url', ''))
            action = self.history_menu.addAction(label)
            action.setToolTip(f"{str(item.get('title', '')).strip()}\n{str(item.get('url', '')).strip()}".strip())
            action.triggered.connect(partial(self.open_url_in_current_tab, item['url']))
        if self.history:
            self.history_menu.addSeparator()
            show_all_action = self.history_menu.addAction("履歴をすべて表示")
            show_all_action.triggered.connect(self.show_history_dialog)
            clear_action = self.history_menu.addAction("履歴を削除")
            clear_action.setIcon(qta.icon('fa5s.trash-alt'))
            clear_action.triggered.connect(self.clear_history)

    def show_bookmark_context_menu(self, pos):
        action = self.bookmarks_menu.actionAt(pos)
        if action and action.data():
            context_menu = QMenu(self)
            delete_action = context_menu.addAction("削除")
            delete_action.setIcon(qta.icon('fa5s.trash-alt'))
            delete_action.triggered.connect(partial(self.delete_bookmark, action.data()))
            context_menu.exec(self.bookmarks_menu.mapToGlobal(pos))

    def show_tab_context_menu(self, pos):
        index = self.tabs.tabBar().tabAt(pos)
        if index == -1:
            return
        browser = self.tabs.widget(index)
        if not browser:
            return
        snapshot = self._tab_state_snapshot(browser, index)

        context_menu = QMenu(self)

        def run_on_tab(fn):
            self.tabs.setCurrentIndex(index)
            fn()

        # Pin/Unpin
        is_pinned = index in self.pinned_tabs
        pin_text = "ピン留めを解除" if is_pinned else "ピン留めする"
        pin_icon = qta.icon('fa5s.thumbtack')
        pin_action = context_menu.addAction(pin_icon, pin_text)
        pin_action.triggered.connect(lambda: self.toggle_pin_tab(index))

        # Mute/Unmute
        is_muted = browser.page().isAudioMuted()
        mute_action_text = "ミュート解除" if is_muted else "ミュート"
        mute_icon = qta.icon('fa5s.volume-up') if is_muted else qta.icon('fa5s.volume-mute')
        mute_action = context_menu.addAction(mute_icon, mute_action_text)
        mute_action.triggered.connect(lambda: browser.page().setAudioMuted(not is_muted))

        # Auto-refresh
        ar_action = context_menu.addAction(qta.icon('fa5s.sync-alt'), "自動更新タイマー...")
        ar_action.triggered.connect(lambda: run_on_tab(self.show_auto_refresh_dialog))

        reader_action = context_menu.addAction(qta.icon('fa5s.book-open'), "リーダーモード切替")
        reader_action.triggered.connect(lambda: run_on_tab(self.toggle_reader_mode))

        snapshot_action = context_menu.addAction(qta.icon('fa5s.camera-retro'), "スナップショット保存")
        snapshot_action.triggered.connect(lambda: run_on_tab(self.capture_page_snapshot))

        sleep_text = "タブを復帰" if snapshot.get("sleeping", False) else "タブを休止"
        sleep_icon = qta.icon('fa5s.play-circle') if snapshot.get("sleeping", False) else qta.icon('fa5s.moon')
        sleep_action = context_menu.addAction(sleep_icon, sleep_text)
        if snapshot.get("sleeping", False):
            sleep_action.triggered.connect(lambda: self.wake_tab_at_index(index))
        else:
            sleep_action.triggered.connect(lambda: self.sleep_tab_at_index(index))

        copy_url_action = context_menu.addAction(qta.icon('fa5s.copy'), "タブURLをコピー")
        copy_url_action.triggered.connect(lambda: QApplication.clipboard().setText(snapshot.get("url", "")))

        copy_title_url_action = context_menu.addAction(qta.icon('fa5s.share-alt'), "タブのタイトル + URLをコピー")
        copy_title_url_action.triggered.connect(
            lambda: QApplication.clipboard().setText(f"{snapshot.get('title', '')}\n{snapshot.get('url', '')}")
        )

        save_html_action = context_menu.addAction(qta.icon('fa5s.file-alt'), "タブをHTML保存")
        save_html_action.triggered.connect(lambda: run_on_tab(self.save_current_page_html))

        save_pdf_action = context_menu.addAction(qta.icon('fa5s.file-pdf'), "タブをPDF保存")
        save_pdf_action.triggered.connect(lambda: run_on_tab(self.save_current_page_pdf))

        # Duplicate
        dup_action = context_menu.addAction(qta.icon('fa5s.clone'), "タブを複製")
        dup_action.triggered.connect(lambda: self.add_new_tab(QUrl.fromUserInput(snapshot.get("url", ""))))

        context_menu.addSeparator()
        current_group = self._tab_group_for_index(index)
        if current_group:
            clear_group_action = context_menu.addAction(qta.icon('fa5s.times-circle'), f"グループ解除 ({current_group})")
            clear_group_action.triggered.connect(lambda: self._clear_tab_group_for_index(index))
        add_group_action = context_menu.addAction(qta.icon('fa5s.object-group'), "グループに追加...")
        def _assign_group_from_menu():
            default_name = current_group or ""
            name, ok = QInputDialog.getText(self, "タブグループ", "グループ名:", text=default_name)
            if not ok:
                return
            name = self._normalize_tab_group_name(name)
            if not name:
                return
            existing_color = self.tab_groups.get(name, {}).get("color", "#6ea8ff")
            color = QColorDialog.getColor(QColor(existing_color), self, "グループ色")
            hex_color = color.name() if color.isValid() else existing_color
            self._set_tab_group_for_index(index, name, hex_color)
        add_group_action.triggered.connect(_assign_group_from_menu)

        # グループの折りたたみ・展開オプション
        if current_group:
            context_menu.addSeparator()
            if self._is_tab_group_collapsed(current_group):
                expand_action = context_menu.addAction(qta.icon('fa5s.expand'), f"グループを展開 ({current_group})")
                expand_action.triggered.connect(lambda: self._expand_tab_group(current_group))
            else:
                collapse_action = context_menu.addAction(qta.icon('fa5s.compress'), f"グループを折りたたむ ({current_group})")
                collapse_action.triggered.connect(lambda: self._collapse_tab_group(current_group))

        context_menu.addSeparator()

        site_save_action = context_menu.addAction(qta.icon('fa5s.save'), "このサイト設定を保存")
        site_save_action.triggered.connect(lambda: run_on_tab(self.save_current_site_preferences))

        site_clear_action = context_menu.addAction(qta.icon('fa5s.eraser'), "このサイト設定を削除")
        site_clear_action.triggered.connect(lambda: run_on_tab(self.clear_current_site_preferences))

        site_rule_center_action = context_menu.addAction(qta.icon('fa5s.user-cog'), "サイトルールセンター")
        site_rule_center_action.triggered.connect(lambda: run_on_tab(self.open_site_rule_panel))

        host = self._site_key_from_qurl(browser.url())
        notif_enabled = bool(self.site_preferences.get(host, {}).get("notifications_enabled", True))
        notif_text = "このサイトの通知をブロック" if notif_enabled else "このサイトの通知を許可"
        notif_action = context_menu.addAction(qta.icon('fa5s.bell'), notif_text)
        notif_action.triggered.connect(lambda: run_on_tab(lambda: self.set_current_site_notifications(not notif_enabled)))

        norm_host = self._normalize_host_key(host)
        auto_mute_enabled = bool(self.site_automation_rules.get(norm_host, {}).get("mute", False)) if norm_host else False
        auto_mute_text = "このサイト自動ミュートを解除" if auto_mute_enabled else "このサイト自動ミュートを有効化"
        auto_mute_action = context_menu.addAction(qta.icon('fa5s.volume-mute'), auto_mute_text)
        auto_mute_action.triggered.connect(
            lambda: run_on_tab(lambda: self.set_automation_rule(norm_host, "mute", not auto_mute_enabled))
        )

        auto_rules_manage = context_menu.addAction(qta.icon('fa5s.cogs'), "自動化ルールを管理")
        auto_rules_manage.triggered.connect(self.open_automation_rules_dialog)

        home_customize_action = context_menu.addAction(qta.icon('fa5s.sliders-h'), "ホームをカスタマイズ")
        home_customize_action.triggered.connect(self.customize_verx_home)

        context_menu.addSeparator()

        # Private
        private_action = context_menu.addAction(qta.icon('fa5s.user-secret'), "プライベートタブで開く")
        private_action.triggered.connect(lambda: self.add_private_tab(browser.url()))

        context_menu.addSeparator()

        close_action = context_menu.addAction("タブを閉じる")
        close_action.triggered.connect(lambda: self.close_current_tab(index))

        close_others_action = context_menu.addAction("他のタブを閉じる")
        close_others_action.triggered.connect(lambda: self.close_other_tabs(index))

        close_left_action = context_menu.addAction("左側のタブを閉じる")
        close_left_action.triggered.connect(lambda: self.close_tabs_to_left(index))

        close_right_action = context_menu.addAction("右側のタブを閉じる")
        close_right_action.triggered.connect(lambda: self.close_tabs_to_right(index))

        context_menu.exec(self.tabs.mapToGlobal(pos))

    # ============================================================
    # 機能
    # ============================================================
    def build_command_palette_items(self):
        items = [
            {"label": "開く: VerXホーム", "search": "home dashboard verx", "kind": "action", "action": "open_home", "description": "内部ホームページを開きます。"},
            {"label": "開く: ヘルプ", "search": "help manual guide docs", "kind": "action", "action": "open_help", "description": "ショートカットと URL コマンド一覧を表示します。"},
            {"label": "開く: 設定", "search": "settings", "kind": "action", "action": "open_settings", "description": "設定ダイアログを開きます。"},
            {"label": "開く: ブックマーク管理", "search": "bookmark manager organize delete", "kind": "action", "action": "open_bookmarks_manage", "description": "保存済みブックマークを整理します。"},
            {"label": "開く: 履歴", "search": "history", "kind": "action", "action": "open_history", "description": "閲覧履歴ダイアログを開きます。"},
            {"label": "開く: ワークスペース管理", "search": "workspace", "kind": "action", "action": "open_workspaces", "description": "ワークスペース一覧を開きます。"},
            {"label": "開く: サイトルールセンター", "search": "site rules permissions automation", "kind": "action", "action": "open_site_rule_center", "description": "サイト別設定・権限・自動化ルールを統合管理します。"},
            {"label": "開く: リーディングリスト", "search": "reading list", "kind": "action", "action": "open_reading_list", "description": "あとで読む一覧を開きます。"},
            {"label": "開く: PCベンチマーク", "search": "benchmark pc speed", "kind": "action", "action": "open_benchmark", "description": "内蔵ベンチマークを起動します。"},
            {"label": "開く: 株価表示ツール", "search": "stock quote market finance", "kind": "action", "action": "open_stock_tool", "description": "株価ツールを開きます。"},
            {"label": "開く: バルクURLオープナー", "search": "bulk url open batch", "kind": "action", "action": "bulk_url_open", "description": "複数 URL をまとめて開きます。"},
            {"label": "開く: タブ健全性レポート", "search": "tab health security duplicate", "kind": "action", "action": "tab_health_report", "description": "タブの状態を診断します。"},
            {"label": "実行: 読了時間インサイト", "search": "reading time estimate", "kind": "action", "action": "read_time_insight", "description": "現在ページの読了時間を推定します。"},
            {"label": "実行: 現在タブを複製", "search": "duplicate clone tab", "kind": "action", "action": "duplicate_tab", "description": "現在タブを複製します。"},
            {"label": "実行: ランダムなブックマークを開く", "search": "bookmark random", "kind": "action", "action": "open_random_bookmark", "description": "保存済みブックマークからランダムに開きます。"},
            {"label": "実行: 右側のタブを閉じる", "search": "close right tabs", "kind": "action", "action": "close_tabs_right", "description": "現在タブより右のタブを閉じます。"},
            {"label": "実行: 現在ページをリーディングリストへ追加", "search": "read later save", "kind": "action", "action": "add_reading", "description": "現在ページをあとで読むに追加します。"},
            {"label": "開く: ホームカスタマイズ", "search": "home customize", "kind": "action", "action": "customize_home", "description": "ホームカード表示やピン留めを編集します。"},
            {"label": "開く: コマンドヘルプ", "search": "url command help", "kind": "action", "action": "url_help", "description": "URL コマンド一覧を表示します。"},
            {"label": "実行: 重複タブを整理", "search": "cleanup duplicate tabs", "kind": "action", "action": "cleanup_tabs", "description": "重複 URL のタブを整理します。"},
            {"label": "実行: タブルーレット", "search": "tab roulette random jump", "kind": "action", "action": "tab_roulette", "description": "ランダムなタブへ移動します。"},
            {"label": "実行: フォーカスモード開始", "search": "focus mode distraction", "kind": "action", "action": "focus_mode", "description": "余計な UI を減らした閲覧モードへ入ります。"},
            {"label": "実行: セッション分析レポート", "search": "session insight report analytics", "kind": "action", "action": "session_report", "description": "現在のセッション統計を表示します。"},
        ]
        for b in self.bookmarks[-80:]:
            title = str(b.get("title", "Untitled"))
            url = str(b.get("url", ""))
            if url:
                items.append({
                    "label": f"ブックマーク: {title}",
                    "search": f"{title} {url} bookmark",
                    "kind": "url",
                    "url": url,
                    "description": url,
                })
        for h in reversed(self.history[-120:]):
            title = str(h.get("title", "Untitled"))
            url = str(h.get("url", ""))
            if url:
                items.append({
                    "label": f"履歴: {title}",
                    "search": f"{title} {url} history",
                    "kind": "url",
                    "url": url,
                    "description": url,
                })
        for name in sorted(self.workspaces.keys(), key=lambda x: x.lower())[:50]:
            tabs = self._workspace_tabs(name)
            meta = self._workspace_meta(name)
            summary = str(meta.get("summary", "")).strip()
            items.append({
                "label": f"ワークスペース: {name} ({len(tabs)} タブ){' | ' + summary if summary else ''}",
                "search": f"{name} workspace {summary}",
                "kind": "workspace",
                "workspace": name,
                "description": self._workspace_tooltip(name),
            })
        for r in self.reading_list[-80:]:
            title = str(r.get("title", "Untitled"))
            url = str(r.get("url", ""))
            if url:
                items.append({
                    "label": f"読む: {title}",
                    "search": f"{title} {url} reading read later",
                    "kind": "reading",
                    "url": url,
                    "description": url,
                })
        return items

    def build_palette_runtime_items(self, raw_query):
        text = str(raw_query or "").strip()
        items = []
        command_templates = [
            (":workspace-smart", "現在のタブ構成からスマート命名でワークスペース保存"),
            (":workspace-last", "前回開いたワークスペースを再開"),
            (":snapshot-refresh", "現在ページを再取得して前回スナップショットと比較"),
            (":tabsleep-now", "現在タブを即時休止"),
            (":tabsleep-list", "休止中タブの一覧を開く"),
            (":tabwake", "現在タブを復帰"),
            (":tabwake-all", "休止中タブをすべて復帰"),
            (":group list", "定義済みタブグループ一覧"),
            (":rule list", "自動化ルール一覧"),
            (":downloads-summary", "ダウンロード状況サマリ"),
        ]
        lower = text.lower()
        for command, description in command_templates:
            search = f"{command} {description}".lower()
            if not text or lower in search:
                items.append({
                    "label": f"コマンド: {command}",
                    "search": search,
                    "kind": "command",
                    "command": command,
                    "description": description,
                })
        if text.startswith(":") or text.startswith("!"):
            for item in self.verx_api.get_command_suggestions(text):
                command_text = str(item.get("command") or "").strip()
                if not command_text:
                    continue
                usage = str(item.get("usage") or "").strip()
                description = str(item.get("description") or "").strip()
                aliases = list(item.get("aliases", []))
                schema_text = self.verx_api.format_command_schema(item.get("arg_schema", [])) if hasattr(self.verx_api, "format_command_schema") else ""
                meta = []
                if usage:
                    meta.append(usage)
                if schema_text:
                    meta.append("args: " + schema_text)
                if aliases:
                    meta.append("alias: " + ", ".join(aliases))
                items.insert(0, {
                    "label": f"拡張コマンド: {command_text}",
                    "search": " ".join([command_text, usage, description, " ".join(aliases)]).lower(),
                    "kind": "command",
                    "command": command_text,
                    "description": " / ".join([x for x in [description] + meta if x]).strip(),
                })
        if text.startswith(":") or text.startswith("!"):
            items.insert(0, {
                "label": f"実行: {text}",
                "search": text.lower(),
                "kind": "command",
                "command": text,
                "description": "URL コマンドとしてそのまま実行します。",
            })
        elif text:
            qurl = self._resolve_navigation_input(text)
            if qurl and qurl.isValid() and qurl.toString().strip():
                target = qurl.toString()
                items.insert(0, {
                    "label": f"開く: {target}",
                    "search": f"{text.lower()} {target.lower()}",
                    "kind": "navigate",
                    "url": target,
                    "description": "現在の入力を URL または検索クエリとして開きます。",
                })
        return items

    def execute_palette_item(self, payload):
        kind = payload.get("kind")
        if kind == "url":
            self.add_new_tab(QUrl(str(payload.get("url", ""))))
            return
        if kind == "navigate":
            qurl = self._resolve_navigation_input(str(payload.get("url", "")))
            if qurl and qurl.isValid():
                self.add_new_tab(qurl)
            return
        if kind == "command":
            command = str(payload.get("command", "")).strip()
            if command:
                self.execute_url_command(command if command.startswith((":","!")) else ":" + command)
            return
        if kind == "workspace":
            name = str(payload.get("workspace", "")).strip()
            if name:
                self.open_workspace(name, append=False)
            return
        if kind == "reading":
            self.add_new_tab(QUrl(str(payload.get("url", ""))))
            return
        action = payload.get("action")
        if action == "open_home":
            self.open_verx_home()
        elif action == "open_help":
            self.open_verx_help()
        elif action == "open_settings":
            self.open_settings_dialog()
        elif action == "open_history":
            self.show_history_dialog()
        elif action == "open_bookmarks_manage":
            self.show_bookmark_manager_dialog()
        elif action == "open_workspaces":
            self.show_workspace_manager_dialog()
        elif action == "open_site_rule_center":
            self.open_site_rule_panel()
        elif action == "open_reading_list":
            self.show_reading_list_dialog()
        elif action == "add_reading":
            self.add_current_to_reading_list()
        elif action == "customize_home":
            self.customize_verx_home()
        elif action == "url_help":
            self.show_url_command_help()
        elif action == "open_benchmark":
            self.open_benchmark_dialog()
        elif action == "open_stock_tool":
            self.open_stock_quotes_tool()
        elif action == "bulk_url_open":
            self.open_bulk_url_dialog()
        elif action == "tab_health_report":
            self.show_tab_health_report()
        elif action == "read_time_insight":
            self.analyze_current_page_read_time()
        elif action == "duplicate_tab":
            self.duplicate_current_tab()
        elif action == "open_random_bookmark":
            self.open_random_bookmark()
        elif action == "close_tabs_right":
            self.close_tabs_to_right(self.tabs.currentIndex())
        elif action == "cleanup_tabs":
            self.cleanup_duplicate_tabs()
        elif action == "tab_roulette":
            self.tab_roulette()
        elif action == "focus_mode":
            self.enter_focus_mode()
        elif action == "session_report":
            self.show_session_insight_report()

    def open_command_palette(self):
        if not self.require_tool_feature('command_palette_tools', "コマンドパレット"):
            return
        dialog = CommandPaletteDialog(self, self)
        dialog.set_items(self.build_command_palette_items())
        dialog.exec()

    def add_current_to_reading_list(self):
        if not self.require_tool_feature('reading_list_tools', "リーディングリスト"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        url = browser.url().toString()
        if not url or url == "about:blank":
            return
        title = browser.page().title() or self.tabs.tabText(self.tabs.currentIndex()) or "Untitled"
        for item in self.reading_list:
            if str(item.get("url", "")) == url:
                self.status_bar.showMessage("既にリーディングリストに追加済みです", 2200)
                return
        self.reading_list.append({
            "url": url,
            "title": title,
            "added_at": datetime.now().isoformat(),
            "is_read": False,
            "priority": 0,
        })
        self.save_reading_list()
        self.status_bar.showMessage("リーディングリストに追加しました", 2200)

    def duplicate_current_tab(self):
        if not self.require_tool_feature('duplicate_tab_tools', "タブ複製機能"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = browser.page().title() or self.tabs.tabText(self.tabs.currentIndex()) or "複製"
        self.add_new_tab(browser.url(), title)

    def open_random_bookmark(self):
        if not self.require_tool_feature('tab_automation_tools', "タブ自動化機能"):
            return
        if not self.bookmarks:
            self.status_bar.showMessage("ブックマークがありません", 2200)
            return
        selected = random.choice(self.bookmarks)
        url = str(selected.get("url", "")).strip()
        if not url:
            self.status_bar.showMessage("有効なブックマークURLがありません", 2200)
            return
        self.add_new_tab(QUrl(url), str(selected.get("title", "Bookmark")))

    def cleanup_duplicate_tabs(self):
        if not self.require_tool_feature('tab_automation_tools', "タブ自動化機能"):
            return
        if self.tabs.count() < 2:
            self.status_bar.showMessage("整理対象のタブがありません", 2200)
            return
        seen = set()
        targets = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser or browser.is_private or i in self.pinned_tabs:
                continue
            url = browser.url().toString().strip()
            if not url or url == "about:blank":
                continue
            key = url.lower()
            if key in seen:
                targets.append(i)
            else:
                seen.add(key)
        for i in reversed(targets):
            self.close_current_tab(i)
        self.status_bar.showMessage(f"重複タブを{len(targets)}個整理しました", 2600)

    def tab_roulette(self):
        if not self.require_tool_feature('tab_automation_tools', "タブ自動化機能"):
            return
        candidates = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser:
                continue
            url = browser.url().toString().strip()
            if not url or url == "about:blank":
                continue
            candidates.append(i)
        if not candidates:
            self.status_bar.showMessage("移動できるタブがありません", 2200)
            return
        target = random.choice(candidates)
        self.tabs.setCurrentIndex(target)
        self.status_bar.showMessage(f"タブルーレット: タブ {target + 1} へ移動", 2200)

    def enter_focus_mode(self):
        if not self.require_tool_feature('tab_automation_tools', "タブ自動化機能"):
            return
        current = self.tabs.currentIndex()
        if current < 0:
            return
        closed = 0
        for i in range(self.tabs.count() - 1, -1, -1):
            if i == current:
                continue
            if i in self.pinned_tabs:
                continue
            browser = self.tabs.widget(i)
            if not browser or browser.is_private:
                continue
            self.close_current_tab(i)
            closed += 1
        self.status_bar.showMessage(f"フォーカスモード: {closed} タブを閉じました", 2600)

    def build_session_insight_report(self):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        open_tabs = self.tabs.count()
        private_tabs = 0
        regular_domains = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser:
                continue
            if browser.is_private:
                private_tabs += 1
                continue
            host = (browser.url().host() or "").lower()
            if host:
                regular_domains.append(host)
        bookmark_domains = [(QUrl(str(b.get("url", ""))).host() or "").lower() for b in self.bookmarks]
        history_domains = [(QUrl(str(h.get("url", ""))).host() or "").lower() for h in self.history[-300:]]
        counter = Counter(x for x in (regular_domains + bookmark_domains + history_domains) if x)
        top_domains = counter.most_common(8)
        lines = [
            f"VERX Session Insight - {now}",
            f"Open Tabs: {open_tabs}",
            f"Private Tabs: {private_tabs}",
            f"Bookmarks: {len(self.bookmarks)}",
            f"History Items: {len(self.history)}",
            f"Workspaces: {len(self.workspaces)}",
            f"Reading List: {len(self.reading_list)}",
            "",
            "Top Domains:",
        ]
        if top_domains:
            lines.extend([f"- {domain}: {count}" for domain, count in top_domains])
        else:
            lines.append("- (none)")
        return "\n".join(lines)

    def show_session_insight_report(self):
        if not self.require_tool_feature('session_insight_tools', "セッション分析"):
            return
        report = self.build_session_insight_report()
        QApplication.clipboard().setText(report)
        QMessageBox.information(self, "セッション分析レポート", report)
        self.status_bar.showMessage("セッション分析レポートをクリップボードへコピーしました", 2600)

    def open_bulk_url_dialog(self):
        if not self.require_tool_feature('bulk_url_tools', "バルクURLオープナー"):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("バルクURLオープナー")
        dialog.resize(720, 520)
        layout = QVBoxLayout(dialog)
        info = QLabel("1行に1URLを入力してください。空行・#コメント行は無視されます。")
        info.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(info)
        editor = QTextEdit()
        editor.setPlaceholderText("https://example.com\nhttps://github.com\nhttps://doc.qt.io")
        layout.addWidget(editor)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dialog.accept)
        btns.rejected.connect(dialog.reject)
        layout.addWidget(btns)
        if not dialog.exec():
            return
        opened = 0
        skipped_invalid = 0
        skipped_duplicate = 0
        seen = set()
        max_open = 80
        for line in editor.toPlainText().splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            qurl = QUrl.fromUserInput(raw)
            if not qurl.isValid() or not qurl.toString().strip():
                skipped_invalid += 1
                continue
            key = qurl.toString().strip().lower()
            if key in seen:
                skipped_duplicate += 1
                continue
            seen.add(key)
            if opened >= max_open:
                skipped_invalid += 1
                continue
            self.add_new_tab(qurl, "Bulk")
            opened += 1
        self.status_bar.showMessage(
            f"バルクオープン: {opened} 件 / 重複スキップ {skipped_duplicate} / 不正・上限スキップ {skipped_invalid}",
            3600
        )

    def show_tab_health_report(self):
        if not self.require_tool_feature('tab_health_tools', "タブ健全性レポート"):
            return
        rows = []
        domain_counter = Counter()
        url_seen = {}
        duplicate_indices = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser:
                continue
            url = browser.url().toString().strip()
            if not url or url == "about:blank":
                continue
            host = (browser.url().host() or "").lower()
            domain_counter[host] += 1
            dup = ""
            key = url.lower()
            if key in url_seen:
                dup = f"重複(#{url_seen[key] + 1})"
                duplicate_indices.append(i)
            else:
                url_seen[key] = i
            security = "HTTPS" if browser.url().scheme() == "https" else "HTTP"
            title = self.tabs.tabText(i)
            rows.append((i + 1, title, host or "-", security, dup, url))

        dialog = QDialog(self)
        dialog.setWindowTitle("タブ健全性レポート")
        dialog.resize(940, 620)
        layout = QVBoxLayout(dialog)
        summary = [
            f"総タブ: {self.tabs.count()}",
            f"重複URL: {max(0, len(rows) - len(url_seen))}",
            f"HTTP(非TLS): {sum(1 for r in rows if r[3] == 'HTTP')}",
            f"ユニークドメイン: {len(domain_counter)}",
        ]
        summary_label = QLabel(" / ".join(summary))
        summary_label.setStyleSheet("font-weight:bold;")
        layout.addWidget(summary_label)
        table = QTableWidget()
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(["#", "タブ名", "ドメイン", "接続", "重複", "URL"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                table.setItem(r, c, QTableWidgetItem(str(value)))
        layout.addWidget(table)
        copy_btn = QPushButton("サマリーをコピー")
        copy_btn.setObjectName("secondary_btn")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(summary)))
        layout.addWidget(copy_btn)
        fix_btn = QPushButton("重複タブを自動整理")
        fix_btn.setObjectName("secondary_btn")
        fix_btn.setEnabled(bool(duplicate_indices))
        def _fix_duplicates():
            if not duplicate_indices:
                return
            for idx in sorted(set(duplicate_indices), reverse=True):
                if 0 <= idx < self.tabs.count():
                    self.close_current_tab(idx)
            self.status_bar.showMessage(f"重複タブを{len(set(duplicate_indices))}件整理しました", 2600)
            dialog.accept()
        fix_btn.clicked.connect(_fix_duplicates)
        layout.addWidget(fix_btn)
        dialog.exec()

    def analyze_current_page_read_time(self):
        if not self.require_tool_feature('reading_insight_tools', "読了時間インサイト"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        browser.page().toPlainText(self._on_page_text_for_read_time)

    def _on_page_text_for_read_time(self, text):
        content = (text or "").strip()
        if not content:
            QMessageBox.information(self, "読了時間インサイト", "本文テキストを取得できませんでした。")
            return
        en_words = len(re.findall(r"[A-Za-z0-9_]+", content))
        ja_chars = len(re.findall(r"[ぁ-んァ-ン一-龯]", content))
        total_chars = len(content)
        minutes = max(1.0, (en_words / 220.0) + (ja_chars / 500.0))
        quick = max(1.0, minutes * 0.75)
        careful = max(1.0, minutes * 1.4)
        msg = (
            "読了時間インサイト\n\n"
            f"推定読了(標準): {minutes:.1f} 分\n"
            f"推定読了(速読): {quick:.1f} 分\n"
            f"推定読了(精読): {careful:.1f} 分\n"
            f"英数字トークン: {en_words}\n"
            f"日本語文字: {ja_chars}\n"
            f"総文字数: {total_chars}"
        )
        QApplication.clipboard().setText(msg)
        QMessageBox.information(self, "読了時間インサイト", msg)
        self.status_bar.showMessage("読了時間インサイトをクリップボードへコピーしました", 2600)

    def show_reading_list_dialog(self):
        if not self.require_tool_feature('reading_list_tools', "リーディングリスト"):
            return
        dialog = ReadingListDialog(self, self)
        dialog.exec()

    def show_sleeping_tabs_dialog(self):
        dialog = SleepingTabsDialog(self, self)
        dialog.exec()

    def open_benchmark_dialog(self):
        if not self.require_tool_feature('benchmark_tools', "ベンチマーク機能"):
            return
        dialog = BenchmarkDialog(self)
        dialog.exec()

    def _sanitize_stock_favorites(self, favorites):
        if not isinstance(favorites, list):
            return DEFAULT_STOCK_SYMBOLS[:6]
        normalized = []
        seen = set()
        for raw in favorites:
            symbol = self._normalize_stock_symbol(raw)
            if not symbol:
                continue
            key = symbol.upper()
            if key in seen:
                continue
            seen.add(key)
            normalized.append(symbol)
            if len(normalized) >= 30:
                break
        return normalized

    def _normalize_stock_symbol(self, symbol):
        s = str(symbol or "").strip().upper().replace(" ", "")
        s = s.replace("。", ".")
        if not s:
            return ""
        if not re.fullmatch(r"[A-Z0-9\.\-_=]{1,20}", s):
            return ""
        return s

    def _fetch_stock_quotes(self, symbols):
        clean = []
        seen = set()
        for raw in symbols or []:
            s = self._normalize_stock_symbol(raw)
            if not s:
                continue
            if s in seen:
                continue
            seen.add(s)
            clean.append(s)
        if not clean:
            return {}
        query = ",".join(clean[:30])
        endpoints = [
            f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={quote(query)}",
            f"https://query2.finance.yahoo.com/v7/finance/quote?symbols={quote(query)}",
        ]
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
            "Referer": "https://finance.yahoo.com/",
        }
        last_error = ""
        for url in endpoints:
            req = Request(url, headers=headers)
            try:
                with urlopen(req, timeout=10) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
            except Exception as e:
                last_error = str(e)
                continue

            results = payload.get("quoteResponse", {}).get("result", [])
            if not isinstance(results, list):
                last_error = "invalid response format"
                continue

            out = {}
            for item in results:
                if not isinstance(item, dict):
                    continue
                symbol = self._normalize_stock_symbol(item.get("symbol", ""))
                if not symbol:
                    continue
                out[symbol] = item
            if out:
                self._last_stock_fetch_error = ""
                return out

            quote_error = payload.get("quoteResponse", {}).get("error")
            if quote_error:
                last_error = str(quote_error)

        self._last_stock_fetch_error = last_error or "no quote data"
        return {}

    def open_stock_quotes_tool(self, prefill_symbol=""):
        if not self.require_tool_feature('stock_tools', "株価表示ツール"):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("株価表示ツール")
        dialog.resize(860, 540)
        layout = QVBoxLayout(dialog)

        info = QLabel("銘柄コードを入力して検索。例: AAPL, NVDA, TSLA, 7203.T")
        info.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(info)

        top = QHBoxLayout()
        input_edit = QLineEdit()
        input_edit.setPlaceholderText("銘柄コード (複数はカンマ区切り) 例: AAPL,MSFT,7203.T")
        if prefill_symbol:
            input_edit.setText(str(prefill_symbol).strip())
        top.addWidget(input_edit, 1)
        search_btn = QPushButton("検索")
        refresh_btn = QPushButton("お気に入り更新")
        add_fav_btn = QPushButton("お気に入り追加")
        del_fav_btn = QPushButton("お気に入り削除")
        top.addWidget(search_btn)
        top.addWidget(refresh_btn)
        top.addWidget(add_fav_btn)
        top.addWidget(del_fav_btn)
        layout.addLayout(top)

        body = QHBoxLayout()
        favorites_list = QListWidget()
        favorites_list.setMaximumWidth(210)
        body.addWidget(favorites_list)

        table = QTableWidget()
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(["コード", "銘柄名", "現在値", "前日比", "市場", "時刻"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        body.addWidget(table, 1)
        layout.addLayout(body, 1)

        status = QLabel("")
        status.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(status)

        close_btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_btns.rejected.connect(dialog.reject)
        close_btns.accepted.connect(dialog.accept)
        layout.addWidget(close_btns)

        def parse_symbols(text):
            return [self._normalize_stock_symbol(token) for token in re.split(r"[,\s]+", str(text or "").strip()) if self._normalize_stock_symbol(token)]

        def refresh_favorites_widget():
            favorites_list.clear()
            for symbol in self.stock_favorites:
                favorites_list.addItem(symbol)

        def render_quotes(symbols):
            if not symbols:
                table.setRowCount(0)
                status.setText("表示する銘柄がありません。")
                return
            quotes = self._fetch_stock_quotes(symbols)
            table.setRowCount(0)
            for symbol in symbols:
                quote_item = quotes.get(symbol, {})
                row = table.rowCount()
                table.insertRow(row)
                name = str(
                    quote_item.get("shortName")
                    or quote_item.get("longName")
                    or quote_item.get("displayName")
                    or "-"
                )
                price = quote_item.get("regularMarketPrice")
                change = quote_item.get("regularMarketChange")
                change_pct = quote_item.get("regularMarketChangePercent")
                market_state = str(quote_item.get("marketState") or quote_item.get("regularMarketState") or "-")
                market_time = quote_item.get("regularMarketTime")
                if isinstance(market_time, (int, float)) and market_time > 0:
                    t = datetime.fromtimestamp(market_time).strftime("%H:%M:%S")
                else:
                    t = "-"
                if isinstance(price, (int, float)):
                    price_text = f"{price:,.2f}"
                else:
                    price_text = "-"
                if isinstance(change, (int, float)) and isinstance(change_pct, (int, float)):
                    sign = "+" if change > 0 else ""
                    change_text = f"{sign}{change:,.2f} ({sign}{change_pct:.2f}%)"
                else:
                    change_text = "-"
                table.setItem(row, 0, QTableWidgetItem(symbol))
                table.setItem(row, 1, QTableWidgetItem(name))
                table.setItem(row, 2, QTableWidgetItem(price_text))
                table.setItem(row, 3, QTableWidgetItem(change_text))
                table.setItem(row, 4, QTableWidgetItem(market_state))
                table.setItem(row, 5, QTableWidgetItem(t))
            ok_count = sum(1 for s in symbols if s in quotes)
            if ok_count == 0:
                err = str(getattr(self, "_last_stock_fetch_error", "") or "").strip()
                if err:
                    status.setText(f"株価取得に失敗しました: {err}")
                else:
                    status.setText("株価取得に失敗しました。時間を置いて再試行してください。")
            else:
                status.setText(f"{ok_count}/{len(symbols)} 件の株価を表示しました。")

        def do_search():
            symbols = parse_symbols(input_edit.text())
            if not symbols:
                status.setText("銘柄コードを入力してください。")
                return
            render_quotes(symbols)

        def do_refresh_favorites():
            render_quotes(self.stock_favorites[:12])

        def do_add_favorite():
            symbols = parse_symbols(input_edit.text())
            if not symbols:
                status.setText("追加する銘柄コードを入力してください。")
                return
            changed = False
            current = self._sanitize_stock_favorites(self.stock_favorites)
            for s in symbols:
                if s not in current:
                    current.append(s)
                    changed = True
            self.stock_favorites = self._sanitize_stock_favorites(current)
            if changed:
                self.save_settings()
            refresh_favorites_widget()
            status.setText("お気に入りを更新しました。")

        def do_remove_favorite():
            item = favorites_list.currentItem()
            if not item:
                status.setText("削除するお気に入りを選択してください。")
                return
            symbol = self._normalize_stock_symbol(item.text())
            self.stock_favorites = [s for s in self.stock_favorites if s != symbol]
            self.stock_favorites = self._sanitize_stock_favorites(self.stock_favorites)
            self.save_settings()
            refresh_favorites_widget()
            status.setText(f"{symbol} をお気に入りから削除しました。")

        search_btn.clicked.connect(do_search)
        refresh_btn.clicked.connect(do_refresh_favorites)
        add_fav_btn.clicked.connect(do_add_favorite)
        del_fav_btn.clicked.connect(do_remove_favorite)
        input_edit.returnPressed.connect(do_search)
        favorites_list.itemDoubleClicked.connect(lambda item: render_quotes([self._normalize_stock_symbol(item.text())]))

        refresh_favorites_widget()
        if prefill_symbol:
            do_search()
        else:
            do_refresh_favorites()
        dialog.exec()

    def configure_download_auto_sort(self):
        if not self.require_tool_feature('download_sort_tools', "ダウンロード自動仕分け"):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("ダウンロード自動仕分け")
        dialog.resize(600, 520)
        layout = QVBoxLayout(dialog)
        enabled_cb = QCheckBox("拡張子に応じて自動仕分けを有効化")
        enabled_cb.setChecked(bool(self.download_auto_sort_enabled))
        layout.addWidget(enabled_cb)
        editor = QTextEdit()
        editor.setPlaceholderText("形式: フォルダ=.拡張子,.拡張子\n例: images=.png,.jpg,.jpeg")
        lines = []
        for folder, exts in self.download_auto_sort_rules.items():
            lines.append(f"{folder}=" + ",".join(exts))
        editor.setPlainText("\n".join(lines))
        layout.addWidget(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not dialog.exec():
            return
        self.download_auto_sort_enabled = enabled_cb.isChecked()
        parsed = {}
        for line in editor.toPlainText().splitlines():
            line = line.strip()
            if not line or "=" not in line:
                continue
            folder, right = line.split("=", 1)
            folder = folder.strip()
            ext_list = []
            for raw in right.split(","):
                ex = raw.strip().lower()
                if not ex:
                    continue
                if not ex.startswith("."):
                    ex = "." + ex
                ext_list.append(ex)
            if folder and ext_list:
                parsed[folder] = ext_list
        if parsed:
            self.download_auto_sort_rules = parsed
        self.save_settings()
        self.status_bar.showMessage("ダウンロード自動仕分け設定を保存しました", 2500)

    def add_bookmark(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = browser.page().title() or "Untitled"
        url = browser.url().toString()
        if any(str(b.get('url', '')) == url for b in self.bookmarks):
            QMessageBox.information(self, "ブックマーク済み", "このページは既にブックマークされています。")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("ブックマーク追加")
        dialog.resize(420, 180)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()

        title_edit = QLineEdit(title)
        location_combo = QComboBox()
        location_combo.addItem("ブックマークバー", "bar")
        location_combo.addItem("ブックマーク一覧", "menu")
        form.addRow("タイトル:", title_edit)
        form.addRow("保存先:", location_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not dialog.exec():
            return

        saved_title = title_edit.text().strip() or title
        location = str(location_combo.currentData() or "menu")
        self.bookmarks.append({'title': saved_title, 'url': url, 'location': location})
        self.save_bookmarks()
        self.refresh_bookmark_bar()
        target = "ブックマークバー" if location == "bar" else "ブックマーク一覧"
        self.status_bar.showMessage(f"ブックマーク追加: {saved_title} ({target})", 2200)

    def delete_bookmark(self, bookmark):
        url_to_delete = bookmark.get('url')
        if not url_to_delete:
            return
        self.bookmarks = [b for b in self.bookmarks if b.get('url') != url_to_delete]
        self.save_bookmarks()
        self.refresh_bookmark_bar()

    def _history_url_key(self, raw_url):
        qurl = QUrl.fromUserInput(str(raw_url or "").strip())
        if not qurl.isValid() or not qurl.toString().strip():
            return ""
        key_url = QUrl(qurl)
        key_url.setFragment("")
        key_url.setUserName("")
        key_url.setPassword("")
        return key_url.toString().strip().lower()

    def add_history_entry(self, page_data):
        url = page_data["url"]
        title = page_data["title"]
        if not title or url == "about:blank" or str(url).startswith("verx://sleep"):
            return
        key = self._history_url_key(url)
        if not key:
            return
        recent_keys = [self._history_url_key(h.get('url', "")) for h in self.history[-20:]] if self.history else []
        if key in recent_keys:
            return
        timestamp = datetime.now().isoformat()
        self.history.append({"title": title, "url": url, "timestamp": timestamp})
        if len(self.history) > MAX_HISTORY_ENTRIES:
            self.history = self.history[-MAX_HISTORY_ENTRIES:]
        self.save_history()

    def clear_history(self):
        reply = QMessageBox.question(
            self, '履歴削除',
            '閲覧履歴をすべて削除しますか？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.history = []
            self.save_history()

    def dedupe_history_entries(self):
        if not self.history:
            return 0
        seen = set()
        deduped_reversed = []
        removed = 0
        for entry in reversed(self.history):
            if not isinstance(entry, dict):
                removed += 1
                continue
            key = self._history_url_key(entry.get("url", ""))
            if key and key in seen:
                removed += 1
                continue
            if key:
                seen.add(key)
            deduped_reversed.append(entry)
        deduped = list(reversed(deduped_reversed))
        if removed > 0:
            self.history = deduped
            self.save_history()
        return removed

    def clear_history_for_domain(self, domain_text):
        target = str(domain_text or "").strip().lower()
        if target.startswith("www."):
            target = target[4:]
        if target in ("current", "this", "here"):
            browser = self.tabs.currentWidget()
            if browser:
                current_host = (browser.url().host() or "").strip().lower()
                if current_host.startswith("www."):
                    current_host = current_host[4:]
                target = current_host
        if not target:
            return 0, ""
        kept = []
        removed = 0
        for entry in self.history:
            if not isinstance(entry, dict):
                continue
            url = str(entry.get("url", "")).strip()
            host = (QUrl.fromUserInput(url).host() or "").strip().lower()
            if host.startswith("www."):
                host = host[4:]
            matched = bool(host) and (host == target or host.endswith("." + target))
            if matched:
                removed += 1
            else:
                kept.append(entry)
        if removed > 0:
            self.history = kept
            self.save_history()
        return removed, target

    def translate_page(self):
        if not self.require_tool_feature('translate', "翻訳機能"):
            return
        browser = self.tabs.currentWidget()
        if browser:
            current_url = browser.url().toString()
            translate_url = f"https://translate.google.com/translate?sl=auto&tl=ja&u={current_url}"
            self.add_new_tab(QUrl(translate_url), "翻訳中...")

    def _safe_filename(self, text):
        if not text:
            return "page"
        forbidden = '<>:"/\\|?*'
        out = ''.join('_' if c in forbidden else c for c in text)
        out = out.strip().strip('.')
        return out[:120] if out else "page"

    def get_open_regular_tab_urls(self):
        urls = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser or browser.is_private:
                continue
            url = self._tab_state_snapshot(browser, i).get("url", "")
            if url and url != "about:blank":
                urls.append(url)
        return urls

    def _normalize_tab_group_name(self, value):
        name = str(value or "").replace("\r", " ").replace("\n", " ").strip()
        if not name:
            return ""
        return name[:24]

    def _normalize_tab_group_color(self, value):
        color = _normalize_hex_color(value)
        if not color:
            return "#6ea8ff"
        return color

    def _workspace_entry_url_list(self, entries):
        urls = []
        if not isinstance(entries, list):
            return urls
        for entry in entries:
            if isinstance(entry, str):
                u = entry.strip()
            elif isinstance(entry, dict):
                u = str(entry.get("url", "")).strip()
            else:
                continue
            if u:
                urls.append(u)
        return urls

    def _workspace_entry_items(self, entries):
        items = []
        if not isinstance(entries, list):
            return items
        for entry in entries:
            if isinstance(entry, str):
                u = entry.strip()
                if u:
                    items.append({"url": u})
                continue
            if not isinstance(entry, dict):
                continue
            u = str(entry.get("url", "")).strip()
            if not u:
                continue
            item = {"url": u}
            title = str(entry.get("title", "")).replace("\r", " ").replace("\n", " ").strip()
            if title:
                item["title"] = title[:120]
            if bool(entry.get("pinned", False)):
                item["pinned"] = True
            group = self._normalize_tab_group_name(entry.get("group", ""))
            if group:
                item["group"] = group
                color = self._normalize_tab_group_color(entry.get("group_color", ""))
                if color:
                    item["group_color"] = color
            items.append(item)
        return items

    def _workspace_tabs(self, name_or_record):
        if isinstance(name_or_record, str):
            record = self.workspaces.get(name_or_record, [])
        else:
            record = name_or_record
        if isinstance(record, dict):
            return self._workspace_entry_items(record.get("tabs", []))
        return self._workspace_entry_items(record)

    def _workspace_meta(self, name_or_record):
        if isinstance(name_or_record, str):
            record = self.workspaces.get(name_or_record, {})
        else:
            record = name_or_record
        if isinstance(record, dict):
            meta = record.get("meta", {})
            return dict(meta) if isinstance(meta, dict) else {}
        return {}

    def _workspace_signature(self, entries):
        keys = []
        for entry in self._workspace_entry_items(entries):
            url = self._history_url_key(entry.get("url", ""))
            if url:
                keys.append(url)
        return hashlib.sha256("|".join(sorted(keys)).encode("utf-8")).hexdigest()[:16] if keys else ""

    def _workspace_host_terms(self, entries):
        hosts = []
        for entry in self._workspace_entry_items(entries):
            host = self._normalize_host_key(entry.get("url", ""))
            if not host:
                continue
            root = host.split(".")
            if len(root) >= 2:
                host = root[-2]
            hosts.append(host)
        return hosts

    def _workspace_keyword_terms(self, entries):
        stop = {
            "www", "com", "net", "org", "jp", "co", "docs", "home", "index", "github", "google",
            "search", "watch", "the", "and", "for", "with", "from", "your", "this",
        }
        terms = []
        for entry in self._workspace_entry_items(entries):
            title = str(entry.get("title", "")).lower()
            for raw in re.findall(r"[a-z0-9]{3,}", title):
                if raw in stop:
                    continue
                terms.append(raw)
        return terms

    def _workspace_top_labels(self, values, limit=3):
        if not values:
            return []
        counter = Counter(v for v in values if v)
        ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        return [name for name, _count in ordered[:limit]]

    def _suggest_workspace_name(self, entries):
        items = self._workspace_entry_items(entries)
        if not items:
            return "workspace"
        hosts = self._workspace_top_labels(self._workspace_host_terms(items), limit=2)
        keywords = self._workspace_top_labels(self._workspace_keyword_terms(items), limit=2)
        parts = hosts + [term for term in keywords if term not in hosts]
        if not parts:
            parts = ["workspace"]
        base = "-".join(parts[:3])
        if len(items) > 4:
            base += f"-{len(items)}tabs"
        return sanitize_profile_name(base).replace("-", "_")

    def _build_workspace_summary(self, entries):
        items = self._workspace_entry_items(entries)
        hosts = self._workspace_top_labels(self._workspace_host_terms(items), limit=3)
        groups = sorted({self._normalize_tab_group_name(item.get("group", "")) for item in items if item.get("group")})
        parts = []
        if hosts:
            parts.append(" / ".join(hosts))
        if groups:
            parts.append("groups:" + ",".join(groups[:3]))
        if not parts:
            parts.append("tabs:" + str(len(items)))
        return " | ".join(parts)[:140]

    def _normalize_workspace_record(self, name, payload):
        tabs = []
        meta = {}
        if isinstance(payload, dict):
            tabs = self._workspace_entry_items(payload.get("tabs", []))
            raw_meta = payload.get("meta", {})
            if isinstance(raw_meta, dict):
                meta = dict(raw_meta)
        else:
            tabs = self._workspace_entry_items(payload)
        if not tabs:
            return {"tabs": [], "meta": {}}
        summary = self._build_workspace_summary(tabs)
        meta["tab_count"] = len(tabs)
        meta["summary"] = str(meta.get("summary", "")).strip() or summary
        meta["signature"] = self._workspace_signature(tabs)
        meta["suggested_name"] = self._suggest_workspace_name(tabs)
        meta["updated_at"] = str(meta.get("updated_at", "")).strip() or datetime.now().isoformat()
        try:
            meta["open_count"] = max(0, int(meta.get("open_count", 0) or 0))
        except Exception:
            meta["open_count"] = 0
        meta["last_opened_at"] = str(meta.get("last_opened_at", "")).strip()
        return {"tabs": tabs, "meta": meta}

    def _workspace_tooltip(self, name):
        tabs = self._workspace_tabs(name)
        meta = self._workspace_meta(name)
        urls = self._workspace_entry_url_list(tabs)
        lines = [f"名前: {name}", f"タブ数: {len(tabs)}"]
        summary = str(meta.get("summary", "")).strip()
        if summary:
            lines.append(f"概要: {summary}")
        updated_at = str(meta.get("updated_at", "")).strip()
        if updated_at:
            lines.append(f"更新: {updated_at}")
        last_opened_at = str(meta.get("last_opened_at", "")).strip()
        if last_opened_at:
            lines.append(f"最近開いた日時: {last_opened_at}")
        open_count = int(meta.get("open_count", 0) or 0)
        if open_count:
            lines.append(f"開いた回数: {open_count}")
        if urls:
            lines.append("")
            lines.extend(urls[:8])
        return "\n".join(lines)

    def _recent_workspace_names(self, limit=5):
        rows = []
        for name, record in self.workspaces.items():
            if not isinstance(record, dict):
                continue
            meta = record.get("meta", {}) if isinstance(record.get("meta", {}), dict) else {}
            stamp = str(meta.get("last_opened_at", "")).strip() or str(meta.get("updated_at", "")).strip()
            rows.append((stamp, name))
        rows.sort(key=lambda item: (item[0], item[1].lower()), reverse=True)
        return [name for _, name in rows[:max(1, int(limit or 1))] if name]

    def _tab_group_for_index(self, index):
        return self._normalize_tab_group_name(self.tab_group_assignments.get(int(index), ""))

    def _refresh_tab_caption(self, index, base_title=None):
        if index < 0 or index >= self.tabs.count():
            return
        browser = self.tabs.widget(index)
        if not browser:
            return
        if base_title is None:
            base_title = browser.property("verx_base_title")
        text = str(base_title or "").strip()
        if not text:
            text = "Untitled"
        browser.setProperty("verx_base_title", text)
        pieces = []
        if self._is_tab_sleeping(browser):
            pieces.append("💤")
        if index in self.pinned_tabs:
            pieces.append("📌")
        group = self._tab_group_for_index(index)
        if group and not getattr(browser, "is_private", False):
            pieces.append(f"[{group}]")
        rendered = text
        if pieces:
            rendered = f"{' '.join(pieces)} {text}"
        self.tabs.setTabText(index, rendered)
        if getattr(browser, "is_private", False):
            self.tabs.tabBar().setTabTextColor(index, QColor("#ff9f0a"))
            return
        if group:
            color = self._normalize_tab_group_color(self.tab_groups.get(group, {}).get("color", "#6ea8ff"))
            self.tabs.tabBar().setTabTextColor(index, QColor(color))
        else:
            default_color = QApplication.palette().color(QPalette.ColorRole.WindowText)
            self.tabs.tabBar().setTabTextColor(index, default_color)

    def _set_tab_group_for_index(self, index, group_name, color=None):
        if index < 0 or index >= self.tabs.count():
            return False
        browser = self.tabs.widget(index)
        if not browser or getattr(browser, "is_private", False):
            return False
        group = self._normalize_tab_group_name(group_name)
        if not group:
            return False
        resolved_color = self._normalize_tab_group_color(color or self.tab_groups.get(group, {}).get("color", "#6ea8ff"))
        self.tab_groups[group] = {"color": resolved_color}
        self.tab_group_assignments[int(index)] = group
        for idx, assigned in self.tab_group_assignments.items():
            if assigned == group:
                self._refresh_tab_caption(int(idx))
        return True

    def _clear_tab_group_for_index(self, index):
        idx = int(index)
        if idx in self.tab_group_assignments:
            self.tab_group_assignments.pop(idx, None)
            self._refresh_tab_caption(idx)
            return True
        return False

    def _cleanup_unused_tab_groups(self):
        used = {g for g in self.tab_group_assignments.values() if g}
        for name in list(self.tab_groups.keys()):
            if name not in used:
                self.tab_groups.pop(name, None)

    def _toggle_tab_group_collapsed(self, group_name):
        """タブグループの折りたたみ状態を切り替える"""
        group = self._normalize_tab_group_name(group_name)
        if not group:
            return False

        if group in self.tab_group_collapsed:
            self.tab_group_collapsed[group] = not self.tab_group_collapsed[group]
        else:
            self.tab_group_collapsed[group] = True

        # 折りたたみ状態に応じてタブの表示を更新
        self._update_tab_group_visibility()
        return True

    def _is_tab_group_collapsed(self, group_name):
        """タブグループが折りたたまれているか確認"""
        group = self._normalize_tab_group_name(group_name)
        return self.tab_group_collapsed.get(group, False)

    def _update_tab_group_visibility(self):
        """折りたたまれたグループのタブを非表示にする"""
        for i in range(self.tabs.count()):
            group = self._tab_group_for_index(i)
            if group and self._is_tab_group_collapsed(group):
                # 折りたたまれたグループのタブを非表示にする
                # 実際にはタブを削除するのではなく、表示を制御する
                self.tabs.setTabVisible(i, False)
            else:
                self.tabs.setTabVisible(i, True)

    def _expand_tab_group(self, group_name):
        """タブグループを展開する"""
        group = self._normalize_tab_group_name(group_name)
        if group in self.tab_group_collapsed:
            self.tab_group_collapsed[group] = False
        self._update_tab_group_visibility()

    def _collapse_tab_group(self, group_name):
        """タブグループを折りたたむ"""
        group = self._normalize_tab_group_name(group_name)
        self.tab_group_collapsed[group] = True
        self._update_tab_group_visibility()

    def _get_tab_group_tabs(self, group_name):
        """指定されたグループに属するタブのインデックスを取得"""
        group = self._normalize_tab_group_name(group_name)
        tabs = []
        for i in range(self.tabs.count()):
            if self._tab_group_for_index(i) == group:
                tabs.append(i)
        return tabs

    def _collect_workspace_tab_entries(self):
        entries = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser or browser.is_private:
                continue
            snapshot = self._tab_state_snapshot(browser, i)
            url = snapshot.get("url", "")
            if not url or url == "about:blank":
                continue
            title = snapshot.get("title", "Untitled")
            item = {"url": url, "title": title[:120]}
            if i in self.pinned_tabs:
                item["pinned"] = True
            group = self._tab_group_for_index(i)
            if group:
                item["group"] = group
                item["group_color"] = self._normalize_tab_group_color(self.tab_groups.get(group, {}).get("color", "#6ea8ff"))
            entries.append(item)
        return entries

    def _site_key_from_qurl(self, qurl):
        if not qurl or not isinstance(qurl, QUrl):
            return ""
        host = (qurl.host() or "").strip().lower()
        return host

    def _normalize_host_key(self, raw_host):
        host = str(raw_host or "").strip().lower()
        if host.startswith("http://") or host.startswith("https://"):
            host = QUrl.fromUserInput(host).host().strip().lower()
        if host.startswith("www."):
            host = host[4:]
        return host

    def _find_automation_rule(self, qurl):
        host = self._normalize_host_key(self._site_key_from_qurl(qurl))
        if not host:
            return "", None
        if host in self.site_automation_rules:
            return host, self.site_automation_rules.get(host)
        parts = host.split(".")
        for i in range(1, len(parts) - 1):
            candidate = ".".join(parts[i:])
            if candidate in self.site_automation_rules:
                return candidate, self.site_automation_rules.get(candidate)
        return host, None

    def _set_reader_mode_for_browser(self, browser, enabled):
        if not browser:
            return
        if bool(enabled):
            js = """
                (function() {
                    const styleId = '__verx_reader_mode_style__';
                    const shellId = '__verx_reader_mode_shell__';
                    const progressId = '__verx_reader_mode_progress__';
                    const tocId = '__verx_reader_mode_toc__';
                    const cleanupKey = '__verxReaderCleanup__';
                    if (!document.getElementById(styleId)) {
                        const style = document.createElement('style');
                        style.id = styleId;
                        style.textContent = `
                            html { scroll-behavior: smooth !important; }
                            body { max-width: 860px !important; margin: 0 auto !important; padding: 36px 24px 96px !important; line-height: 1.9 !important; font-size: 18px !important; color: #e8edf4 !important; background: #11151b !important; }
                            p, li, blockquote { font-size: 1em !important; letter-spacing: 0.01em !important; }
                            h1, h2, h3, h4 { line-height: 1.25 !important; margin-top: 1.6em !important; }
                            img, video, iframe { max-width: 100% !important; border-radius: 12px !important; }
                            nav, aside, form, footer, header [role="banner"], .sidebar, .ads, .advertisement { display: none !important; }
                        `;
                        document.head.appendChild(style);
                    }
                    const articleText = (document.body.innerText || '').trim();
                    const words = articleText ? articleText.split(/\\s+/).filter(Boolean).length : 0;
                    const minutes = Math.max(1, Math.round(words / 220));
                    let shell = document.getElementById(shellId);
                    if (!shell) {
                        shell = document.createElement('div');
                        shell.id = shellId;
                        shell.style.cssText = 'position:fixed;top:18px;right:18px;z-index:2147483646;display:flex;flex-direction:column;gap:10px;align-items:flex-end;';
                        document.body.appendChild(shell);
                    }
                    let progress = document.getElementById(progressId);
                    if (!progress) {
                        progress = document.createElement('div');
                        progress.id = progressId;
                        progress.style.cssText = 'position:fixed;top:0;left:0;height:3px;width:0;background:linear-gradient(90deg,#8bd3ff,#5ef0c7);z-index:2147483647;transition:width .12s ease;';
                        document.body.appendChild(progress);
                    }
                    let meta = shell.querySelector('[data-verx-reader-meta]');
                    if (!meta) {
                        meta = document.createElement('div');
                        meta.setAttribute('data-verx-reader-meta', '1');
                        meta.style.cssText = 'padding:10px 14px;border-radius:14px;background:rgba(14,18,24,.78);backdrop-filter:blur(12px);color:#d9e3ee;font:12px/1.4 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;border:1px solid rgba(255,255,255,.08);box-shadow:0 10px 30px rgba(0,0,0,.22);';
                        shell.appendChild(meta);
                    }
                    meta.textContent = 'Reader Mode  ' + minutes + ' min read';
                    const headings = Array.from(document.querySelectorAll('h1, h2, h3')).slice(0, 10);
                    headings.forEach((el, idx) => {
                        if (!el.id) el.id = 'verx-reader-heading-' + idx;
                    });
                    let toc = document.getElementById(tocId);
                    if (!toc) {
                        toc = document.createElement('div');
                        toc.id = tocId;
                        toc.style.cssText = 'max-width:260px;padding:10px 12px;border-radius:14px;background:rgba(14,18,24,.74);backdrop-filter:blur(12px);color:#c7d4e3;font:12px/1.45 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;border:1px solid rgba(255,255,255,.08);box-shadow:0 10px 30px rgba(0,0,0,.22);';
                        shell.appendChild(toc);
                    }
                    toc.innerHTML = headings.length ? '<div style="font-weight:600;margin-bottom:6px;color:#eef5ff;">On this page</div>' + headings.map((el) => '<div style="margin:4px 0;"><a href="#' + el.id + '" style="color:#9ed8ff;text-decoration:none;">' + (el.textContent || '').trim() + '</a></div>').join('') : '';
                    const onScroll = function() {
                        const doc = document.documentElement;
                        const max = Math.max(1, doc.scrollHeight - window.innerHeight);
                        const ratio = Math.max(0, Math.min(1, window.scrollY / max));
                        progress.style.width = (ratio * 100).toFixed(1) + '%';
                    };
                    if (typeof window[cleanupKey] === 'function') {
                        try { window[cleanupKey](); } catch (e) {}
                    }
                    window.addEventListener('scroll', onScroll, { passive: true });
                    onScroll();
                    window[cleanupKey] = function() {
                        window.removeEventListener('scroll', onScroll);
                    };
                    return 'on';
                })();
            """
            browser.page().runJavaScript(js)
            self.reader_mode_tabs.add(browser)
            return
        js = """
            (function() {
                const ids = ['__verx_reader_mode_style__', '__verx_reader_mode_shell__', '__verx_reader_mode_progress__', '__verx_reader_mode_toc__'];
                ids.forEach((id) => {
                    const el = document.getElementById(id);
                    if (el) el.remove();
                });
                if (typeof window.__verxReaderCleanup__ === 'function') {
                    try { window.__verxReaderCleanup__(); } catch (e) {}
                }
                window.__verxReaderCleanup__ = null;
                return 'off';
            })();
        """
        browser.page().runJavaScript(js)
        self.reader_mode_tabs.discard(browser)

    def apply_automation_rules(self, browser, qurl, only_if_current=False):
        if not browser or not qurl:
            return
        if only_if_current and browser != self.tabs.currentWidget():
            return
        if browser.is_private:
            return
        if qurl.scheme() in ("about", "verx"):
            return
        host, rule = self._find_automation_rule(qurl)
        if not host or not isinstance(rule, dict):
            return

        if bool(rule.get("mute", False)):
            try:
                browser.page().setAudioMuted(True)
            except Exception:
                pass

        if bool(rule.get("reader", False)):
            self._set_reader_mode_for_browser(browser, True)
        else:
            self.reader_mode_tabs.discard(browser)

        if bool(rule.get("split", False)) and browser == self.tabs.currentWidget():
            try:
                if not self.split_view_enabled:
                    self.set_split_view_enabled(True)
                secondary = self._ensure_split_secondary_browser()
                current_url = qurl.toString().strip()
                if current_url and current_url != secondary.url().toString().strip():
                    secondary.setUrl(qurl)
            except Exception:
                pass

    def apply_site_preferences(self, browser, qurl):
        if not browser or not qurl:
            return
        host = self._site_key_from_qurl(qurl)
        browser.current_site_host = host
        prefs = self.site_preferences.get(host, {}) if host else {}
        js_enabled = prefs.get("javascript_enabled", self.javascript_enabled)
        browser.page().settings().setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptEnabled,
            bool(js_enabled)
        )
        z = prefs.get("zoom_factor", None)
        if isinstance(z, (int, float)):
            browser.setZoomFactor(max(0.25, min(5.0, float(z))))
        muted = prefs.get("mute_audio", None)
        if isinstance(muted, bool):
            browser.page().setAudioMuted(muted)

    def on_feature_permission_requested(self, browser, security_origin, feature):
        if not browser:
            return
        host = self._site_key_from_qurl(security_origin)
        prefs = self.site_preferences.get(host, {}) if host else {}
        permission_key = FEATURE_TO_SITE_PERMISSION_KEY.get(feature)
        if not permission_key:
            return
        if permission_key in prefs:
            allowed = bool(prefs.get(permission_key))
            policy = (
                QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
                if allowed else
                QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
            )
            browser.page().setFeaturePermission(security_origin, feature, policy)
            return

        feature_label = SITE_PERMISSION_FEATURES.get(permission_key, (None, permission_key))[1]
        title = browser.page().title() or host or "このサイト"
        msg = (
            f"{title}\n\n"
            f"{host or security_origin.host()} が {feature_label} の利用を要求しています。"
        )
        dialog = QMessageBox(self)
        dialog.setWindowTitle("サイト権限の確認")
        dialog.setText(msg)
        allow_btn = dialog.addButton("許可して記憶", QMessageBox.ButtonRole.AcceptRole)
        deny_btn = dialog.addButton("拒否して記憶", QMessageBox.ButtonRole.DestructiveRole)
        once_btn = dialog.addButton("今回のみ許可", QMessageBox.ButtonRole.ActionRole)
        dialog.setDefaultButton(once_btn)
        dialog.exec()
        clicked = dialog.clickedButton()

        allow = False
        persist = False
        if clicked == allow_btn:
            allow = True
            persist = True
        elif clicked == deny_btn:
            allow = False
            persist = True
        elif clicked == once_btn:
            allow = True
            persist = False
        else:
            allow = False
            persist = False

        policy = (
            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
            if allow else
            QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
        )
        browser.page().setFeaturePermission(security_origin, feature, policy)

        if host and persist:
            pref = self.site_preferences.get(host, {})
            pref[permission_key] = bool(allow)
            self.site_preferences[host] = pref
            self.save_settings()

    def save_current_site_preferences(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        host = self._site_key_from_qurl(browser.url())
        if not host:
            return
        current_pref = self.site_preferences.get(host, {})
        pref = {
            "javascript_enabled": bool(
                browser.page().settings().testAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled)
            ),
            "zoom_factor": round(float(browser.zoomFactor()), 2),
            "mute_audio": bool(browser.page().isAudioMuted()),
        }
        for permission_key in SITE_PERMISSION_FEATURES.keys():
            if permission_key in current_pref:
                pref[permission_key] = bool(current_pref.get(permission_key))
        self.site_preferences[host] = pref
        self.save_settings()
        self.status_bar.showMessage(f"サイト別設定を保存しました: {host}", 2500)

    def clear_current_site_preferences(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        host = self._site_key_from_qurl(browser.url())
        if not host:
            return
        if host in self.site_preferences:
            self.site_preferences.pop(host, None)
            self.save_settings()
            self.apply_site_preferences(browser, browser.url())
            self.status_bar.showMessage(f"サイト別設定を削除しました: {host}", 2500)

    def set_current_site_notifications(self, enabled):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        host = self._site_key_from_qurl(browser.url())
        if not host:
            return
        pref = self.site_preferences.get(host, {})
        pref["notifications_enabled"] = bool(enabled)
        self.site_preferences[host] = pref
        self.save_settings()
        state = "allow" if enabled else "block"
        self.status_bar.showMessage(f"通知設定を保存しました: {host} ({state})", 2500)

    def _collect_site_rule_hosts(self):
        hosts = set()
        for key in self.site_preferences.keys():
            host = self._normalize_host_key(key)
            if host:
                hosts.add(host)
        for key in self.site_automation_rules.keys():
            host = self._normalize_host_key(key)
            if host:
                hosts.add(host)
        browser = self.tabs.currentWidget()
        if browser:
            current_host = self._normalize_host_key(self._site_key_from_qurl(browser.url()))
            if current_host:
                hosts.add(current_host)
        return sorted(hosts)

    def _site_rule_state(self, host_text):
        host = self._normalize_host_key(host_text)
        pref = dict(self.site_preferences.get(host, {})) if host else {}
        rule = dict(self.site_automation_rules.get(host, {})) if host else {}
        return host, {
            "javascript_enabled": bool(pref.get("javascript_enabled", self.javascript_enabled)),
            "zoom_factor": float(pref.get("zoom_factor", 1.0) or 1.0),
            "mute_audio": bool(pref.get("mute_audio", False)),
            "notifications_enabled": bool(pref.get("notifications_enabled", True)),
            "permissions": {
                key: bool(pref.get(key, False))
                for key in SITE_PERMISSION_FEATURES.keys()
            },
            "automation": {
                "mute": bool(rule.get("mute", False)),
                "reader": bool(rule.get("reader", False)),
                "split": bool(rule.get("split", False)),
            },
        }

    def _save_site_rule_state(self, host_text, state):
        host = self._normalize_host_key(host_text)
        if not host:
            return False
        state = state if isinstance(state, dict) else {}
        pref = {
            "javascript_enabled": bool(state.get("javascript_enabled", self.javascript_enabled)),
            "zoom_factor": round(max(0.25, min(5.0, float(state.get("zoom_factor", 1.0) or 1.0))), 2),
            "mute_audio": bool(state.get("mute_audio", False)),
            "notifications_enabled": bool(state.get("notifications_enabled", True)),
        }
        permissions = state.get("permissions", {})
        if isinstance(permissions, dict):
            for key in SITE_PERMISSION_FEATURES.keys():
                if key in permissions:
                    pref[key] = bool(permissions.get(key))
        self.site_preferences[host] = pref
        automation = state.get("automation", {})
        if isinstance(automation, dict):
            self.site_automation_rules[host] = {
                "mute": bool(automation.get("mute", False)),
                "reader": bool(automation.get("reader", False)),
                "split": bool(automation.get("split", False)),
            }
        self.save_settings()
        browser = self.tabs.currentWidget()
        if browser and self._normalize_host_key(self._site_key_from_qurl(browser.url())) == host:
            self.apply_site_preferences(browser, browser.url())
            self.apply_automation_rules(browser, browser.url(), only_if_current=False)
        return True

    def _delete_site_rule_state(self, host_text):
        host = self._normalize_host_key(host_text)
        if not host:
            return False
        removed = False
        if host in self.site_preferences:
            self.site_preferences.pop(host, None)
            removed = True
        if host in self.site_automation_rules:
            self.site_automation_rules.pop(host, None)
            removed = True
        if removed:
            self.save_settings()
            browser = self.tabs.currentWidget()
            if browser and self._normalize_host_key(self._site_key_from_qurl(browser.url())) == host:
                self.apply_site_preferences(browser, browser.url())
                self.apply_automation_rules(browser, browser.url(), only_if_current=False)
        return removed

    def open_site_rule_center_dialog(self):
        browser = self.tabs.currentWidget()
        current_host = self._normalize_host_key(self._site_key_from_qurl(browser.url())) if browser else ""
        dialog = QDialog(self)
        dialog.setWindowTitle("サイトルールセンター")
        dialog.resize(760, 620)
        layout = QVBoxLayout(dialog)

        info = QLabel("サイト別設定・権限・自動化ルールを1か所で管理します。")
        info.setStyleSheet("color:#a0a0a0;")
        layout.addWidget(info)

        host_row = QHBoxLayout()
        host_edit = QLineEdit(current_host)
        host_edit.setPlaceholderText("example.com")
        host_row.addWidget(QLabel("対象ホスト:"))
        host_row.addWidget(host_edit, 1)
        load_current_btn = QPushButton("現在サイト")
        load_current_btn.setObjectName("secondary_btn")
        host_row.addWidget(load_current_btn)
        layout.addLayout(host_row)

        form = QFormLayout()
        js_cb = QCheckBox("JavaScriptを許可")
        mute_cb = QCheckBox("このサイトをミュート")
        notifications_cb = QCheckBox("通知を許可")
        zoom_spin = QSpinBox()
        zoom_spin.setRange(25, 500)
        zoom_spin.setSuffix("%")
        form.addRow("", js_cb)
        form.addRow("", mute_cb)
        form.addRow("", notifications_cb)
        form.addRow("ズーム:", zoom_spin)
        layout.addLayout(form)

        perm_group = QGroupBox("サイト権限")
        perm_layout = QVBoxLayout(perm_group)
        permission_checks = {}
        for permission_key, (_feature, label) in SITE_PERMISSION_FEATURES.items():
            cb = QCheckBox(f"{label} を許可")
            permission_checks[permission_key] = cb
            perm_layout.addWidget(cb)
        layout.addWidget(perm_group)

        auto_group = QGroupBox("自動化ルール")
        auto_layout = QVBoxLayout(auto_group)
        auto_mute_cb = QCheckBox("自動ミュート")
        auto_reader_cb = QCheckBox("自動Reader Mode")
        auto_split_cb = QCheckBox("自動Split View")
        auto_layout.addWidget(auto_mute_cb)
        auto_layout.addWidget(auto_reader_cb)
        auto_layout.addWidget(auto_split_cb)
        layout.addWidget(auto_group)

        rules_view = QTextEdit()
        rules_view.setReadOnly(True)
        layout.addWidget(rules_view, 1)

        row = QHBoxLayout()
        save_btn = QPushButton("保存")
        delete_btn = QPushButton("削除")
        delete_btn.setObjectName("danger_btn")
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        row.addWidget(save_btn)
        row.addWidget(delete_btn)
        row.addStretch(1)
        row.addWidget(close_btn)
        layout.addLayout(row)

        def _refresh_view():
            lines = []
            for host in self._collect_site_rule_hosts():
                _host, state = self._site_rule_state(host)
                tags = []
                if state["mute_audio"]:
                    tags.append("mute")
                if not state["javascript_enabled"]:
                    tags.append("no-js")
                if not state["notifications_enabled"]:
                    tags.append("notify-block")
                for key, enabled in state["automation"].items():
                    if enabled:
                        tags.append(key)
                allowed_perms = [SITE_PERMISSION_FEATURES[key][1] for key, enabled in state["permissions"].items() if enabled]
                if allowed_perms:
                    tags.append("perm:" + ",".join(allowed_perms))
                lines.append(f"- {host}: {', '.join(tags) if tags else '(default)'}")
            rules_view.setPlainText("\n".join(lines) if lines else "(ルールなし)")

        def _load_host(target_host):
            host, state = self._site_rule_state(target_host)
            if target_host and not host:
                return
            host_edit.setText(host)
            js_cb.setChecked(state["javascript_enabled"])
            mute_cb.setChecked(state["mute_audio"])
            notifications_cb.setChecked(state["notifications_enabled"])
            zoom_spin.setValue(int(round(max(0.25, min(5.0, state["zoom_factor"])) * 100)))
            for key, cb in permission_checks.items():
                cb.setChecked(bool(state["permissions"].get(key, False)))
            auto_mute_cb.setChecked(bool(state["automation"].get("mute", False)))
            auto_reader_cb.setChecked(bool(state["automation"].get("reader", False)))
            auto_split_cb.setChecked(bool(state["automation"].get("split", False)))

        def _save():
            host = self._normalize_host_key(host_edit.text())
            if not host:
                self.status_bar.showMessage("ドメインを入力してください", 2500)
                return
            state = {
                "javascript_enabled": js_cb.isChecked(),
                "mute_audio": mute_cb.isChecked(),
                "notifications_enabled": notifications_cb.isChecked(),
                "zoom_factor": zoom_spin.value() / 100.0,
                "permissions": {key: cb.isChecked() for key, cb in permission_checks.items()},
                "automation": {
                    "mute": auto_mute_cb.isChecked(),
                    "reader": auto_reader_cb.isChecked(),
                    "split": auto_split_cb.isChecked(),
                },
            }
            if self._save_site_rule_state(host, state):
                _refresh_view()
                self.status_bar.showMessage(f"サイトルールを保存しました: {host}", 2800)

        def _delete():
            host = self._normalize_host_key(host_edit.text())
            if not host:
                return
            if self._delete_site_rule_state(host):
                _load_host("")
                _refresh_view()
                self.status_bar.showMessage(f"サイトルールを削除しました: {host}", 2500)

        load_current_btn.clicked.connect(lambda: _load_host(current_host))
        host_edit.editingFinished.connect(lambda: _load_host(host_edit.text()))
        save_btn.clicked.connect(_save)
        delete_btn.clicked.connect(_delete)
        close_btn.clicked.connect(dialog.accept)

        _load_host(current_host)
        _refresh_view()
        dialog.exec()

    def open_site_permissions_dialog(self):
        self.open_site_rule_center_dialog()

    def set_automation_rule(self, host_text, rule_key, enabled):
        host = self._normalize_host_key(host_text)
        if not host:
            self.status_bar.showMessage("ドメインが無効です", 2600)
            return False
        if rule_key not in ("mute", "reader", "split"):
            self.status_bar.showMessage("ルールキーが無効です: mute|reader|split", 2600)
            return False
        rule = dict(self.site_automation_rules.get(host, {"mute": False, "reader": False, "split": False}))
        rule[rule_key] = bool(enabled)
        self.site_automation_rules[host] = rule
        self.save_settings()
        self.status_bar.showMessage(f"自動化ルール更新: {host} {rule_key}={'on' if enabled else 'off'}", 2600)
        return True

    def delete_automation_rule(self, host_text):
        host = self._normalize_host_key(host_text)
        if not host:
            return False
        if host in self.site_automation_rules:
            self.site_automation_rules.pop(host, None)
            self.save_settings()
            self.status_bar.showMessage(f"自動化ルール削除: {host}", 2500)
            return True
        self.status_bar.showMessage(f"自動化ルールが見つかりません: {host}", 2500)
        return False

    def open_automation_rules_dialog(self):
        self.open_site_rule_center_dialog()

    def customize_verx_home(self):
        if not self.require_tool_feature('home_customize_tools', "ホームカスタマイズ"):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("ホームカスタマイズ")
        dialog.resize(560, 520)
        layout = QVBoxLayout(dialog)

        group = QGroupBox("ホームカード表示")
        g_layout = QVBoxLayout(group)
        checks = {}
        labels = {
            "kpis": "KPI",
            "quick_actions": "クイックアクション",
            "recent_bookmarks": "最近のブックマーク",
            "recent_history": "最近の履歴",
            "workspaces": "ワークスペース",
            "search_results": "検索結果",
            "market_watch": "Market Watch",
            "tab_insights": "タブインサイト",
            "downloads_overview": "ダウンロード概要",
            "recent_closed_tabs": "最近閉じたタブ",
        }
        for key in (
            "kpis", "quick_actions", "recent_bookmarks", "recent_history", "workspaces",
            "search_results", "market_watch", "tab_insights", "downloads_overview", "recent_closed_tabs"
        ):
            cb = QCheckBox(labels.get(key, key))
            cb.setChecked(bool(self.home_card_visibility.get(key, True)))
            checks[key] = cb
            g_layout.addWidget(cb)
        layout.addWidget(group)

        pins_group = QGroupBox("クイックリンク固定 (1行: 名前|URL)")
        pins_layout = QVBoxLayout(pins_group)
        pins_editor = QTextEdit()
        pins_editor.setPlaceholderText("例: Docs|https://doc.qt.io")
        pins_editor.setPlainText(
            "\n".join(f"{item.get('name', '')}|{item.get('url', '')}" for item in self.home_pinned_links)
        )
        pins_layout.addWidget(pins_editor)
        layout.addWidget(pins_group)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if not dialog.exec():
            return

        for key, cb in checks.items():
            self.home_card_visibility[key] = cb.isChecked()

        parsed = []
        for line in pins_editor.toPlainText().splitlines():
            line = line.strip()
            if not line:
                continue
            if "|" not in line:
                continue
            name, url = line.split("|", 1)
            name = name.strip()
            url = url.strip()
            if name and url:
                parsed.append({"name": name, "url": url})
        self.home_pinned_links = parsed[:30]
        self.save_settings()
        self.status_bar.showMessage("VerXホーム表示を更新しました", 2500)

    def save_current_as_workspace(self, use_smart_name=False):
        if not self.require_tool_feature('workspace_tools', "ワークスペース機能"):
            return
        entries = self._collect_workspace_tab_entries()
        if not entries:
            QMessageBox.information(self, "ワークスペース", "保存対象の通常タブがありません。")
            return
        suggested_name = self._suggest_workspace_name(entries)
        summary = self._build_workspace_summary(entries)
        default_name = suggested_name if use_smart_name else ""
        prompt = "ワークスペース名:"
        if summary:
            prompt += f"\n候補: {suggested_name} / {summary}"
        name, ok = QInputDialog.getText(self, "ワークスペース保存", prompt, text=default_name)
        if not ok:
            return
        name = name.strip()
        if not name:
            return
        existing_name = ""
        signature = self._workspace_signature(entries)
        for ws_name in sorted(self.workspaces.keys()):
            meta = self._workspace_meta(ws_name)
            if signature and signature == str(meta.get("signature", "")).strip():
                existing_name = ws_name
                break
        if existing_name and existing_name != name:
            reply = QMessageBox.question(
                self,
                "似たワークスペース",
                f"同じ構成のワークスペース '{existing_name}' があります。上書きしますか？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            if reply == QMessageBox.StandardButton.Yes:
                name = existing_name
        previous_meta = {}
        if name in self.workspaces and isinstance(self.workspaces.get(name), dict):
            current_meta = self.workspaces.get(name, {}).get("meta", {})
            if isinstance(current_meta, dict):
                previous_meta = dict(current_meta)
        self.workspaces[name] = self._normalize_workspace_record(name, {
            "tabs": entries,
            "meta": {
                "summary": summary,
                "suggested_name": suggested_name,
                "signature": signature,
                "updated_at": datetime.now().isoformat(),
                "open_count": previous_meta.get("open_count", 0),
                "last_opened_at": previous_meta.get("last_opened_at", ""),
            },
        })
        self.save_workspaces()
        self.status_bar.showMessage(f"ワークスペース保存: {name} ({len(entries)} タブ)", 3000)

    def open_workspace(self, name, append=False):
        if not self.require_tool_feature('workspace_tools', "ワークスペース機能"):
            return
        items = self._workspace_tabs(name)
        if not items:
            name_map = {k.lower(): k for k in self.workspaces.keys()}
            matched_name = name_map.get(name.lower(), "")
            if matched_name:
                name = matched_name
                items = self._workspace_tabs(name)
        if not items:
            QMessageBox.warning(self, "ワークスペース", f"ワークスペース '{name}' は空、または存在しません。")
            return
        if not append:
            for i in range(self.tabs.count() - 1, -1, -1):
                widget = self.tabs.widget(i)
                self.tabs.removeTab(i)
                if widget:
                    self.reader_mode_tabs.discard(widget)
                    widget.deleteLater()
            self.pinned_tabs.clear()
            self.tab_group_assignments = {}
        for item in items:
            url = str(item.get("url", "")).strip()
            if not url:
                continue
            title = str(item.get("title", "")).strip() or "新しいタブ"
            new_index = self.add_new_tab(QUrl(url), title)
            if not isinstance(new_index, int) or new_index < 0:
                continue
            group = self._normalize_tab_group_name(item.get("group", ""))
            if group:
                color = self._normalize_tab_group_color(item.get("group_color", ""))
                self._set_tab_group_for_index(new_index, group, color)
            if bool(item.get("pinned", False)):
                self.pinned_tabs.add(new_index)
                self._refresh_tab_caption(new_index)
        self._cleanup_unused_tab_groups()
        record = self.workspaces.get(name, {})
        if isinstance(record, dict):
            meta = record.setdefault("meta", {})
            if isinstance(meta, dict):
                meta["last_opened_at"] = datetime.now().isoformat()
                try:
                    meta["open_count"] = max(0, int(meta.get("open_count", 0) or 0)) + 1
                except Exception:
                    meta["open_count"] = 1
        self.last_workspace_name = name
        self.save_workspaces()
        self.save_settings()
        self.status_bar.showMessage(f"ワークスペース読み込み: {name}", 3000)

    def resume_last_workspace(self):
        if not self.last_workspace_name:
            self.status_bar.showMessage("前回のワークスペース履歴はありません", 2600)
            return
        if self.last_workspace_name not in self.workspaces:
            self.status_bar.showMessage(f"前回のワークスペースが見つかりません: {self.last_workspace_name}", 2600)
            return
        self.open_workspace(self.last_workspace_name, append=False)

    def show_welcome_and_initial_settings(self):
        current_settings = {
            'new_tab_url': self.new_tab_url,
            'adblock_enabled': self.adblock_enabled,
            'adblock_lists': self.adblock_lists,
            'theme': self.theme,
            'accent_color': self.accent_color,
            'language': self.language,
            'font_size': self.font_size,
            'max_tab_width': self.max_tab_width,
            'tab_bar_position': self.tab_bar_position,
            'search_engine': self.search_engine,
            'restore_session': self.restore_session_on_start,
            'show_status_bar': self.show_status_bar_setting,
            'startup_splash_style': self.startup_splash_style,
            'startup_splash_custom': self.startup_splash_custom,
            'do_not_track': self.do_not_track,
            'javascript_enabled': self.javascript_enabled,
            'user_agent_mode': self.user_agent_mode,
            'user_agent_custom': self.user_agent_custom,
            'tool_feature_flags': self.tool_feature_flags,
        }
        dialog = OnboardingWizardDialog(self, settings=current_settings)
        if dialog.exec():
            new_settings = dialog.get_settings()
            old_theme = self.theme
            self.new_tab_url = new_settings['new_tab_url']
            self.adblock_enabled = new_settings['adblock_enabled']
            self.adblock_lists = new_settings['adblock_lists']
            self.theme = new_settings['theme']
            self.accent_color = _normalize_hex_color(new_settings.get('accent_color', '#af52de'))
            self.language = new_settings.get('language', 'ja')
            self.font_size = new_settings['font_size']
            self.max_tab_width = new_settings['max_tab_width']
            self.tab_bar_position = new_settings.get('tab_bar_position', 'top')
            self.search_engine = new_settings['search_engine']
            self.restore_session_on_start = new_settings['restore_session']
            self.show_status_bar_setting = new_settings['show_status_bar']
            self.startup_splash_style = normalize_startup_splash_style(
                new_settings.get('startup_splash_style', self.startup_splash_style)
            )
            self.startup_splash_custom = sanitize_startup_splash_custom(
                new_settings.get('startup_splash_custom', self.startup_splash_custom)
            )
            self.do_not_track = new_settings['do_not_track']
            self.javascript_enabled = new_settings['javascript_enabled']
            self.user_agent_mode = normalize_user_agent_mode(new_settings.get('user_agent_mode', self.user_agent_mode))
            self.user_agent_custom = sanitize_custom_user_agent(new_settings.get('user_agent_custom', self.user_agent_custom))
            self.tool_feature_flags = new_settings.get('tool_feature_flags', DEFAULT_TOOL_FEATURE_FLAGS.copy())
            self.onboarding_completed = True
            self.save_settings()
            self.apply_user_agent_settings()
            self.ad_blocker.set_enabled(self.adblock_enabled)
            self.ad_blocker.set_blocklists(self.adblock_lists)
            self.ad_blocker.set_do_not_track(self.do_not_track)
            if old_theme != self.theme:
                self.apply_theme()
            if self.show_status_bar_setting:
                self.status_bar.show()
            else:
                self.status_bar.hide()
            self.apply_tab_bar_style()
            self.apply_tab_bar_position()
            self.apply_localization_ui()
            self.apply_tool_settings_ui()
            for idx in range(self.tabs.count()):
                b = self.tabs.widget(idx)
                if b:
                    self.apply_site_preferences(b, b.url())
            self.save_session(dirty=True)
            self.status_bar.showMessage(i18n_text(self.language, "msg_onboarding_done", "初期設定が完了しました"), 2500)

    def open_verx_home(self):
        total_tabs = self.tabs.count()
        regular_tabs = len(self.get_open_regular_tab_urls())
        bookmarks_count = len(self.bookmarks)
        history_count = len(self.history)
        workspaces_count = len(self.workspaces)
        snapshots_count = len(self.page_snapshots)
        pinned_count = len(self.pinned_tabs)

        def safe(s):
            return html.escape(str(s or ""))

        def clip_text(value, limit=88):
            text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
            if len(text) <= int(limit):
                return text
            return text[:max(0, int(limit) - 1)].rstrip() + "…"

        is_ja = self.language == "ja"
        home_text = {
            "title": "VerXホーム" if is_ja else "VerX Home",
            "subtitle": "ローカル検索付きの統合ホーム/ダッシュボード。" if is_ja else "Unified Home + Dashboard with local search.",
            "search_placeholder": "カード・リンク・ブックマーク・履歴を検索..." if is_ja else "Search cards, links, bookmarks, history...",
            "web_search": "Web検索" if is_ja else "Web Search",
            "open_tabs": "開いているタブ" if is_ja else "Open Tabs",
            "regular_tabs": "通常タブ" if is_ja else "Regular Tabs",
            "bookmarks": "ブックマーク" if is_ja else "Bookmarks",
            "history_items": "履歴件数" if is_ja else "History Items",
            "workspaces": "ワークスペース" if is_ja else "Workspaces",
            "snapshots": "スナップショット" if is_ja else "Snapshots",
            "quick_actions": "クイックアクション" if is_ja else "Quick Actions",
            "recent_bookmarks": "最近のブックマーク" if is_ja else "Recent Bookmarks",
            "recent_history": "最近の履歴" if is_ja else "Recent History",
            "search_results": "検索結果" if is_ja else "Search Results",
            "no_matching_results": "一致する項目はありません" if is_ja else "No matching results",
            "market_watch": "マーケットウォッチ" if is_ja else "Market Watch",
            "tab_insights": "タブインサイト" if is_ja else "Tab Insights",
            "downloads_overview": "ダウンロード概要" if is_ja else "Downloads Overview",
            "recent_failures": "最近の失敗" if is_ja else "Recent Failures",
            "recent_closed_tabs": "最近閉じたタブ" if is_ja else "Recently Closed Tabs",
            "pinned": "ピン留め済み" if is_ja else "Pinned",
            "private": "プライベート" if is_ja else "Private",
            "muted": "ミュート中" if is_ja else "Muted",
            "loading": "読み込み中" if is_ja else "Loading",
            "dup_urls": "重複URL" if is_ja else "Dup URLs",
            "all": "合計" if is_ja else "All",
            "active": "進行中" if is_ja else "Active",
            "done": "完了" if is_ja else "Done",
            "failed": "失敗" if is_ja else "Failed",
        }

        bg = "#121214" if self.theme == "dark" else "#f5f5f7"
        card = "#1f1f22" if self.theme == "dark" else "#ffffff"
        text = "#f0f0f0" if self.theme == "dark" else "#1c1c1e"
        sub = "#a0a0a0" if self.theme == "dark" else "#6e6e73"
        border = "#303036" if self.theme == "dark" else "#d1d1d6"

        private_tabs = 0
        muted_tabs = 0
        loading_tabs = 0
        regular_url_keys = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not browser:
                continue
            if browser.is_private:
                private_tabs += 1
            try:
                if browser.page().isAudioMuted():
                    muted_tabs += 1
            except Exception:
                pass
            state = self._browser_load_state.get(id(browser), {})
            if state.get("loading", False):
                loading_tabs += 1
            if not browser.is_private:
                url_text = browser.url().toString().strip()
                if url_text and url_text != "about:blank":
                    regular_url_keys.append(url_text.lower())
        duplicate_open_tabs = max(0, len(regular_url_keys) - len(set(regular_url_keys)))

        recent_bookmarks = "".join(
            f"<li class='item' data-search=\"{safe((b.get('title', '')) + ' ' + (b.get('url', '')))}\"><a href=\"{safe(b.get('url', ''))}\" title=\"{safe(str(b.get('title', 'Untitled')))}\">{safe(clip_text(b.get('title', 'Untitled'), 44))}</a></li>"
            for b in self.bookmarks[-8:]
        ) or "<li>-</li>"
        recent_history = sorted(self.history, key=lambda x: x.get("timestamp", ""), reverse=True)[:8]
        recent_history_html = "".join(
            f"<li class='item' data-search=\"{safe((item.get('title', '')) + ' ' + (item.get('url', '')))}\"><a href=\"{safe(item.get('url', ''))}\" title=\"{safe(str(item.get('title', 'Untitled')))}\">{safe(clip_text(item.get('title', 'Untitled'), 38))}</a></li>"
            for item in recent_history
        ) or "<li>-</li>"
        workspace_html = "".join(
            f"<li class='item' data-search='{safe(name)}'>{safe(name)} ({len(self._workspace_tabs(name))} tabs)</li>"
            for name in sorted(self.workspaces.keys(), key=lambda x: x.lower())[:12]
        ) or "<li>-</li>"
        market_symbols = self.stock_favorites[:8]
        market_quotes = self._fetch_stock_quotes(market_symbols) if market_symbols else {}
        market_watch_html = ""
        for symbol in market_symbols:
            q = market_quotes.get(symbol, {})
            price = q.get("regularMarketPrice")
            ch = q.get("regularMarketChange")
            pct = q.get("regularMarketChangePercent")
            if isinstance(price, (int, float)):
                price_text = f"{price:,.2f}"
            else:
                price_text = "-"
            if isinstance(ch, (int, float)) and isinstance(pct, (int, float)):
                sign = "+" if ch > 0 else ""
                ch_text = f"{sign}{ch:,.2f} ({sign}{pct:.2f}%)"
            else:
                ch_text = "-"
            market_watch_html += (
                f"<li class='item' data-search='{safe(symbol + ' stock quote market')}'><a href='https://finance.yahoo.com/quote/{safe(quote(symbol))}'>"
                f"{safe(symbol)}</a> {safe(price_text)} <span style='color:{sub};'>{safe(ch_text)}</span></li>"
            )
        if not market_watch_html:
            market_watch_html = "<li>-</li>"

        download_panel = getattr(self.side_panel, "download_panel", None) if hasattr(self, "side_panel") else None
        dl_summary = {"active": 0, "completed": 0, "failed": 0, "cancelled": 0, "total": 0}
        recent_failures_html = "<li>-</li>"
        if download_panel and hasattr(download_panel, "summary"):
            try:
                dl_summary = download_panel.summary()
                failures = download_panel.recent_failures(limit=6) if hasattr(download_panel, "recent_failures") else []
                if failures:
                    recent_failures_html = "".join(
                        f"<li class='item' data-search='{safe((it.filename or '') + ' ' + (it.failure_reason or '') + ' download failed')}'>"
                        f"{safe(it.filename or 'Untitled')} <span style='color:{sub};'>{safe(it.failure_reason or '')}</span></li>"
                        for it in failures
                    )
            except Exception:
                pass

        tab_insights_html = (
            "<div class='kpis'>"
            f"<div class='k item' data-search='pinned tabs'><div class='n'>{pinned_count}</div><div class='t'>{safe(home_text['pinned'])}</div></div>"
            f"<div class='k item' data-search='private tabs'><div class='n'>{private_tabs}</div><div class='t'>{safe(home_text['private'])}</div></div>"
            f"<div class='k item' data-search='muted tabs'><div class='n'>{muted_tabs}</div><div class='t'>{safe(home_text['muted'])}</div></div>"
            f"<div class='k item' data-search='loading tabs progress'><div class='n'>{loading_tabs}</div><div class='t'>{safe(home_text['loading'])}</div></div>"
            f"<div class='k item' data-search='duplicate tabs'><div class='n'>{duplicate_open_tabs}</div><div class='t'>{safe(home_text['dup_urls'])}</div></div>"
            "</div>"
        )
        downloads_overview_html = (
            "<div class='kpis'>"
            f"<div class='k item' data-search='downloads total'><div class='n'>{int(dl_summary.get('total', 0))}</div><div class='t'>{safe(home_text['all'])}</div></div>"
            f"<div class='k item' data-search='downloads active'><div class='n'>{int(dl_summary.get('active', 0))}</div><div class='t'>{safe(home_text['active'])}</div></div>"
            f"<div class='k item' data-search='downloads completed'><div class='n'>{int(dl_summary.get('completed', 0))}</div><div class='t'>{safe(home_text['done'])}</div></div>"
            f"<div class='k item' data-search='downloads failed'><div class='n'>{int(dl_summary.get('failed', 0))}</div><div class='t'>{safe(home_text['failed'])}</div></div>"
            "</div>"
            f"<h4 style='margin:10px 0 4px 0;'>{safe(home_text['recent_failures'])}</h4><ul>{recent_failures_html}</ul>"
        )
        recent_closed_html = "".join(
            (
                f"<li class='item' data-search='{safe((title or '') + ' closed tab restore')}'>"
                + (
                    f"<a href='{safe(url)}' target='_blank' title='{safe(title or 'Untitled')}'>{safe(clip_text(title or 'Untitled', 72))}</a>"
                    if url else
                    safe(clip_text(title or "Untitled", 72))
                )
                + f" <span class='suburl' title='{safe(url or '')}'>{safe(clip_text(url or '', 96))}</span></li>"
            )
            for url, title in reversed(self.closed_tabs[-8:])
        ) or "<li>-</li>"

        default_quick_links = [
            ("Google", "https://www.google.com"),
            ("YouTube", "https://www.youtube.com"),
            ("GitHub", "https://github.com"),
            ("Wikipedia", "https://www.wikipedia.org"),
            ("ChatGPT", "https://chat.openai.com"),
            ("Gmail", "https://mail.google.com"),
        ]
        seen = set()
        quick_links = []
        for item in self.home_pinned_links:
            name = str(item.get("name", "")).strip()
            url = str(item.get("url", "")).strip()
            if not name or not url:
                continue
            key = url.lower()
            if key in seen:
                continue
            seen.add(key)
            quick_links.append((name, url))
        for name, url in default_quick_links:
            key = url.lower()
            if key in seen:
                continue
            seen.add(key)
            quick_links.append((name, url))
        quick_links_html = "".join(
            f"<a class='chip item search-link' data-search='{safe(name + ' ' + url)}' href='{safe(url)}'>{safe(name)}</a>"
            for name, url in quick_links
        )

        home_html = f"""
        <!doctype html>
        <html>
        <head>
          <meta charset="utf-8" />
          <title>VerX Home</title>
          <style>
            body {{ background:{bg}; color:{text}; font-family:Segoe UI, sans-serif; margin:0; padding:24px; }}
            h1 {{ margin:0; font-size:34px; }}
            p.sub {{ margin:8px 0 20px 0; color:{sub}; }}
            .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:14px; }}
            .card {{ background:{card}; border:1px solid {border}; border-radius:12px; padding:14px; }}
            .searchbar {{ display:flex; gap:8px; margin:0 0 14px 0; }}
            .searchbar input {{ flex:1; border:1px solid {border}; background:{card}; color:{text}; border-radius:10px; padding:10px 12px; }}
            .searchbar button {{ border:1px solid {border}; background:{card}; color:{text}; border-radius:10px; padding:10px 12px; cursor:pointer; }}
            .kpis {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }}
            .k {{ background:transparent; border:1px solid {border}; border-radius:10px; padding:10px; }}
            .k .n {{ font-size:22px; font-weight:700; }}
            .k .t {{ font-size:12px; color:{sub}; }}
            ul {{ margin:0; padding-left:18px; }}
            li {{ margin:6px 0; }}
            li.item {{ overflow:hidden; }}
            a {{ color:{self.accent_color}; text-decoration:none; }}
            a:hover {{ text-decoration:underline; }}
            .suburl {{
              color:{sub};
              display:inline-block;
              max-width:100%;
              white-space:nowrap;
              overflow:hidden;
              text-overflow:ellipsis;
              vertical-align:bottom;
            }}
            .actions {{ display:flex; flex-wrap:wrap; gap:8px; }}
            .chip {{ border:1px solid {border}; border-radius:999px; padding:6px 11px; }}
            #homeSearchResults li {{ list-style: disc; }}
          </style>
        </head>
        <body>
          <h1>{safe(home_text['title'])}</h1>
          <p class="sub">{safe(home_text['subtitle'])}</p>
          <div class="searchbar">
            <input id="homeSearch" type="text" placeholder="{safe(home_text['search_placeholder'])}" />
            <button id="webSearchBtn" type="button">{safe(home_text['web_search'])}</button>
          </div>
          <div class="grid">
            {"<div class='card' style='margin-bottom:14px;'><div class='kpis'><div class='k item' data-search='open tabs total'><div class='n'>%d</div><div class='t'>%s</div></div><div class='k item' data-search='regular tabs'><div class='n'>%d</div><div class='t'>%s</div></div><div class='k item' data-search='bookmarks'><div class='n'>%d</div><div class='t'>%s</div></div><div class='k item' data-search='history'><div class='n'>%d</div><div class='t'>%s</div></div><div class='k item' data-search='workspaces'><div class='n'>%d</div><div class='t'>%s</div></div><div class='k item' data-search='snapshots'><div class='n'>%d</div><div class='t'>%s</div></div></div></div>" % (total_tabs, safe(home_text['open_tabs']), regular_tabs, safe(home_text['regular_tabs']), bookmarks_count, safe(home_text['bookmarks']), history_count, safe(home_text['history_items']), workspaces_count, safe(home_text['workspaces']), snapshots_count, safe(home_text['snapshots'])) if self.home_card_visibility.get("kpis", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['quick_actions']) + "</h3><div class='actions'>" + quick_links_html + "</div></div>" if self.home_card_visibility.get("quick_actions", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['recent_bookmarks']) + "</h3><ul>" + recent_bookmarks + "</ul></div>" if self.home_card_visibility.get("recent_bookmarks", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['recent_history']) + "</h3><ul>" + recent_history_html + "</ul></div>" if self.home_card_visibility.get("recent_history", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['workspaces']) + "</h3><ul>" + workspace_html + "</ul></div>" if self.home_card_visibility.get("workspaces", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['search_results']) + "</h3><ul id='homeSearchResults'><li>" + safe(home_text['no_matching_results']) + "</li></ul></div>" if self.home_card_visibility.get("search_results", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['market_watch']) + "</h3><ul>" + market_watch_html + "</ul></div>" if self.home_card_visibility.get("market_watch", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['tab_insights']) + "</h3>" + tab_insights_html + "</div>" if self.home_card_visibility.get("tab_insights", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['downloads_overview']) + "</h3>" + downloads_overview_html + "</div>" if self.home_card_visibility.get("downloads_overview", True) else ""}
            {"<div class='card'><h3>" + safe(home_text['recent_closed_tabs']) + "</h3><ul>" + recent_closed_html + "</ul></div>" if self.home_card_visibility.get("recent_closed_tabs", True) else ""}
          </div>
          <script>
            (function() {{
              const input = document.getElementById('homeSearch');
              const webSearchBtn = document.getElementById('webSearchBtn');
              const items = Array.from(document.querySelectorAll('.item, li[data-search]'));
              const searchResults = document.getElementById('homeSearchResults');
              function runFilter() {{
                const q = (input.value || '').trim().toLowerCase();
                items.forEach(el => {{
                  const text = (el.getAttribute('data-search') || el.textContent || '').toLowerCase();
                  const ok = !q || text.includes(q);
                  el.style.display = ok ? '' : 'none';
                }});
                if (searchResults) {{
                  const candidates = Array.from(document.querySelectorAll('.search-link, li.item a[href]'));
                  const rows = [];
                  candidates.forEach(a => {{
                    const text = ((a.getAttribute('data-search') || a.textContent || '') + ' ' + (a.getAttribute('href') || '')).toLowerCase();
                    if (!q || text.includes(q)) {{
                      rows.push({{
                        href: a.getAttribute('href') || '',
                        title: (a.textContent || '').trim() || (a.getAttribute('href') || ''),
                      }});
                    }}
                  }});
                  searchResults.innerHTML = '';
                  if (!rows.length) {{
                    searchResults.innerHTML = '<li>{safe(home_text["no_matching_results"])}</li>';
                  }} else {{
                    rows.slice(0, 12).forEach(row => {{
                      const li = document.createElement('li');
                      const a = document.createElement('a');
                      a.href = row.href;
                      a.textContent = row.title;
                      li.appendChild(a);
                      searchResults.appendChild(li);
                    }});
                  }}
                }}
              }}
              function runWebSearch() {{
                const q = (input.value || '').trim();
                if (!q) return;
                window.location.href = 'https://www.google.com/search?q=' + encodeURIComponent(q);
              }}
              input.addEventListener('input', runFilter);
              input.addEventListener('keydown', (e) => {{
                if (e.key === 'Enter') {{
                  e.preventDefault();
                  runWebSearch();
                }}
              }});
              webSearchBtn.addEventListener('click', runWebSearch);
            }})();
          </script>
        </body>
        </html>
        """
        browser = self._make_browser(is_private=False)
        browser.setHtml(home_html, QUrl("verx://home"))
        i = self.tabs.addTab(browser, localize_text_value("VerX Home", self.language))
        self.tabs.setCurrentIndex(i)
        self._connect_browser_signals(browser, track_history=False)
        self.save_session(dirty=True)

    def open_verx_help(self):
        is_ja = str(self.language or "ja").lower().startswith("ja")
        help_ui = {
            "title": "VerX Help",
            "subtitle": (
                "機能が多い方向けのクイックリファレンス。設定と「VerXについて」の間のメニューからいつでも開けます。"
                if is_ja else
                "Quick reference for power users. Open it anytime from the menu between Settings and About VerX."
            ),
            "search_placeholder": (
                "機能名・使い方・ショートカット・コマンドで絞り込み"
                if is_ja else
                "Filter by feature, usage, shortcut, or command"
            ),
            "no_result": (
                "一致する項目がありません。キーワードを短くするか、英数字コマンド（例: :stock）で検索してください。"
                if is_ja else
                "No matching items. Try a shorter keyword or search with an alphanumeric command (e.g. :stock)."
            ),
            "card_features": "機能一覧と使い方" if is_ja else "Features and Usage",
            "card_commands": "URLコマンド" if is_ja else "URL Commands",
            "card_shortcuts": "主要ショートカット" if is_ja else "Key Shortcuts",
            "card_prefixes": "URLバー検索プレフィックス" if is_ja else "URL Bar Search Prefixes",
            "card_internal": "内部ページ (verx://)" if is_ja else "Internal Pages (verx://)",
            "card_quick_start": "クイックスタート" if is_ja else "Quick Start",
            "card_troubleshoot": "トラブルシュート" if is_ja else "Troubleshooting",
            "th_category": "カテゴリ" if is_ja else "Category",
            "th_contents": "内容" if is_ja else "Contents",
            "th_usage": "使い方" if is_ja else "How to use",
            "th_key": "キー" if is_ja else "Key",
            "th_feature": "機能" if is_ja else "Feature",
            "th_input": "入力" if is_ja else "Input",
            "th_action": "動作" if is_ja else "Action",
            "th_url": "URL",
            "th_description": "内容" if is_ja else "Description",
            "th_symptom": "症状" if is_ja else "Symptom",
            "th_checkpoint": "確認ポイント" if is_ja else "What to check",
            "tip_command": (
                "URLバーでコマンドを入力して Enter。例: :stock NVDA"
                if is_ja else
                "Type commands in the URL bar and press Enter. Example: :stock NVDA"
            ),
            "tip_prefix": (
                "例: yt lo-fi beats / gh pyside6"
                if is_ja else
                "Examples: yt lo-fi beats / gh pyside6"
            ),
            "tip_internal": (
                "URLバーで直接入力して開けます。"
                if is_ja else
                "You can open these directly from the URL bar."
            ),
        }
        features = [
            ("タブ操作", "新規タブ / 閉じる / ピン留め / 並べ替え", "Ctrl+T で新規、Ctrl+W で閉じる、Ctrl+Shift+D で複製"),
            ("ナビゲーション", "戻る / 進む / 再読み込み", "Alt+Left / Alt+Right / F5"),
            ("検索とURL", "URL入力、検索、URLコマンド", "URLバーに入力して Enter。`:help` や `:benchmark` などのコマンドも利用可"),
            ("ページツール", "スクリーンショット / ソース表示 / 翻訳 / Markdownリンク", "ツールメニューかショートカットで実行"),
            ("読書支援", "リーダーモード / リーディングリスト / 読了時間インサイト", "気になったページを後で読む運用に最適"),
            ("タブ一括管理", "全タブ再読み込み / 全ミュート / 重複整理 / タブルーレット", "大量タブ時の管理を高速化"),
            ("ワークスペース", "タブ構成を名前付き保存・復元", "Ctrl+Alt+S で保存、Ctrl+Alt+W で管理"),
            ("履歴とブックマーク", "検索・再訪・整理", "Ctrl+H で履歴、Ctrl+D でブックマーク"),
            ("ダウンロード", "ダウンロードパネルと自動仕分け", "Ctrl+J でパネル表示、設定で仕分けルール編集"),
            ("開発者向け", "開発者ツール / ベンチマーク / 株価ツール", "F12 でDevTools、Ctrl+Alt+B でベンチマーク"),
        ] if is_ja else [
            ("Tabs", "Create / Close / Pin / Reorder", "Ctrl+T for new tab, Ctrl+W to close, Ctrl+Shift+D to duplicate"),
            ("Navigation", "Back / Forward / Reload", "Alt+Left / Alt+Right / F5"),
            ("Search and URL", "URL input, search, URL commands", "Type in URL bar and press Enter. Commands like `:help` and `:benchmark` are supported"),
            ("Page Tools", "Screenshot / View Source / Translate / Markdown link", "Use from the Tools menu or shortcuts"),
            ("Reading Support", "Reader mode / Reading list / Read-time insight", "Great for save-now-read-later workflow"),
            ("Bulk Tab Control", "Reload all / Mute all / Duplicate cleanup / Tab roulette", "Speeds up managing many tabs"),
            ("Workspace", "Save and restore tab sets by name", "Save with Ctrl+Alt+S, manage with Ctrl+Alt+W"),
            ("History and Bookmarks", "Search / revisit / organize", "Ctrl+H for history, Ctrl+D for bookmark"),
            ("Downloads", "Download panel and auto sorting", "Open panel with Ctrl+J and edit rules in settings"),
            ("Developer Tools", "DevTools / Benchmark / Stock tool", "F12 for DevTools, Ctrl+Alt+B for benchmark"),
        ]
        commands = [
            ":help", ":guide", ":benchmark", ":stock AAPL", ":bulkopen", ":tabhealth", ":readtime",
            ":home", ":home-customize", ":workspace", ":site-save", ":site-clear", ":site-notify on|off"
        ]
        search_prefixes = [
            ("g <query>", "Googleで検索" if is_ja else "Search with Google"),
            ("ddg <query>", "DuckDuckGoで検索" if is_ja else "Search with DuckDuckGo"),
            ("b <query>", "Bingで検索" if is_ja else "Search with Bing"),
            ("y <query>", "Yahooで検索" if is_ja else "Search with Yahoo"),
            ("yj <query>", "Yahoo Japanで検索" if is_ja else "Search with Yahoo Japan"),
            ("yt <query>", "YouTube検索" if is_ja else "Search on YouTube"),
            ("gh <query>", "GitHub検索" if is_ja else "Search on GitHub"),
            ("wiki <query>", "Wikipedia検索" if is_ja else "Search on Wikipedia"),
        ]
        shortcuts = [
            ("Ctrl+T", "新規タブ" if is_ja else "New tab"),
            ("Ctrl+W", "タブを閉じる" if is_ja else "Close tab"),
            ("Ctrl+Shift+T", "閉じたタブを復元" if is_ja else "Reopen closed tab"),
            ("Ctrl+L", "URLバーへフォーカス" if is_ja else "Focus URL bar"),
            ("Ctrl+F", "ページ内検索" if is_ja else "Find in page"),
            ("Ctrl+Shift+Y", "Tools Hub"),
            ("Ctrl+Alt+H", "VerX Home"),
            ("Ctrl+Alt+L", "リーディングリスト" if is_ja else "Reading list"),
            ("Ctrl+Alt+B", "ベンチマーク" if is_ja else "Benchmark"),
            ("Ctrl+Alt+/", "ヘルプ" if is_ja else "Help"),
            ("F12", "開発者ツール" if is_ja else "Developer tools"),
        ]
        internal_pages = [
            ("verx://home", "統合ホーム" if is_ja else "Unified home"),
            ("verx://help", "ヘルプ" if is_ja else "Help"),
            ("verx://settings", "設定" if is_ja else "Settings"),
            ("verx://bookmarks", "ブックマーク" if is_ja else "Bookmarks"),
            ("verx://history", "履歴" if is_ja else "History"),
            ("verx://downloads", "ダウンロード" if is_ja else "Downloads"),
        ]
        quick_start = [
            "1) Ctrl+L でURLバーへ移動して、キーワードを入力して検索",
            "2) :home でVerX Homeを開き、最近閉じたタブやTab Insightsを確認",
            "3) :workspace-save で作業中タブを保存し、:workspace-open <name> で復元",
            "4) :tabhealth / :tab-cleanup でタブを整理して動作を軽くする",
        ] if is_ja else [
            "1) Press Ctrl+L, type a keyword in the URL bar, and search",
            "2) Open VerX Home with :home and check Recently Closed Tabs / Tab Insights",
            "3) Save your working set with :workspace-save, restore via :workspace-open <name>",
            "4) Use :tabhealth / :tab-cleanup to reduce heavy tabs and improve responsiveness",
        ]
        troubleshooting = [
            ("verx://home が開かない", "URLバーに verx://home をそのまま入力して Enter。先頭の `verx://` を省略しない。"),
            ("最近閉じたタブが空", "新規起動直後は空。通常ページを閉じた後にVerX Homeを再表示して確認。"),
            ("株価ツールが表示されない", ":stock AAPL のようにシンボル指定で実行。ネットワーク制限時は取得失敗する場合あり。"),
            ("動作が重い", ":tabhealth / :readtime で重いタブを特定し、不要タブを整理。"),
        ] if is_ja else [
            ("verx://home does not open", "Type verx://home exactly in the URL bar and press Enter. Do not omit `verx://`."),
            ("Recently Closed Tabs is empty", "It is empty right after launch. Close a normal page tab first, then reopen VerX Home."),
            ("Stock tool shows no data", "Run with a symbol like :stock AAPL. Fetch can fail under restricted network conditions."),
            ("Browser feels slow", "Use :tabhealth / :readtime to find heavy tabs and close unnecessary ones."),
        ]

        def safe(s):
            return html.escape(str(s or ""))

        feature_rows = "".join(
            f"<tr><td>{safe(name)}</td><td>{safe(summary)}</td><td>{safe(howto)}</td></tr>"
            for name, summary, howto in features
        )
        command_tags = "".join(f"<span class='tag'>{safe(c)}</span>" for c in commands)
        prefix_rows = "".join(
            f"<tr><td>{safe(prefix)}</td><td>{safe(desc)}</td></tr>"
            for prefix, desc in search_prefixes
        )
        shortcut_rows = "".join(
            f"<tr><td>{safe(key)}</td><td>{safe(desc)}</td></tr>"
            for key, desc in shortcuts
        )
        internal_page_rows = "".join(
            f"<tr><td><code>{safe(url)}</code></td><td>{safe(desc)}</td></tr>"
            for url, desc in internal_pages
        )
        quick_start_html = "".join(f"<li>{safe(item)}</li>" for item in quick_start)
        troubleshooting_rows = "".join(
            f"<tr><td>{safe(symptom)}</td><td>{safe(solution)}</td></tr>"
            for symptom, solution in troubleshooting
        )

        bg = "#121214" if self.theme == "dark" else "#f5f5f7"
        card = "#1f1f22" if self.theme == "dark" else "#ffffff"
        text = "#f0f0f0" if self.theme == "dark" else "#1c1c1e"
        sub = "#a0a0a0" if self.theme == "dark" else "#6e6e73"
        border = "#303036" if self.theme == "dark" else "#d1d1d6"

        help_html = f"""
        <!doctype html>
        <html>
        <head>
          <meta charset="utf-8" />
          <title>VerX Help</title>
          <style>
            body {{ background:{bg}; color:{text}; font-family:Segoe UI, sans-serif; margin:0; padding:24px; }}
            h1 {{ margin:0 0 6px 0; font-size:34px; }}
            p.sub {{ margin:0 0 16px 0; color:{sub}; }}
            .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:14px; }}
            .card {{ background:{card}; border:1px solid {border}; border-radius:12px; padding:14px; }}
            .searchbar {{ margin:10px 0 14px 0; }}
            .searchbar input {{ width:100%; border:1px solid {border}; background:{card}; color:{text}; border-radius:10px; padding:10px 12px; box-sizing:border-box; }}
            table {{ width:100%; border-collapse:collapse; font-size:13px; }}
            th, td {{ border-bottom:1px solid {border}; padding:8px 6px; text-align:left; vertical-align:top; }}
            th {{ color:{sub}; font-weight:600; }}
            code {{ background:rgba(127,127,127,0.15); border-radius:6px; padding:1px 5px; }}
            .tags {{ display:flex; flex-wrap:wrap; gap:8px; }}
            .tag {{ border:1px solid {border}; border-radius:999px; padding:5px 10px; font-size:12px; color:{text}; }}
            a {{ color:{self.accent_color}; text-decoration:none; }}
            a:hover {{ text-decoration:underline; }}
            .tip {{ font-size:12px; color:{sub}; margin-top:8px; }}
            .card h3 {{ margin-top:0; }}
            #helpNoResult {{ display:none; border:1px dashed {border}; border-radius:12px; padding:12px; color:{sub}; margin-bottom:12px; }}
            ol {{ margin:0; padding-left:20px; }}
            li {{ margin:6px 0; }}
          </style>
        </head>
        <body>
          <h1>{safe(help_ui['title'])}</h1>
          <p class="sub">{safe(help_ui['subtitle'])}</p>
          <div class="searchbar">
            <input id="helpSearch" type="text" placeholder="{safe(help_ui['search_placeholder'])}" />
          </div>
          <div id="helpNoResult">{safe(help_ui['no_result'])}</div>
          <div class="grid">
            <div class="card help-card">
              <h3>{safe(help_ui['card_features'])}</h3>
              <table>
                <thead><tr><th>{safe(help_ui['th_category'])}</th><th>{safe(help_ui['th_contents'])}</th><th>{safe(help_ui['th_usage'])}</th></tr></thead>
                <tbody>{feature_rows}</tbody>
              </table>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_commands'])}</h3>
              <div class="tags">{command_tags}</div>
              <p class="tip">{safe(help_ui['tip_command'])}</p>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_shortcuts'])}</h3>
              <table>
                <thead><tr><th>{safe(help_ui['th_key'])}</th><th>{safe(help_ui['th_feature'])}</th></tr></thead>
                <tbody>{shortcut_rows}</tbody>
              </table>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_prefixes'])}</h3>
              <table>
                <thead><tr><th>{safe(help_ui['th_input'])}</th><th>{safe(help_ui['th_action'])}</th></tr></thead>
                <tbody>{prefix_rows}</tbody>
              </table>
              <p class="tip">{safe(help_ui['tip_prefix'])}</p>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_internal'])}</h3>
              <table>
                <thead><tr><th>{safe(help_ui['th_url'])}</th><th>{safe(help_ui['th_description'])}</th></tr></thead>
                <tbody>{internal_page_rows}</tbody>
              </table>
              <p class="tip">{safe(help_ui['tip_internal'])}</p>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_quick_start'])}</h3>
              <ol>{quick_start_html}</ol>
            </div>
            <div class="card help-card">
              <h3>{safe(help_ui['card_troubleshoot'])}</h3>
              <table>
                <thead><tr><th>{safe(help_ui['th_symptom'])}</th><th>{safe(help_ui['th_checkpoint'])}</th></tr></thead>
                <tbody>{troubleshooting_rows}</tbody>
              </table>
            </div>
          </div>
          <script>
            (function() {{
              const input = document.getElementById('helpSearch');
              if (!input) return;
              const rows = Array.from(document.querySelectorAll('table tbody tr'));
              const tags = Array.from(document.querySelectorAll('.tag'));
              const cards = Array.from(document.querySelectorAll('.help-card'));
              const noResult = document.getElementById('helpNoResult');
              const lower = (s) => String(s || '').toLowerCase();
              const rowText = rows.map(r => lower(r.textContent));
              const tagText = tags.map(t => lower(t.textContent));
              const cardText = cards.map(c => lower(c.textContent));
              function filter() {{
                const q = lower(input.value).trim();
                rows.forEach((r, i) => {{
                  r.style.display = (!q || rowText[i].includes(q)) ? '' : 'none';
                }});
                tags.forEach((t, i) => {{
                  t.style.display = (!q || tagText[i].includes(q)) ? '' : 'none';
                }});
                cards.forEach((c, i) => {{
                  c.style.display = (!q || cardText[i].includes(q)) ? '' : 'none';
                }});
                const visibleCardCount = cards.filter(c => c.style.display !== 'none').length;
                if (noResult) {{
                  noResult.style.display = (q && visibleCardCount === 0) ? 'block' : 'none';
                }}
              }}
              input.addEventListener('input', filter);
            }})();
          </script>
        </body>
        </html>
        """
        browser = self._make_browser(is_private=False)
        browser.setHtml(help_html, QUrl("verx://help"))
        i = self.tabs.addTab(browser, localize_text_value("ヘルプ", self.language))
        self.tabs.setCurrentIndex(i)
        self._connect_browser_signals(browser, track_history=False)
        self.save_session(dirty=True)

    def _is_verx_home_url(self, qurl):
        if not isinstance(qurl, QUrl):
            return False
        return qurl.scheme() == "verx" and qurl.host() == "home"

    def _is_verx_help_url(self, qurl):
        if not isinstance(qurl, QUrl):
            return False
        return qurl.scheme() == "verx" and qurl.host() == "help"

    def open_dashboard_tab(self):
        self.open_verx_home()

    def copy_page_url(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        url = browser.url().toString()
        if not url:
            return
        QApplication.clipboard().setText(url)
        self.status_bar.showMessage("ページURLをコピーしました", 2000)

    def copy_page_title_and_url(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = browser.page().title() or "Untitled"
        url = browser.url().toString()
        if not url:
            return
        text = f"{title}\n{url}"
        QApplication.clipboard().setText(text)
        self.status_bar.showMessage("タイトル + URLをコピーしました", 2000)

    def save_current_page_html(self):
        if not self.require_tool_feature('page_export', "ページ出力機能"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = self._safe_filename(browser.page().title() or "page")
        default_name = f"{title}-{datetime.now().strftime('%Y%m%d%H%M%S')}.html"
        downloads_path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(downloads_path, default_name)
        save_path, _ = QFileDialog.getSaveFileName(
            self, "HTMLとして保存", default_path, "HTML Files (*.html);;All Files (*)"
        )
        if not save_path:
            return
        if not save_path.lower().endswith(".html"):
            save_path += ".html"

        def on_html_ready(page_html, path=save_path):
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(page_html)
                self.status_bar.showMessage(f"HTML保存: {path}", 3000)
            except IOError as e:
                QMessageBox.warning(self, "保存エラー", f"HTMLの保存に失敗しました:\n{e}")

        browser.page().toHtml(on_html_ready)

    def save_current_page_pdf(self):
        if not self.require_tool_feature('page_export', "ページ出力機能"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = self._safe_filename(browser.page().title() or "page")
        default_name = f"{title}-{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
        downloads_path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(downloads_path, default_name)
        save_path, _ = QFileDialog.getSaveFileName(
            self, "PDFとして保存", default_path, "PDF Files (*.pdf)"
        )
        if not save_path:
            return
        if not save_path.lower().endswith(".pdf"):
            save_path += ".pdf"
        browser.page().printToPdf(save_path)
        self.status_bar.showMessage(f"PDF出力開始: {save_path}", 3000)

    def reload_all_tabs(self):
        if not self.require_tool_feature('bulk_tab_tools', "一括タブ機能"):
            return
        count = 0
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if browser:
                browser.reload()
                count += 1
        self.status_bar.showMessage(f"{count}個のタブを再読み込みしました", 2000)

    def mute_all_tabs(self):
        if not self.require_tool_feature('bulk_tab_tools', "一括タブ機能"):
            return
        count = 0
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if browser and not browser.page().isAudioMuted():
                browser.page().setAudioMuted(True)
                count += 1
        self.status_bar.showMessage(f"{count}個のタブをミュートしました", 2000)

    def unmute_all_tabs(self):
        if not self.require_tool_feature('bulk_tab_tools', "一括タブ機能"):
            return
        count = 0
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if browser and browser.page().isAudioMuted():
                browser.page().setAudioMuted(False)
                count += 1
        self.status_bar.showMessage(f"{count}個のタブのミュートを解除しました", 2000)

    def show_url_command_help(self):
        is_ja = str(self.language or "ja").lower().startswith("ja")
        help_header = "URLバーコマンド\n\n" if is_ja else "URL Bar Commands\n\n"
        help_text = help_header + (
            ":help\n"
            ":guide\n"
            ":api / :ext / :ext-reload / :ext-list / :ext-manage\n"
            ":tools / :notes / :downloads / :downloads-clear / :downloads-clear-completed / :downloads-clear-failed / :downloads-retry-failed\n"
            ":downloads-filter <all|active|completed|failed|cancelled> / :downloads-search <query> / :downloads-filter-reset / :downloads-summary\n"
            ":dashboard / :home / :home-customize / :palette\n"
            ":workspace (管理) / :workspace-save\n"
            ":workspace-open <name>\n"
            ":group list / :group set <name> [#hex] / :group clear\n"
            ":reading / :read-later\n"
            ":download-sort\n"
            ":benchmark\n"
            ":stock [symbol]\n"
            ":update\n"
            ":bulkopen\n"
            ":tabhealth\n"
            ":readtime\n"
            ":reader / :snapshot / :snapshot-diff / :snapshot-refresh / :snapshots\n"
            ":reloadall / :muteall / :unmuteall / :mute\n"
            ":dup / :closeleft / :closeright / :closeothers\n"
            ":site-save / :site-clear / :site-notify on|off / :site-permissions / :site-rules\n"
            ":rule list / :rule set <domain> <mute|reader|split> <on|off> / :rule delete <domain>\n"
            ":workspace (管理) / :workspace-save / :workspace-smart / :workspace-last\n"
            ":tabsleep on|off / :tabsleep-min <2-240> / :tabsleep-pin on|off / :tabsleep-now / :tabsleep-list / :tabwake / :tabwake-all\n"
            ":split / :split on|off / :split-open <url> / :split-orient <v|h>\n"
            ":profile / :profile list / :profile switch <name> / :profile add <name> / :profile delete <name>\n"
            ":ua / :ua list / :ua set <mode>|custom <ua> / :ua reset\n"
            ":yt <query> / :wiki <query> / :gh <query>\n"
            ":ytdiag\n"
            ":new <url> / :private <url>\n"
            ":calc <expr> / :zoom in|out|reset|<percent>\n"
            ":randpw [len] / :hash <text>\n"
            ":bookmark-random / :today\n"
            ":tab-cleanup / :tab-roulette / :focus\n"
            ":session-report\n"
            ":export-data [all|history|bookmarks|reading|workspaces|snapshots|settings] / :export-open-dir\n"
            ":bookmark / :bookmarks / :history / :tabman\n"
            ":history-dedupe / :history-clear-domain <domain|current>\n"
            ":copyurl / :copytitleurl / :copymd\n"
            ":savehtml / :savepdf"
        )
        QMessageBox.information(self, "URLコマンド" if is_ja else "URL Commands", help_text)

    def _evaluate_math_expression(self, expr):
        operators = {
            ast.Add: lambda a, b: a + b,
            ast.Sub: lambda a, b: a - b,
            ast.Mult: lambda a, b: a * b,
            ast.Div: lambda a, b: a / b,
            ast.Pow: lambda a, b: a ** b,
            ast.Mod: lambda a, b: a % b,
            ast.FloorDiv: lambda a, b: a // b,
            ast.USub: lambda a: -a,
            ast.UAdd: lambda a: a,
        }

        def eval_node(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return node.value
            if isinstance(node, ast.BinOp) and type(node.op) in operators:
                return operators[type(node.op)](eval_node(node.left), eval_node(node.right))
            if isinstance(node, ast.UnaryOp) and type(node.op) in operators:
                return operators[type(node.op)](eval_node(node.operand))
            raise ValueError("Invalid expression")

        parsed = ast.parse(expr, mode='eval')
        return eval_node(parsed.body)

    def _show_youtube_live_diagnostics(self):
        browser = self.tabs.currentWidget()
        if not browser:
            self.status_bar.showMessage("診断対象のタブがありません", 2500)
            return
        js = r"""
(() => {
  const v = document.createElement('video');
  const can = (t) => (v.canPlayType(t) || '');
  const mse = !!window.MediaSource;
  const ms = (t) => {
    try { return (!!window.MediaSource && MediaSource.isTypeSupported(t)); }
    catch (_) { return false; }
  };
  const pr = (window.ytInitialPlayerResponse || null);
  const sd = (pr && pr.streamingData) ? pr.streamingData : {};
  const vd = (pr && pr.videoDetails) ? pr.videoDetails : {};
  const pfr = (pr && pr.playabilityStatus) ? pr.playabilityStatus : {};
  const f = Array.isArray(sd.formats) ? sd.formats : [];
  const af = Array.isArray(sd.adaptiveFormats) ? sd.adaptiveFormats : [];
  const all = f.concat(af);
  const items = all.slice(0, 120).map(x => ({
    itag: x && x.itag,
    mimeType: (x && x.mimeType) ? String(x.mimeType) : "",
    qualityLabel: (x && x.qualityLabel) ? String(x.qualityLabel) : "",
  }));
  const mt = items.map(x => (x.mimeType || "").toLowerCase());
  const hasCodec = (needle) => mt.some(s => s.includes(needle));
  const hasH264 = hasCodec("avc1");
  const hasVp9 = hasCodec("vp9");
  const hasAv1 = hasCodec("av01");
  const hasAac = hasCodec("mp4a");
  const hasOpus = hasCodec("opus");

  const out = {
    url: location.href || "",
    ua: navigator.userAgent || "",
    mse: mse,
    h264_can: can('video/mp4; codecs="avc1.42E01E"'),
    h264_mse: ms('video/mp4; codecs="avc1.42E01E,mp4a.40.2"'),
    vp9_can: can('video/webm; codecs="vp9"'),
    vp9_mse: ms('video/webm; codecs="vp9,opus"'),
    av1_can: can('video/mp4; codecs="av01.0.05M.08"'),
    av1_mse: ms('video/mp4; codecs="av01.0.05M.08,mp4a.40.2"'),
    hevc_can: can('video/mp4; codecs="hvc1.1.6.L93.B0"'),
    hevc_mse: ms('video/mp4; codecs="hvc1.1.6.L93.B0,mp4a.40.2"'),
    eme: !!window.navigator.requestMediaKeySystemAccess,
    video_id: vd.videoId || "",
    is_live: !!(vd.isLiveContent),
    playability_status: pfr.status || "",
    playability_reason: pfr.reason || "",
    stream_format_count: items.length,
    stream_has_h264: hasH264,
    stream_has_vp9: hasVp9,
    stream_has_av1: hasAv1,
    stream_has_aac: hasAac,
    stream_has_opus: hasOpus,
    stream_samples: items.slice(0, 12),
  };
  return JSON.stringify(out);
})();
"""

        def _on_result(result):
            try:
                if isinstance(result, str):
                    result = json.loads(result)
            except Exception:
                pass
            if not isinstance(result, dict):
                QMessageBox.warning(
                    self,
                    "YouTube Live診断",
                    "診断結果の取得に失敗しました。\nページ読み込み完了後にもう一度 :ytdiag を実行してください。"
                )
                return
            mse = bool(result.get("mse", False))
            h264 = bool(result.get("h264_mse", False)) or str(result.get("h264_can", "")).lower() in ("maybe", "probably")
            vp9 = bool(result.get("vp9_mse", False)) or str(result.get("vp9_can", "")).lower() in ("maybe", "probably")
            av1 = bool(result.get("av1_mse", False)) or str(result.get("av1_can", "")).lower() in ("maybe", "probably")
            stream_h264 = bool(result.get("stream_has_h264", False))
            stream_vp9 = bool(result.get("stream_has_vp9", False))
            stream_av1 = bool(result.get("stream_has_av1", False))
            probable = []
            if not mse:
                probable.append("MSE(MediaSource)未対応のためライブ再生不可")
            if not (h264 or vp9 or av1):
                probable.append("主要コーデック(H.264/VP9/AV1)が利用不可の可能性")
            if mse and (not h264) and stream_h264 and (not stream_vp9) and (not stream_av1):
                probable.append("この配信はH.264系中心だが、ブラウザ側H.264デコード非対応の可能性")
            if str(result.get("playability_status", "")).upper() not in ("", "OK"):
                probable.append(f"YouTube側再生状態: {result.get('playability_status', '')} / {result.get('playability_reason', '')}")
            if not probable:
                probable.append("ブラウザ機能上は再生可能。ネットワーク/サイト制限/アカウント要因を確認")
            lines = [
                f"URL: {result.get('url', '')}",
                f"videoId: {result.get('video_id', '')}",
                f"isLive: {bool(result.get('is_live', False))}",
                f"MSE: {mse}",
                f"H264: can={result.get('h264_can', '')}, mse={result.get('h264_mse', False)}",
                f"VP9:  can={result.get('vp9_can', '')}, mse={result.get('vp9_mse', False)}",
                f"AV1:  can={result.get('av1_can', '')}, mse={result.get('av1_mse', False)}",
                f"HEVC: can={result.get('hevc_can', '')}, mse={result.get('hevc_mse', False)}",
                f"EME: {bool(result.get('eme', False))}",
                f"stream formats: {int(result.get('stream_format_count', 0) or 0)}",
                f"stream codecs: h264={stream_h264}, vp9={stream_vp9}, av1={stream_av1}, aac={bool(result.get('stream_has_aac', False))}, opus={bool(result.get('stream_has_opus', False))}",
                f"playability: {result.get('playability_status', '')} {result.get('playability_reason', '')}".strip(),
                "",
                "推定原因:",
                *[f"- {p}" for p in probable],
                "",
                "stream sample:",
            ]
            for sample in (result.get("stream_samples", []) or [])[:8]:
                if isinstance(sample, dict):
                    lines.append(
                        f"- itag={sample.get('itag', '')} {sample.get('qualityLabel', '')} {sample.get('mimeType', '')}"
                    )
            QMessageBox.information(self, "YouTube Live診断", "\n".join(lines))

        try:
            browser.page().runJavaScript(js, _on_result)
        except Exception as e:
            QMessageBox.warning(self, "YouTube Live診断", f"診断実行に失敗しました。\n{e}")

    def execute_url_command(self, text):
        if not text:
            return False
        if not (text.startswith(":") or text.startswith("!")):
            return False
        if not self.require_tool_feature('url_commands', "URLコマンド"):
            return True
        cmdline = text[1:].strip()
        if not cmdline:
            self.show_url_command_help()
            return True
        parts = cmdline.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in ("help", "?"):
            self.show_url_command_help()
            return True
        if cmd in ("commands", "cmdhelp"):
            self.show_url_command_help()
            return True
        if cmd in ("shortcuts", "keys"):
            self.show_shortcuts_dialog()
            return True
        if cmd in ("guide", "manual", "help-center"):
            self.open_verx_help()
            return True
        if cmd in ("api", "ext", "extensions"):
            self.open_verx_api_home()
            return True
        if cmd in ("ext-reload", "api-reload", "reload-ext"):
            self.reload_verx_extensions(show_status=True)
            return True
        if cmd in ("ext-list", "api-list"):
            if not self.verx_api.extensions:
                self.status_bar.showMessage("VerX-API: 読み込み済み拡張はありません", 3500)
            else:
                self.status_bar.showMessage("VerX-API: " + ", ".join(sorted(self.verx_api.extensions.keys())), 5000)
            return True
        if cmd in ("ext-manage", "api-manage", "extmgr"):
            self.open_extension_manager_dialog()
            return True
        if cmd == "tools":
            self.open_tools_panel()
            return True
        if cmd in ("profile", "profiles", "pf"):
            raw = arg.strip()
            if not raw:
                self.status_bar.showMessage(f"Active profile: {self.active_profile_name}", 3000)
                return True
            if raw in ("list", "ls"):
                self.status_bar.showMessage("Profiles: " + ", ".join(self.available_profiles), 5000)
                return True
            if raw.startswith("switch "):
                self.switch_profile(raw[7:].strip(), recreate_tabs=True)
                return True
            if raw.startswith("add "):
                self.create_profile(raw[4:].strip())
                return True
            if raw.startswith("delete "):
                self.delete_profile(raw[7:].strip())
                return True
            if raw in ("manage", "ui"):
                self.open_profile_manager_dialog()
                return True
            self.status_bar.showMessage("Usage: :profile [list|switch <name>|add <name>|delete <name>|manage]", 4500)
            return True
        if cmd in ("rule", "rules", "automation"):
            raw = arg.strip()
            if not raw or raw in ("list", "ls"):
                if not self.site_automation_rules:
                    self.status_bar.showMessage("Automation rules: (none)", 3500)
                else:
                    lines = []
                    for host in sorted(self.site_automation_rules.keys()):
                        rule = self.site_automation_rules.get(host, {})
                        tags = []
                        if bool(rule.get("mute", False)):
                            tags.append("mute")
                        if bool(rule.get("reader", False)):
                            tags.append("reader")
                        if bool(rule.get("split", False)):
                            tags.append("split")
                        lines.append(f"{host}={'/'.join(tags) if tags else 'none'}")
                    self.status_bar.showMessage("Automation: " + " | ".join(lines[:6]), 6000)
                return True
            if raw.startswith("set "):
                parts = raw.split()
                if len(parts) != 5:
                    self.status_bar.showMessage("Usage: :rule set <domain> <mute|reader|split> <on|off>", 4200)
                    return True
                _, host, key, val = parts
                enabled = val.lower() in ("on", "true", "1", "allow", "enable")
                self.set_automation_rule(host, key.lower(), enabled)
                return True
            if raw.startswith("delete "):
                host = raw[7:].strip()
                self.delete_automation_rule(host)
                return True
            if raw in ("manage", "ui"):
                self.open_automation_rules_dialog()
                return True
            self.status_bar.showMessage("Usage: :rule list | :rule set <domain> <mute|reader|split> <on|off> | :rule delete <domain>", 5000)
            return True
        if cmd in ("site-permissions", "siteperm", "permissions"):
            self.open_site_permissions_dialog()
            return True
        if cmd in ("site-rules", "siterules", "rule-center", "site-center"):
            self.open_site_rule_panel()
            return True
        if cmd in ("tabsleep", "sleep-tabs"):
            v = arg.strip().lower()
            if v in ("on", "true", "1", "enable"):
                self.set_tab_sleep_enabled(True)
                return True
            if v in ("off", "false", "0", "disable"):
                self.set_tab_sleep_enabled(False)
                return True
            self.status_bar.showMessage("Usage: :tabsleep on|off", 3000)
            return True
        if cmd in ("tabsleep-min", "sleep-min"):
            self.set_tab_sleep_minutes(arg.strip())
            return True
        if cmd in ("tabsleep-pin", "sleep-pin"):
            v = arg.strip().lower()
            if v in ("on", "true", "1", "enable"):
                self.set_tab_sleep_exclude_pinned(True)
                return True
            if v in ("off", "false", "0", "disable"):
                self.set_tab_sleep_exclude_pinned(False)
                return True
            self.status_bar.showMessage("Usage: :tabsleep-pin on|off", 3000)
            return True
        if cmd in ("tabsleep-now", "sleep-now"):
            self.sleep_tab_at_index(self.tabs.currentIndex())
            return True
        if cmd in ("tabsleep-list", "sleep-list", "tabsleep-manage"):
            self.show_sleeping_tabs_dialog()
            return True
        if cmd in ("tabwake", "wake-tab", "tabsleep-wake"):
            self.wake_tab_at_index(self.tabs.currentIndex())
            return True
        if cmd in ("tabwake-all", "wake-all-tabs"):
            self.wake_all_sleeping_tabs()
            return True
        if cmd == "split":
            v = arg.strip().lower()
            if not v:
                self.toggle_split_view()
                return True
            if v in ("on", "1", "true", "enable"):
                self.set_split_view_enabled(True)
                return True
            if v in ("off", "0", "false", "disable"):
                self.set_split_view_enabled(False)
                return True
            self.status_bar.showMessage("Usage: :split [on|off]", 3000)
            return True
        if cmd in ("split-open", "splitopen"):
            self.open_url_in_split_view(arg)
            return True
        if cmd in ("split-orient", "splitorient"):
            self.set_split_view_orientation(arg)
            return True
        if cmd == "notes":
            self.side_panel_visible = True
            self.side_panel.show()
            self.splitter.setSizes([900, 300])
            self.side_panel.panel_tabs.setCurrentWidget(self.side_panel.notes_panel)
            return True
        if cmd == "downloads":
            self.toggle_downloads_panel()
            return True
        if cmd in ("downloads-clear", "dl-clear"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                self.side_panel.download_panel.clear_all()
                self.status_bar.showMessage("ダウンロード履歴をクリアしました", 2500)
            return True
        if cmd in ("downloads-clear-completed", "dl-clear-done"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                removed = self.side_panel.download_panel._remove_items_by_status({"completed"})
                self.status_bar.showMessage(f"完了ダウンロードを{removed}件削除しました", 2500)
            return True
        if cmd in ("downloads-clear-failed", "dl-clear-failed"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                removed = self.side_panel.download_panel._remove_items_by_status({"failed", "cancelled"})
                self.status_bar.showMessage(f"失敗/中断ダウンロードを{removed}件削除しました", 2500)
            return True
        if cmd in ("downloads-retry-failed", "dl-retry-failed"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                self.toggle_downloads_panel()
                retried = self.side_panel.download_panel.retry_failed_items(show_message=False)
                if retried > 0:
                    self.status_bar.showMessage(f"{retried}件の失敗ダウンロードを再試行しました", 3000)
                else:
                    self.status_bar.showMessage("再試行できる失敗ダウンロードはありません", 3000)
            return True
        if cmd in ("downloads-filter", "dl-filter"):
            if not arg:
                self.status_bar.showMessage("Usage: :downloads-filter <all|active|completed|failed|cancelled>", 3500)
                return True
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                self.toggle_downloads_panel()
                ok = self.side_panel.download_panel.set_filter_mode(arg)
                if ok:
                    self.status_bar.showMessage(f"ダウンロード表示フィルタ: {arg}", 2500)
                else:
                    self.status_bar.showMessage("無効なフィルタです: all|active|completed|failed|cancelled", 3500)
            return True
        if cmd in ("downloads-search", "dl-search"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                self.toggle_downloads_panel()
                self.side_panel.download_panel.set_search_query(arg)
                self.status_bar.showMessage("ダウンロード検索条件を更新しました", 2500)
            return True
        if cmd in ("downloads-filter-reset", "dl-filter-reset"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                self.toggle_downloads_panel()
                self.side_panel.download_panel.reset_filter()
                self.status_bar.showMessage("ダウンロード表示フィルタをリセットしました", 2500)
            return True
        if cmd in ("downloads-summary", "dl-summary"):
            if hasattr(self, "side_panel") and hasattr(self.side_panel, "download_panel"):
                summary = self.side_panel.download_panel.summary()
                self.status_bar.showMessage(
                    f"DL total={summary.get('total', 0)} active={summary.get('active', 0)} done={summary.get('completed', 0)} failed={summary.get('failed', 0)} cancelled={summary.get('cancelled', 0)}",
                    4500
                )
            return True
        if cmd == "dashboard":
            self.open_dashboard_tab()
            return True
        if cmd == "home":
            self.open_verx_home()
            return True
        if cmd in ("home-customize", "homecfg"):
            self.customize_verx_home()
            return True
        if cmd in ("palette", "cmd"):
            self.open_command_palette()
            return True
        if cmd in ("reading", "reading-list", "readlist"):
            self.show_reading_list_dialog()
            return True
        if cmd in ("read-later", "readlater"):
            self.add_current_to_reading_list()
            return True
        if cmd in ("download-sort", "dlsort"):
            self.configure_download_auto_sort()
            return True
        if cmd in ("benchmark", "bench"):
            self.open_benchmark_dialog()
            return True
        if cmd == "stock":
            self.open_stock_quotes_tool(arg)
            return True
        if cmd in ("update", "updates", "check-update"):
            self.check_for_updates(manual=True)
            return True
        if cmd in ("bulkopen", "bulk-open", "openmany"):
            self.open_bulk_url_dialog()
            return True
        if cmd in ("tabhealth", "tab-health"):
            self.show_tab_health_report()
            return True
        if cmd in ("readtime", "read-time"):
            self.analyze_current_page_read_time()
            return True
        if cmd in ("workspace", "ws"):
            self.show_workspace_manager_dialog()
            return True
        if cmd in ("workspace-save", "wssave"):
            self.save_current_as_workspace()
            return True
        if cmd in ("workspace-smart", "wssmart"):
            self.save_current_as_workspace(use_smart_name=True)
            return True
        if cmd in ("workspace-last", "ws-last", "workspace-resume"):
            self.resume_last_workspace()
            return True
        if cmd == "workspace-open":
            if arg:
                self.open_workspace(arg, append=False)
            else:
                self.show_workspace_manager_dialog()
            return True
        if cmd in ("group", "tab-group", "tabgroup"):
            raw = arg.strip()
            if not raw or raw in ("list", "ls"):
                if not self.tab_groups:
                    self.status_bar.showMessage("Tab groups: (none)", 3200)
                else:
                    parts = []
                    for name in sorted(self.tab_groups.keys()):
                        color = self.tab_groups.get(name, {}).get("color", "#6ea8ff")
                        count = sum(1 for g in self.tab_group_assignments.values() if g == name)
                        parts.append(f"{name}({count},{color})")
                    self.status_bar.showMessage("Tab groups: " + " | ".join(parts[:8]), 5000)
                return True
            if raw.startswith("set "):
                payload = raw[4:].strip()
                if not payload:
                    self.status_bar.showMessage("Usage: :group set <name> [#hex]", 3200)
                    return True
                pieces = payload.split()
                name = pieces[0]
                color = pieces[1] if len(pieces) > 1 else "#6ea8ff"
                idx = self.tabs.currentIndex()
                if self._set_tab_group_for_index(idx, name, color):
                    self.status_bar.showMessage(f"タブグループ設定: {self._tab_group_for_index(idx)}", 2800)
                return True
            if raw in ("clear", "unset", "remove"):
                if self._clear_tab_group_for_index(self.tabs.currentIndex()):
                    self._cleanup_unused_tab_groups()
                    self.status_bar.showMessage("タブグループを解除しました", 2500)
                else:
                    self.status_bar.showMessage("現在タブにグループ設定はありません", 2500)
                return True
            self.status_bar.showMessage("Usage: :group list | :group set <name> [#hex] | :group clear", 4500)
            return True
        if cmd == "reader":
            self.toggle_reader_mode()
            return True
        if cmd == "snapshot":
            self.capture_page_snapshot()
            return True
        if cmd in ("snapshot-diff", "snapdiff"):
            if self.page_snapshots:
                self.show_snapshot_diff_dialog(snapshot_index=len(self.page_snapshots) - 1)
            else:
                self.status_bar.showMessage("比較できるスナップショットがありません", 2500)
            return True
        if cmd in ("snapshot-refresh", "snapshot-watch", "snaprefresh"):
            self.capture_page_snapshot(compare_existing=True, notify_with_dialog=True)
            return True
        if cmd == "snapshots":
            self.show_snapshot_dialog()
            return True
        if cmd in ("reloadall", "ra"):
            self.reload_all_tabs()
            return True
        if cmd == "dup":
            self.duplicate_current_tab()
            return True
        if cmd == "closeleft":
            self.close_tabs_to_left(self.tabs.currentIndex())
            return True
        if cmd in ("closeright", "cright"):
            self.close_tabs_to_right(self.tabs.currentIndex())
            return True
        if cmd in ("closeothers", "conly"):
            self.close_other_tabs(self.tabs.currentIndex())
            return True
        if cmd == "muteall":
            self.mute_all_tabs()
            return True
        if cmd == "unmuteall":
            self.unmute_all_tabs()
            return True
        if cmd == "mute":
            browser = self.tabs.currentWidget()
            if browser:
                now_muted = not browser.page().isAudioMuted()
                browser.page().setAudioMuted(now_muted)
                self.status_bar.showMessage("現在タブをミュート" if now_muted else "現在タブのミュート解除", 2000)
            return True
        if cmd == "yt" and arg:
            self.add_new_tab(QUrl(f"https://www.youtube.com/results?search_query={quote_plus(arg)}"), "YouTube")
            return True
        if cmd in ("ytdiag", "youtube-diag"):
            self._show_youtube_live_diagnostics()
            return True
        if cmd == "wiki" and arg:
            self.add_new_tab(QUrl(f"https://en.wikipedia.org/wiki/Special:Search?search={quote_plus(arg)}"), "Wikipedia")
            return True
        if cmd == "gh" and arg:
            self.add_new_tab(QUrl(f"https://github.com/search?q={quote_plus(arg)}"), "GitHub")
            return True
        if cmd == "new":
            self.add_new_tab(QUrl.fromUserInput(arg) if arg else QUrl(self.new_tab_url))
            return True
        if cmd == "private":
            self.add_private_tab(QUrl.fromUserInput(arg) if arg else QUrl(self.new_tab_url))
            return True
        if cmd == "calc" and arg:
            try:
                result = self._evaluate_math_expression(arg)
                self.status_bar.showMessage(f"計算: {arg} = {result}", 5000)
                self.url_bar.setText(str(result))
            except Exception as e:
                self.status_bar.showMessage(f"計算エラー: {e}", 5000)
            return True
        if cmd == "zoom":
            v = arg.strip().lower()
            if v in ("in", "+"):
                self.zoom_in()
                return True
            if v in ("out", "-"):
                self.zoom_out()
                return True
            if v in ("reset", "100"):
                self.reset_zoom()
                return True
            try:
                percent = float(v.replace("%", ""))
                browser = self.tabs.currentWidget()
                if browser:
                    factor = max(25.0, min(percent, 500.0)) / 100.0
                    browser.setZoomFactor(factor)
                    self.update_zoom_label(browser)
                return True
            except ValueError:
                self.status_bar.showMessage("Usage: :zoom in|out|reset|<percent>", 3000)
                return True
        if cmd == "randpw":
            try:
                length = int(arg) if arg else 20
            except ValueError:
                length = 20
            length = max(8, min(length, 128))
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+[]{};:,.?"
            password = "".join(random.choice(alphabet) for _ in range(length))
            QApplication.clipboard().setText(password)
            self.url_bar.setText(password)
            self.status_bar.showMessage(f"ランダムパスワードを生成してコピーしました (len={length})", 3000)
            return True
        if cmd == "hash" and arg:
            digest = hashlib.sha256(arg.encode("utf-8")).hexdigest()
            QApplication.clipboard().setText(digest)
            self.url_bar.setText(digest)
            self.status_bar.showMessage("SHA256を生成してコピーしました", 3000)
            return True
        if cmd == "bookmark-random":
            self.open_random_bookmark()
            return True
        if cmd in ("tab-cleanup", "cleanup-tabs"):
            self.cleanup_duplicate_tabs()
            return True
        if cmd in ("tab-roulette", "roulette"):
            self.tab_roulette()
            return True
        if cmd in ("focus", "focus-mode"):
            self.enter_focus_mode()
            return True
        if cmd in ("session-report", "insight"):
            self.show_session_insight_report()
            return True
        if cmd in ("export-data", "backup"):
            scope_text = arg.strip() if arg else "all"
            try:
                save_path, scope = self.export_user_data_snapshot(scope_text)
                if not save_path:
                    self.status_bar.showMessage(
                        "Usage: :export-data [all|history|bookmarks|reading|workspaces|snapshots|settings]",
                        4500,
                    )
                    return True
                QApplication.clipboard().setText(save_path)
                self.status_bar.showMessage(
                    f"データエクスポート完了 ({scope}) : {save_path}",
                    5000,
                )
            except Exception as e:
                self.status_bar.showMessage(f"エクスポート失敗: {e}", 5000)
            return True
        if cmd in ("export-open-dir", "backup-dir"):
            export_dir = self._default_export_root_dir()
            opened = False
            try:
                opened = bool(QDesktopServices.openUrl(QUrl.fromLocalFile(export_dir)))
            except Exception:
                opened = False
            if opened:
                self.status_bar.showMessage(f"エクスポートフォルダを開きました: {export_dir}", 3500)
            else:
                self.status_bar.showMessage(f"エクスポートフォルダ: {export_dir}", 3500)
            return True
        if self.verx_api.execute_command(cmd, arg):
            return True
        if cmd == "today":
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            QApplication.clipboard().setText(now)
            self.url_bar.setText(now)
            self.status_bar.showMessage("現在日時をコピーしました", 2500)
            return True
        if cmd == "bookmark":
            self.add_bookmark()
            return True
        if cmd in ("bookmarks", "bookmark-manage", "bkm"):
            self.show_bookmark_manager_dialog()
            return True
        if cmd == "history":
            self.show_history_dialog()
            return True
        if cmd in ("history-dedupe", "hist-dedupe"):
            removed = self.dedupe_history_entries()
            self.status_bar.showMessage(f"履歴の重複を{removed}件整理しました", 2500)
            return True
        if cmd in ("history-clear-domain", "hist-clear-domain"):
            if not arg:
                self.status_bar.showMessage("Usage: :history-clear-domain <domain|current>", 3000)
                return True
            removed, target = self.clear_history_for_domain(arg)
            if target:
                self.status_bar.showMessage(f"{target} の履歴を{removed}件削除しました", 3000)
            else:
                self.status_bar.showMessage("削除対象ドメインを解決できませんでした", 3000)
            return True
        if cmd == "tabman":
            self.show_tab_manager_dialog()
            return True
        if cmd == "copyurl":
            self.copy_page_url()
            return True
        if cmd == "copytitleurl":
            self.copy_page_title_and_url()
            return True
        if cmd in ("copymd", "md"):
            self.copy_page_markdown_link()
            return True
        if cmd == "savehtml":
            self.save_current_page_html()
            return True
        if cmd == "savepdf":
            self.save_current_page_pdf()
            return True
        if cmd == "site-save":
            self.save_current_site_preferences()
            return True
        if cmd == "site-clear":
            self.clear_current_site_preferences()
            return True
        if cmd == "site-notify":
            v = arg.strip().lower()
            if v in ("on", "allow", "true", "1"):
                self.set_current_site_notifications(True)
                return True
            if v in ("off", "block", "false", "0"):
                self.set_current_site_notifications(False)
                return True
            self.status_bar.showMessage("Usage: :site-notify on|off", 3000)
            return True
        if cmd in ("ua", "user-agent", "useragent"):
            raw = str(arg or "").strip()
            if not raw:
                mode = normalize_user_agent_mode(self.user_agent_mode)
                label = self._display_name_for_user_agent_mode(mode)
                ua_value = self.resolve_user_agent()
                ua_preview = (ua_value[:100] + "...") if len(ua_value) > 100 else ua_value
                self.status_bar.showMessage(f"UA: {label} | {ua_preview}", 5000)
                return True
            if raw.lower() in ("list", "ls"):
                lines = ["利用可能なUser-Agentモード:"]
                for key, pair in USER_AGENT_PRESETS.items():
                    lines.append(f"- {key}: {pair[0]}")
                lines.append("")
                lines.append("例:")
                lines.append(":ua set firefox_147_windows")
                lines.append(":ua set custom Mozilla/5.0 ...")
                QMessageBox.information(self, "User-Agentモード", "\n".join(lines))
                return True
            if raw.lower() in ("reset", "default"):
                ok, message = self._set_user_agent_mode_from_command("default")
                self.status_bar.showMessage(message, 3500)
                return True
            if raw.lower().startswith("set "):
                payload = raw[4:].strip()
                if not payload:
                    self.status_bar.showMessage(
                        "Usage: :ua set <mode> | :ua set custom <ua>",
                        4000,
                    )
                    return True
                mode_part, sep, rest = payload.partition(" ")
                if mode_part.strip().lower().replace("-", "_") == "custom":
                    ok, message = self._set_user_agent_mode_from_command("custom", rest.strip())
                else:
                    ok, message = self._set_user_agent_mode_from_command(mode_part.strip(), "")
                self.status_bar.showMessage(message, 4000)
                return True
            self.status_bar.showMessage(
                "Usage: :ua | :ua list | :ua set <mode> | :ua set custom <ua> | :ua reset",
                4500,
            )
            return True
        return False

    def open_tools_panel(self):
        if not self.require_tool_feature('tools_hub', "ツールハブ"):
            return
        self.side_panel_visible = True
        self.side_panel.show()
        self.splitter.setSizes([850, 350])
        tools_panel = self.side_panel.ensure_tools_panel()
        self.side_panel.panel_tabs.setCurrentWidget(tools_panel)

    def reload_verx_extensions(self, show_status=True):
        summary = self.verx_api.reload_extensions()
        if show_status and hasattr(self, "status_bar") and self.status_bar:
            self.status_bar.showMessage(
                f"VerX-API: ext={summary['extensions']} cmd={summary['commands']} page={summary['pages']} err={summary['errors']}",
                5000,
            )
        if hasattr(self, "side_panel") and getattr(self.side_panel, "tools_panel", None):
            try:
                self.side_panel.tools_panel.refresh_extension_summary()
            except Exception:
                pass
        return summary

    def open_verx_api_home(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        browser.setHtml(self.verx_api.build_api_home_html(), QUrl("verx://api"))
        self.save_session(dirty=True)

    def open_extension_manager_dialog(self):
        dialog = ExtensionManagerDialog(self, self)
        dialog.exec()

    def open_site_rule_panel(self):
        self.side_panel_visible = True
        self.side_panel.show()
        self.splitter.setSizes([820, 380])
        if hasattr(self.side_panel, "site_rule_panel") and self.side_panel.site_rule_panel:
            self.side_panel.site_rule_panel.load_current_site()
            self.side_panel.panel_tabs.setCurrentWidget(self.side_panel.site_rule_panel)

    def toggle_reader_mode(self):
        if not self.require_tool_feature('reader_mode', "リーダーモード"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        enabled = browser not in self.reader_mode_tabs
        self._set_reader_mode_for_browser(browser, enabled)
        self.status_bar.showMessage("Reader mode enabled" if enabled else "Reader mode disabled", 2000)

    def copy_page_markdown_link(self):
        if not self.require_tool_feature('page_export', "ページ出力機能"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        title = browser.page().title() or "Untitled"
        url = browser.url().toString()
        if not url:
            return
        markdown = f"[{title}]({url})"
        QApplication.clipboard().setText(markdown)
        self.status_bar.showMessage("Markdown link copied", 2000)

    def capture_page_snapshot(self, compare_existing=False, notify_with_dialog=False):
        if not self.require_tool_feature('snapshots', "スナップショット"):
            return
        browser = self.tabs.currentWidget()
        if not browser:
            return
        url = browser.url().toString()
        if not url or url == "about:blank":
            return
        default_title = browser.page().title() or "Untitled"
        previous_index = self._find_previous_snapshot_index(url)

        def _on_snapshot_ready(result):
            title = default_title
            content_text = ""
            if isinstance(result, dict):
                maybe_title = str(result.get("title", "")).strip()
                if maybe_title:
                    title = maybe_title
                content_text = str(result.get("text", "") or "").strip()
            entry = self._make_snapshot_entry(url, title, content_text)
            if not entry:
                return
            compare_payload = None
            if previous_index >= 0:
                previous_entry = self.page_snapshots[previous_index]
                compare_payload = self._build_snapshot_diff_payload(previous_entry, entry)
                entry["diff_summary"] = compare_payload.get("summary", "")
            self.page_snapshots.append(entry)
            if len(self.page_snapshots) > 1000:
                self.page_snapshots = self.page_snapshots[-1000:]
            self.save_snapshots()
            summary = str(entry.get("diff_summary", "")).strip()
            if summary:
                self.status_bar.showMessage(f"Snapshot saved: {title} / {summary}", 3500)
            else:
                self.status_bar.showMessage(f"Snapshot saved: {title}", 2500)
            if notify_with_dialog and compare_payload:
                compare_payload = dict(compare_payload)
                compare_payload["previous_entry"] = previous_entry
                compare_payload["current_entry"] = entry
                self.show_snapshot_diff_dialog(payload=compare_payload)

        try:
            browser.page().runJavaScript(self._snapshot_extract_text_js(), _on_snapshot_ready)
        except Exception:
            _on_snapshot_ready({})

    def show_find_widget(self):
        self.find_widget.show()
        self.find_widget.find_input.selectAll()
        self.find_widget.find_input.setFocus()
        if self.find_widget.find_input.text():
            self.find_text(self.find_widget.find_input.text())

    def hide_find_widget(self):
        current_browser = self.tabs.currentWidget()
        if current_browser:
            current_browser.findText("")
        self.find_widget.hide()

    def find_text(self, text):
        current_browser = self.tabs.currentWidget()
        if current_browser:
            current_browser.findText(text)

    def find_next(self):
        current_browser = self.tabs.currentWidget()
        if current_browser:
            current_browser.findText(self.find_widget.find_input.text())

    def find_previous(self):
        current_browser = self.tabs.currentWidget()
        if current_browser:
            current_browser.findText(self.find_widget.find_input.text(), QWebEnginePage.FindFlag.FindBackward)

    def open_dev_tools(self):
        if not self.require_tool_feature('dev_tools', "開発者ツール"):
            return
        current_browser = self.tabs.currentWidget()
        if current_browser:
            if self.dev_tools_view is None:
                self.dev_tools_view = WebEngineView()
                self.dev_tools_view.setWindowTitle("開発者ツール")
                self.dev_tools_view.resize(800, 600)
            if not self.dev_tools_view.isVisible():
                current_browser.page().setDevToolsPage(self.dev_tools_view.page())
                self.dev_tools_view.show()
            else:
                self.dev_tools_view.raise_()
                self.dev_tools_view.activateWindow()

    def take_screenshot(self):
        if not self.require_tool_feature('page_export', "ページ出力機能"):
            return
        current_browser = self.tabs.currentWidget()
        if not current_browser:
            return
        pixmap = current_browser.grab()
        default_name = f"screenshot-{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
        downloads_path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(downloads_path, default_name)
        save_path, _ = QFileDialog.getSaveFileName(
            self, "スクリーンショット保存", default_path, "PNG Image (*.png);;JPEG Image (*.jpg *.jpeg)"
        )
        if save_path:
            if not save_path.lower().endswith(('.png', '.jpg', '.jpeg')):
                save_path += '.png'
            if pixmap.save(save_path):
                self.status_bar.showMessage(f"スクリーンショット保存: {save_path}", 3000)
            else:
                QMessageBox.warning(self, "エラー", f"スクリーンショットの保存に失敗しました:\n{save_path}")

    def view_page_source(self):
        if not self.require_tool_feature('page_export', "ページ出力機能"):
            return
        browser = self.tabs.currentWidget()
        if browser:
            browser.page().toHtml(self.on_html_load)

    def on_html_load(self, html):
        dialog = QDialog(self)
        dialog.setWindowTitle("ページソース")
        dialog.resize(900, 600)
        layout = QVBoxLayout(dialog)
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(html)
        text_edit.setFont(QFont("Courier New", 10))
        layout.addWidget(text_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, dialog)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def zoom_in(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.setZoomFactor(min(browser.zoomFactor() + 0.1, 5.0))
            self.update_zoom_label(browser)

    def zoom_out(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.setZoomFactor(max(browser.zoomFactor() - 0.1, 0.25))
            self.update_zoom_label(browser)

    def reset_zoom(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.setZoomFactor(1.0)
            self.update_zoom_label(browser)

    def update_zoom_label(self, browser):
        self.zoom_label.setText(f"{int(browser.zoomFactor() * 100)}%")

    def _touch_tab_activity(self, browser):
        if not browser:
            return
        self._tab_last_active[id(browser)] = time.time()

    def _tab_state_snapshot(self, browser, index=None):
        if not browser:
            return {"url": "", "title": "Untitled", "sleeping": False}
        idx = self.tabs.indexOf(browser) if index is None else int(index)
        base_title = str(browser.property("verx_base_title") or "").strip()
        title = base_title or "Untitled"
        qurl = browser.url() if hasattr(browser, "url") else QUrl()
        text_url = qurl.toString().strip() if isinstance(qurl, QUrl) and qurl.isValid() else ""
        sleeping = self._is_tab_sleeping(browser)
        snapshot = getattr(browser, "_sleep_snapshot", {}) if sleeping else {}
        if isinstance(snapshot, dict):
            saved_url = str(snapshot.get("url", "")).strip()
            saved_title = str(snapshot.get("title", "")).strip()
            if saved_url:
                text_url = saved_url
            if saved_title:
                title = saved_title
        if title == "Untitled":
            page_title = str(browser.page().title() or "").strip()
            if page_title:
                title = page_title
        if title == "Untitled" and idx >= 0:
            tab_text = str(self.tabs.tabText(idx) or "").strip()
            tab_text = re.sub(r"^[💤📌\s]+", "", tab_text).strip()
            if tab_text:
                title = tab_text
        return {
            "url": text_url,
            "title": title or "Untitled",
            "sleeping": sleeping,
        }

    def _effective_browser_qurl(self, browser, index=None):
        snapshot = self._tab_state_snapshot(browser, index)
        url_text = str(snapshot.get("url", "")).strip()
        if url_text:
            return QUrl.fromUserInput(url_text)
        qurl = browser.url() if browser else QUrl()
        return qurl if isinstance(qurl, QUrl) else QUrl()

    def _is_sleep_placeholder_url(self, qurl):
        if not isinstance(qurl, QUrl):
            return False
        return qurl.scheme() == "verx" and qurl.host() == "sleep"

    def _is_tab_sleeping(self, browser):
        return bool(getattr(browser, "_is_sleeping", False))

    def _format_elapsed_brief(self, iso_value):
        text = str(iso_value or "").strip()
        if not text:
            return "-"
        try:
            started_at = datetime.fromisoformat(text)
        except Exception:
            return "-"
        elapsed = max(0, int((datetime.now() - started_at).total_seconds()))
        if elapsed < 60:
            return f"{elapsed}s"
        if elapsed < 3600:
            return f"{elapsed // 60}m"
        if elapsed < 86400:
            return f"{elapsed // 3600}h"
        return f"{elapsed // 86400}d"

    def _collect_sleeping_tabs(self):
        rows = []
        for index in range(self.tabs.count()):
            browser = self.tabs.widget(index)
            if not browser or not self._is_tab_sleeping(browser):
                continue
            snapshot = getattr(browser, "_sleep_snapshot", {}) or {}
            title = str(snapshot.get("title", "")).strip() or self._tab_state_snapshot(browser, index).get("title", "Untitled")
            url = str(snapshot.get("url", "")).strip() or self._tab_state_snapshot(browser, index).get("url", "")
            sleep_at = str(snapshot.get("sleep_at", "")).strip()
            rows.append({
                "index": index,
                "title": title,
                "url": url,
                "sleep_at": sleep_at,
                "elapsed_label": self._format_elapsed_brief(sleep_at),
            })
        return rows

    def _sleep_placeholder_html(self, title, url, thumbnail_base64=None):
        safe_title = html.escape(str(title or "Sleeping Tab"))
        safe_url = html.escape(str(url or ""))

        # サムネイル表示部分
        thumbnail_html = ""
        if thumbnail_base64:
            thumbnail_html = f"""
              <div style="margin:16px 0; border:1px solid #2c3645; border-radius:8px; overflow:hidden;">
                <img src="data:image/png;base64,{thumbnail_base64}"
                     style="width:100%; height:auto; display:block;"
                     alt="Thumbnail" />
              </div>
            """

        return f"""
        <html><head><meta charset='utf-8'></head>
        <body style="margin:0; background:#10131a; color:#dce5ef; font-family:'Segoe UI','Meiryo',sans-serif;">
          <div style="display:flex; height:100vh; align-items:center; justify-content:center;">
            <div style="width:min(640px,92vw); background:#151b24; border:1px solid #2c3645; border-radius:14px; padding:26px;">
              <h2 style="margin:0 0 10px 0;">💤 タブを休止しました</h2>
              <div style="font-size:14px; opacity:.9; margin-bottom:8px;">{safe_title}</div>
              <div style="font-size:12px; color:#8fa2b8; word-break:break-all;">{safe_url}</div>
              {thumbnail_html}
              <div style="margin-top:16px; font-size:12px; color:#95a5ba;">このタブを選択すると自動で復帰します。</div>
            </div>
          </div>
        </body></html>
        """

    def _capture_tab_thumbnail(self, browser):
        """タブのサムネイルをキャプチャしてbase64エンコードされた画像を返す"""
        try:
            # ページのサイズを取得
            size = browser.page().contentsSize()
            if size.width() <= 0 or size.height() <= 0:
                return None

            # サムネイル用のサイズ（最大幅800px、高さ600px）
            thumbnail_size = QSize(min(800, size.width()), min(600, size.height()))

            # 画像をキャプチャ
            image = browser.grabFramebuffer()
            if image.isNull():
                return None

            # サムネイルサイズにリサイズ
            image = image.scaled(thumbnail_size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

            # PNGとしてバイト配列に変換
            import io
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            buffer.seek(0)

            # Base64エンコード
            import base64
            thumbnail_base64 = base64.b64encode(buffer.read()).decode('utf-8')
            return thumbnail_base64

        except Exception as e:
            print(f"サムネイルキャプチャエラー: {e}")
            return None

    def _put_tab_to_sleep(self, browser, index=None):
        if not browser or self._is_tab_sleeping(browser):
            return False
        qurl = browser.url()
        if not qurl or not qurl.isValid():
            return False
        text_url = qurl.toString().strip()
        if not text_url or text_url == "about:blank":
            return False
        if qurl.scheme() in ("verx", "about"):
            return False
        snapshot = {
            "url": text_url,
            "title": self._tab_state_snapshot(browser, index).get("title", "Untitled"),
            "sleep_at": datetime.now().isoformat(),
        }

        # サムネイルをキャプチャ
        thumbnail_base64 = self._capture_tab_thumbnail(browser)
        if thumbnail_base64:
            snapshot["thumbnail"] = thumbnail_base64

        browser._sleep_snapshot = snapshot
        browser._is_sleeping = True
        browser.setHtml(self._sleep_placeholder_html(snapshot["title"], snapshot["url"], snapshot.get("thumbnail")), QUrl("verx://sleep"))
        idx = self.tabs.indexOf(browser) if index is None else index
        if idx >= 0:
            browser.setProperty("verx_base_title", snapshot["title"])
            self._refresh_tab_caption(idx, snapshot["title"])
        return True

    def _wake_sleeping_tab(self, browser):
        if not browser or not self._is_tab_sleeping(browser):
            return False
        snapshot = getattr(browser, "_sleep_snapshot", None)
        if not isinstance(snapshot, dict):
            browser._is_sleeping = False
            return False
        url_text = str(snapshot.get("url", "")).strip()
        if not url_text:
            browser._is_sleeping = False
            return False
        browser._is_sleeping = False
        browser._sleep_snapshot = {}
        idx = self.tabs.indexOf(browser)
        if idx >= 0:
            title = str(snapshot.get("title", "")).strip() or "復帰中..."
            browser.setProperty("verx_base_title", title)
            self._refresh_tab_caption(idx, f"{title[:30]}...")
        browser.setUrl(QUrl.fromUserInput(url_text))
        self._touch_tab_activity(browser)
        return True

    def _auto_sleep_inactive_tabs(self):
        if not bool(self.tab_sleep_enabled):
            return
        if self.tabs.count() <= 1:
            return
        threshold = max(2, int(self.tab_sleep_minutes)) * 60
        now = time.time()
        active_index = self.tabs.currentIndex()
        for i in range(self.tabs.count()):
            if i == active_index:
                continue
            browser = self.tabs.widget(i)
            if not browser or getattr(browser, "is_private", False):
                continue
            if self.tab_sleep_exclude_pinned and i in self.pinned_tabs:
                continue
            if self._is_tab_sleeping(browser):
                continue
            try:
                if browser.isLoading():
                    continue
            except Exception:
                pass
            self._touch_tab_activity(browser) if id(browser) not in self._tab_last_active else None
            last_active = float(self._tab_last_active.get(id(browser), now))
            if (now - last_active) < threshold:
                continue
            self._put_tab_to_sleep(browser, i)

    def set_tab_sleep_enabled(self, enabled):
        self.tab_sleep_enabled = bool(enabled)
        self.save_settings()
        if not self.tab_sleep_enabled:
            for i in range(self.tabs.count()):
                browser = self.tabs.widget(i)
                if browser and self._is_tab_sleeping(browser):
                    self._wake_sleeping_tab(browser)
        self.status_bar.showMessage(
            "タブ自動休止: ON" if self.tab_sleep_enabled else "タブ自動休止: OFF",
            2500
        )

    def set_tab_sleep_minutes(self, minutes):
        try:
            value = max(2, min(240, int(minutes)))
        except Exception:
            self.status_bar.showMessage("Usage: :tabsleep-min <2-240>", 3000)
            return False
        self.tab_sleep_minutes = value
        self.save_settings()
        self.status_bar.showMessage(f"タブ自動休止タイマー: {value}分", 2500)
        return True

    def set_tab_sleep_exclude_pinned(self, enabled):
        self.tab_sleep_exclude_pinned = bool(enabled)
        self.save_settings()
        self.status_bar.showMessage(
            "ピン留めタブを自動休止対象から除外" if self.tab_sleep_exclude_pinned else "ピン留めタブも自動休止対象に含めます",
            2800
        )

    def sleep_tab_at_index(self, index):
        if index < 0 or index >= self.tabs.count():
            return False
        browser = self.tabs.widget(index)
        if not browser or getattr(browser, "is_private", False):
            return False
        if self._is_tab_sleeping(browser):
            self.status_bar.showMessage("このタブは既に休止中です", 2200)
            return False
        if self._put_tab_to_sleep(browser, index):
            self.save_session(dirty=True)
            self.status_bar.showMessage("現在タブを休止しました", 2200)
            return True
        self.status_bar.showMessage("このタブは休止できません", 2200)
        return False

    def wake_tab_at_index(self, index):
        if index < 0 or index >= self.tabs.count():
            return False
        browser = self.tabs.widget(index)
        if not browser or not self._is_tab_sleeping(browser):
            return False
        if self._wake_sleeping_tab(browser):
            self.save_session(dirty=True)
            self.status_bar.showMessage("タブを復帰しました", 2200)
            return True
        return False

    def wake_all_sleeping_tabs(self):
        woke = 0
        for index in range(self.tabs.count()):
            if self.wake_tab_at_index(index):
                woke += 1
        if woke:
            self.status_bar.showMessage(f"休止中タブを{woke}件復帰しました", 2400)
        else:
            self.status_bar.showMessage("休止中のタブはありません", 2200)
        return woke

    def _apply_split_orientation(self):
        orient = Qt.Orientation.Horizontal if self.split_view_orientation == "vertical" else Qt.Orientation.Vertical
        self.split_view_splitter.setOrientation(orient)

    def _ensure_split_secondary_browser(self):
        if self.split_secondary_browser:
            return self.split_secondary_browser
        browser = self._make_browser(is_private=False)
        self._connect_browser_signals(browser, track_history=False)
        self.split_secondary_browser = browser
        return browser

    def set_split_view_enabled(self, enabled):
        enabled = bool(enabled)
        if enabled == self.split_view_enabled:
            return
        if enabled:
            self._apply_split_orientation()
            self.split_primary_layout.addWidget(self.tabs)
            secondary = self._ensure_split_secondary_browser()
            if self.split_secondary_placeholder is not None:
                self.split_secondary_placeholder.setParent(None)
                self.split_secondary_placeholder.deleteLater()
                self.split_secondary_placeholder = None
            self.split_secondary_layout.addWidget(secondary)
            current = self.tabs.currentWidget()
            if current:
                qurl = current.url()
                if qurl and qurl.isValid() and qurl.toString().strip():
                    secondary.setUrl(qurl)
            self.browser_stack.setCurrentWidget(self.split_view_page)
            self.split_view_splitter.setSizes([600, 600])
            self.split_view_enabled = True
            self.status_bar.showMessage("分割ビュー: ON", 2000)
            return
        self.tabs_page_layout.addWidget(self.tabs)
        self.browser_stack.setCurrentWidget(self.tabs_page)
        self.split_view_enabled = False
        self.status_bar.showMessage("分割ビュー: OFF", 2000)

    def toggle_split_view(self):
        self.set_split_view_enabled(not self.split_view_enabled)

    def open_url_in_split_view(self, url_text):
        qurl = QUrl.fromUserInput(str(url_text or "").strip())
        if not qurl.isValid() or not qurl.toString().strip():
            self.status_bar.showMessage("Usage: :split-open <url>", 3000)
            return False
        if not self.split_view_enabled:
            self.set_split_view_enabled(True)
        secondary = self._ensure_split_secondary_browser()
        secondary.setUrl(qurl)
        self.status_bar.showMessage("分割ビュー右側にページを開きました", 2200)
        return True

    def set_split_view_orientation(self, mode):
        v = str(mode or "").strip().lower()
        if v in ("v", "vertical", "lr", "left-right"):
            self.split_view_orientation = "vertical"
        elif v in ("h", "horizontal", "tb", "top-bottom"):
            self.split_view_orientation = "horizontal"
        else:
            self.status_bar.showMessage("Usage: :split-orient <v|h>", 3000)
            return False
        self._apply_split_orientation()
        self.save_settings()
        self.status_bar.showMessage(
            "分割方向: 左右" if self.split_view_orientation == "vertical" else "分割方向: 上下",
            2200
        )
        return True

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.toolbar.show()
        else:
            self.showFullScreen()
            self.toolbar.hide()

    def toggle_side_panel(self):
        self.side_panel_visible = not self.side_panel_visible
        if self.side_panel_visible:
            self.side_panel.show()
            self.splitter.setSizes([900, 300])
        else:
            self.side_panel.hide()

    def toggle_downloads_panel(self):
        self.side_panel_visible = True
        self.side_panel.show()
        self.splitter.setSizes([900, 300])
        # ダウンロードタブに切り替え
        self.side_panel.panel_tabs.setCurrentIndex(1)

    def pin_current_tab(self):
        index = self.tabs.currentIndex()
        self.toggle_pin_tab(index)

    def toggle_pin_tab(self, index):
        if index in self.pinned_tabs:
            self.pinned_tabs.discard(index)
        else:
            self.pinned_tabs.add(index)
        self._refresh_tab_caption(index)

    def open_url_in_current_tab(self, url):
        if not self.tabs.currentWidget():
            return
        qurl = QUrl.fromUserInput(str(url or ""))
        self.tabs.currentWidget().setUrl(qurl)

    def hard_reload(self):
        browser = self.tabs.currentWidget()
        if browser:
            browser.page().triggerAction(QWebEnginePage.WebAction.ReloadAndBypassCache)

    def focus_url_bar(self):
        self.url_bar.selectAll()
        self.url_bar.setFocus()

    def _is_local_pdf_url(self, qurl):
        if not isinstance(qurl, QUrl):
            return False
        if qurl.scheme().lower() != "file":
            return False
        local_path = qurl.toLocalFile()
        if not local_path:
            return False
        return str(local_path).lower().endswith(".pdf") and os.path.isfile(local_path)

    def _looks_like_pdf_url(self, qurl):
        if not isinstance(qurl, QUrl):
            return False
        try:
            if self._is_local_pdf_url(qurl):
                return True
        except Exception:
            pass
        text = str(qurl.toString() or "").lower()
        return ".pdf" in text

    def _open_local_pdf_externally(self, qurl):
        if not self._is_local_pdf_url(qurl):
            return False
        opened = False
        try:
            opened = bool(QDesktopServices.openUrl(qurl))
        except Exception:
            opened = False
        if opened and hasattr(self, "status_bar"):
            self.status_bar.showMessage("ローカルPDFを外部アプリで開きました", 2600)
        return opened

    def _handle_verx_api_route(self, browser, qurl):
        if not browser or not isinstance(qurl, QUrl):
            return False
        if qurl.scheme().lower() != "verx":
            return False
        host = qurl.host().strip().lower()
        if host == "api":
            browser.setHtml(self.verx_api.build_api_home_html(), QUrl("verx://api"))
            return True
        if host in ("extension", "ext") and self.verx_api.resolve_page(qurl):
            return self.verx_api.render_extension_page(browser, qurl)
        return False

    # ============================================================
    # タブとナビゲーション
    # ============================================================
    def _make_browser(self, is_private=False):
        browser = WebEngineView(
            is_private=is_private,
            download_panel=self.side_panel.download_panel,
            main_window=self
        )
        settings = browser.page().settings()
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptEnabled,
            bool(self.javascript_enabled)
        )
        try:
            settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        except Exception:
            pass
        try:
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        except Exception:
            pass
        try:
            settings.setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, True)
        except Exception:
            pass
        try:
            settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        except Exception:
            pass
        browser.page().featurePermissionRequested.connect(
            lambda origin, feature, b=browser: self.on_feature_permission_requested(b, origin, feature)
        )
        return browser

    def _connect_browser_signals(self, browser, track_history=True):
        browser.page().titleChanged.connect(lambda title, b=browser: self.handle_title_change(title, b))
        browser.urlChanged.connect(lambda url, b=browser: self.update_url_bar(url, b))
        browser.urlChanged.connect(lambda url, b=browser: self.update_status_url(url, b))
        browser.urlChanged.connect(lambda url, b=browser: self.apply_site_preferences(b, url))
        browser.urlChanged.connect(lambda url, b=browser: self._handle_verx_api_route(b, url))
        browser.urlChanged.connect(lambda url, b=browser: self.apply_automation_rules(b, url, only_if_current=True))
        browser.urlChanged.connect(lambda _url, b=browser: self._touch_tab_activity(b))
        browser.urlChanged.connect(
            lambda url, b=browser: self.verx_api.emit_event(
                "url-changed",
                self.verx_api.make_browser_event_payload(
                    b,
                    url=url.toString() if isinstance(url, QUrl) else str(url or ""),
                ),
                source_extension_id="system",
            )
        )
        browser.urlChanged.connect(lambda _url: self.save_session(dirty=True))
        if track_history:
            browser.loadFinishedSignal.connect(self.add_history_entry)
        browser.loadStarted.connect(lambda b=browser: self._on_browser_load_started(b))
        browser.loadProgress.connect(lambda value, b=browser: self._on_browser_load_progress(value, b))
        browser.loadFinished.connect(lambda ok, b=browser: self._on_browser_load_finished(ok, b))
        browser.loadFinished.connect(lambda ok, b=browser: self.apply_automation_rules(b, b.url(), only_if_current=False))
        browser.loadFinished.connect(lambda ok: self.save_session(dirty=True))

    def add_new_tab(self, qurl=None, label="新しいタブ"):
        if qurl is None or isinstance(qurl, bool):
            qurl = QUrl(self.new_tab_url)
        elif isinstance(qurl, str):
            qurl = QUrl.fromUserInput(qurl)
        elif not isinstance(qurl, QUrl):
            qurl = QUrl(self.new_tab_url)
        if qurl.scheme().lower() == "verx" and qurl.host().strip().lower() == "api":
            browser = self._make_browser(is_private=False)
            i = self.tabs.addTab(browser, "VerX-API")
            self.tabs.setCurrentIndex(i)
            browser.setProperty("verx_base_title", "VerX-API")
            self._connect_browser_signals(browser, track_history=False)
            self._touch_tab_activity(browser)
            browser.setHtml(self.verx_api.build_api_home_html(), QUrl("verx://api"))
            self.save_session(dirty=True)
            return i
        if self.verx_api.resolve_page(qurl):
            return self.verx_api.open_extension_page(self.verx_api.resolve_page(qurl)["page_id"], new_tab=True)
        if self._is_verx_home_url(qurl):
            self.open_verx_home()
            return
        if self._is_verx_help_url(qurl):
            self.open_verx_help()
            return
        if not qurl.isValid() or not qurl.toString().strip():
            qurl = QUrl(self.new_tab_url)
        browser = self._make_browser(is_private=False)
        browser.setUrl(qurl)

        i = self.tabs.addTab(browser, localize_text_value(label, self.language))
        self.tabs.setCurrentIndex(i)
        browser.setProperty("verx_base_title", localize_text_value(label, self.language))
        self._connect_browser_signals(browser, track_history=True)
        self._touch_tab_activity(browser)
        self.apply_site_preferences(browser, qurl)
        self._refresh_tab_caption(i)
        self.save_session(dirty=True)
        return i

    def add_private_tab(self, qurl=None):
        if qurl is None or isinstance(qurl, bool):
            qurl = QUrl(self.new_tab_url)
        browser = self._make_browser(is_private=True)
        browser.setUrl(qurl)

        i = self.tabs.addTab(browser, "🔒 Private")
        self.tabs.setCurrentIndex(i)
        browser.setProperty("verx_base_title", "Private")

        # プライベートタブのスタイル
        self.tabs.tabBar().setTabTextColor(i, QColor("#ff9f0a"))

        browser.page().titleChanged.connect(lambda title, b=browser: self.handle_private_title_change(title, b))
        browser.urlChanged.connect(lambda url, b=browser: self.update_url_bar(url, b))
        browser.urlChanged.connect(lambda url, b=browser: self.update_status_url(url, b))
        browser.urlChanged.connect(lambda url, b=browser: self._handle_verx_api_route(b, url))
        browser.urlChanged.connect(
            lambda url, b=browser: self.verx_api.emit_event(
                "url-changed",
                self.verx_api.make_browser_event_payload(
                    b,
                    url=url.toString() if isinstance(url, QUrl) else str(url or ""),
                ),
                source_extension_id="system",
            )
        )
        browser.loadStarted.connect(lambda b=browser: self._on_browser_load_started(b))
        browser.loadProgress.connect(lambda value, b=browser: self._on_browser_load_progress(value, b))
        browser.loadFinished.connect(lambda ok, b=browser: self._on_browser_load_finished(ok, b))
        self._touch_tab_activity(browser)
        # プライベートタブは履歴に追加しない

    def handle_title_change(self, title, browser):
        index = self.tabs.indexOf(browser)
        if index != -1:
            display_title = title[:30] + "..." if len(title) > 30 else title
            self._refresh_tab_caption(index, display_title)
            self.verx_api.emit_event(
                "title-changed",
                self.verx_api.make_browser_event_payload(browser, title=str(title or "")),
                source_extension_id="system",
            )
            if self.tabs.currentWidget() == browser:
                self.setWindowTitle(f"[{self.active_profile_name}] {title} - VERX")

    def handle_private_title_change(self, title, browser):
        index = self.tabs.indexOf(browser)
        if index != -1:
            short = title[:25] + "..." if len(title) > 25 else title
            browser.setProperty("verx_base_title", short)
            self.tabs.setTabText(index, f"🔒 {short}")
            if self.tabs.currentWidget() == browser:
                self.setWindowTitle(f"[{self.active_profile_name}] [Private] {title} - VERX")

    def current_tab_changed(self, i):
        if i > -1:
            browser = self.tabs.widget(i)
            if browser:
                if self._is_tab_sleeping(browser):
                    self._wake_sleeping_tab(browser)
                qurl = self._effective_browser_qurl(browser, i)
                self.update_url_bar(qurl, browser)
                self.apply_site_preferences(browser, qurl)
                self.update_security_icon(qurl)
                self.update_zoom_label(browser)
                self._touch_tab_activity(browser)
                title = self._tab_state_snapshot(browser, i).get("title", "") or browser.page().title()
                prefix = "[Private] " if browser.is_private else ""
                self.setWindowTitle(f"[{self.active_profile_name}] {prefix}{title} - VERX")
                self.verx_api.emit_event(
                    "tab-changed",
                    self.verx_api.make_browser_event_payload(browser, title=str(title or "")),
                    source_extension_id="system",
                )
                if self.find_widget.isVisible():
                    for tab_index in range(self.tabs.count()):
                        if tab_index != i:
                            self.tabs.widget(tab_index).findText("")
                    self.find_text(self.find_widget.find_input.text())
                if hasattr(self, "side_panel") and hasattr(self.side_panel, "site_rule_panel"):
                    try:
                        self.side_panel.site_rule_panel.load_current_site()
                    except Exception:
                        pass
                self._refresh_load_ui_for_current_tab()

    def close_current_tab(self, i):
        if self.tabs.count() < 2:
            return
        widget = self.tabs.widget(i)
        if widget:
            # 閉じたタブをスタックに保存（プライベートでなければ）
            if not widget.is_private:
                snapshot = self._tab_state_snapshot(widget, i)
                closed_url = snapshot.get("url", "")
                if closed_url:
                    self.closed_tabs.append((closed_url, snapshot.get("title", self.tabs.tabText(i))))
            # ピン留めセットを更新
            self.pinned_tabs.discard(i)
            self.reader_mode_tabs.discard(widget)
            self._browser_load_state.pop(id(widget), None)
            self._tab_last_active.pop(id(widget), None)
        remapped_groups = {}
        for index, group in self.tab_group_assignments.items():
            if index == i:
                continue
            if index > i:
                remapped_groups[index - 1] = group
            else:
                remapped_groups[index] = group
        self.tab_group_assignments = remapped_groups
        remapped_pins = set()
        for index in self.pinned_tabs:
            if index > i:
                remapped_pins.add(index - 1)
            else:
                remapped_pins.add(index)
        self.pinned_tabs = remapped_pins
        self.tabs.removeTab(i)
        if widget:
            widget.deleteLater()
        self._cleanup_unused_tab_groups()
        for idx in range(self.tabs.count()):
            self._refresh_tab_caption(idx)
        self.save_session(dirty=True)

    def _on_browser_load_started(self, browser):
        if browser and self._is_tab_sleeping(browser):
            qurl = browser.url()
            if not self._is_sleep_placeholder_url(qurl):
                browser._is_sleeping = False
                browser._sleep_snapshot = {}
        self._browser_load_state[id(browser)] = {
            "loading": True,
            "progress": 0,
            "started_at": time.perf_counter(),
        }
        self._touch_tab_activity(browser)
        if browser == self.tabs.currentWidget():
            self.load_indicator.setText("⟳ 読み込み中 0%")
            self.page_load_progress.setValue(0)
            self.page_load_progress.show()

    def _on_browser_load_progress(self, value, browser):
        progress = max(0, min(100, int(value)))
        state = self._browser_load_state.get(id(browser), {})
        state["loading"] = True
        state["progress"] = progress
        if "started_at" not in state:
            state["started_at"] = time.perf_counter()
        self._browser_load_state[id(browser)] = state
        if browser == self.tabs.currentWidget():
            elapsed = max(0.0, time.perf_counter() - float(state.get("started_at", time.perf_counter())))
            self.load_indicator.setText(f"⟳ 読み込み中 {progress}% ({elapsed:.1f}s)")
            self.page_load_progress.setValue(progress)
            self.page_load_progress.show()

    def _on_browser_load_finished(self, ok, browser):
        state = self._browser_load_state.get(id(browser), {})
        elapsed = max(0.0, time.perf_counter() - float(state.get("started_at", time.perf_counter())))
        fallback_opened = False
        if ok and browser in self.reader_mode_tabs:
            QTimer.singleShot(80, lambda b=browser: self._set_reader_mode_for_browser(b, True))
        if not ok and self._looks_like_pdf_url(browser.url()):
            fallback_opened = self._open_local_pdf_externally(browser.url())
            if fallback_opened:
                ok = True
        self._browser_load_state[id(browser)] = {
            "loading": False,
            "progress": 100 if ok else 0,
            "elapsed": elapsed,
        }
        self.verx_api.emit_event(
            "load-finished",
            self.verx_api.make_browser_event_payload(
                browser,
                ok=bool(ok),
                elapsed=elapsed,
                fallback_opened=bool(fallback_opened),
            ),
            source_extension_id="system",
        )
        if browser != self.tabs.currentWidget():
            return
        if ok:
            if fallback_opened:
                self.load_indicator.setText(f"✓ PDFを外部で開きました ({elapsed:.2f}s)")
            else:
                self.load_indicator.setText(f"✓ 読み込み完了 ({elapsed:.2f}s)")
            self.page_load_progress.setValue(100)
        else:
            self.load_indicator.setText(f"! 読み込み失敗 ({elapsed:.2f}s)")
            self.page_load_progress.setValue(0)

        QTimer.singleShot(700, self._refresh_load_ui_for_current_tab)

    def _refresh_load_ui_for_current_tab(self):
        browser = self.tabs.currentWidget()
        if not browser:
            self.load_indicator.setText("")
            self.page_load_progress.hide()
            return
        state = self._browser_load_state.get(id(browser), {})
        if state.get("loading", False):
            progress = max(0, min(100, int(state.get("progress", 0))))
            elapsed = max(0.0, time.perf_counter() - float(state.get("started_at", time.perf_counter())))
            self.load_indicator.setText(f"⟳ 読み込み中 {progress}% ({elapsed:.1f}s)")
            self.page_load_progress.setValue(progress)
            self.page_load_progress.show()
            return
        self.load_indicator.setText("")
        self.page_load_progress.hide()

    def on_tab_moved(self, from_index, to_index):
        if from_index == to_index:
            return
        remapped = set()
        for index in self.pinned_tabs:
            if index == from_index:
                remapped.add(to_index)
            elif from_index < to_index and from_index < index <= to_index:
                remapped.add(index - 1)
            elif to_index < from_index and to_index <= index < from_index:
                remapped.add(index + 1)
            else:
                remapped.add(index)
        self.pinned_tabs = remapped
        remapped_groups = {}
        for index, group in self.tab_group_assignments.items():
            if index == from_index:
                remapped_groups[to_index] = group
            elif from_index < to_index and from_index < index <= to_index:
                remapped_groups[index - 1] = group
            elif to_index < from_index and to_index <= index < from_index:
                remapped_groups[index + 1] = group
            else:
                remapped_groups[index] = group
        self.tab_group_assignments = remapped_groups
        for idx in range(self.tabs.count()):
            self._refresh_tab_caption(idx)
        self.save_session(dirty=True)

    def close_tab_shortcut(self):
        self.close_current_tab(self.tabs.currentIndex())

    def reopen_closed_tab(self):
        self.restore_closed_tabs_bulk(1)

    def restore_closed_tabs_bulk(self, count=5):
        limit = max(1, int(count))
        restored = 0
        while self.closed_tabs and restored < limit:
            url, title = self.closed_tabs.pop()
            qurl = QUrl.fromUserInput(str(url or ""))
            if not qurl.isValid() or not qurl.toString().strip():
                continue
            self.add_new_tab(qurl, title or "復元")
            restored += 1
        if restored > 0:
            self.status_bar.showMessage(f"閉じたタブを{restored}件復元しました", 2500)
        elif count > 1:
            self.status_bar.showMessage("復元できる閉じたタブがありません", 2200)
        return restored

    def next_tab(self):
        i = self.tabs.currentIndex()
        self.tabs.setCurrentIndex((i + 1) % self.tabs.count())

    def prev_tab(self):
        i = self.tabs.currentIndex()
        self.tabs.setCurrentIndex((i - 1) % self.tabs.count())

    def close_other_tabs(self, index_to_keep):
        closed = 0
        for i in range(self.tabs.count() - 1, -1, -1):
            if i != index_to_keep:
                if i in self.pinned_tabs:
                    continue
                browser = self.tabs.widget(i)
                if browser and browser.is_private:
                    continue
                self.close_current_tab(i)
                closed += 1
        if closed:
            self.status_bar.showMessage(f"{closed}件のタブを閉じました（ピン留め/Privateは維持）", 2200)

    def close_tabs_to_left(self, index):
        closed = 0
        for i in range(index - 1, -1, -1):
            if i in self.pinned_tabs:
                continue
            browser = self.tabs.widget(i)
            if browser and browser.is_private:
                continue
            self.close_current_tab(i)
            closed += 1
        if closed:
            self.status_bar.showMessage(f"左側タブを{closed}件閉じました", 2200)

    def close_tabs_to_right(self, index):
        closed = 0
        for i in range(self.tabs.count() - 1, index, -1):
            if i in self.pinned_tabs:
                continue
            browser = self.tabs.widget(i)
            if browser and browser.is_private:
                continue
            self.close_current_tab(i)
            closed += 1
        if closed:
            self.status_bar.showMessage(f"右側タブを{closed}件閉じました", 2200)

    def navigate_back(self):
        if self.tabs.currentWidget():
            self.tabs.currentWidget().back()

    def navigate_forward(self):
        if self.tabs.currentWidget():
            self.tabs.currentWidget().forward()

    def reload_page(self):
        if self.tabs.currentWidget():
            self.tabs.currentWidget().reload()

    def execute_mouse_gesture_action(self, action_key, browser=None):
        action = sanitize_mouse_gesture_action(action_key)
        if not action:
            return False, "無効なマウスジェスチャー操作です"
        target_browser = browser if browser is not None else self.tabs.currentWidget()
        if target_browser is not None:
            index = self.tabs.indexOf(target_browser)
            if index >= 0 and self.tabs.currentIndex() != index:
                self.tabs.setCurrentIndex(index)
        if action == "back":
            if target_browser and target_browser.history().canGoBack():
                target_browser.back()
                return True, "マウスジェスチャー: 戻る"
            return False, "戻れるページがありません"
        if action == "forward":
            if target_browser and target_browser.history().canGoForward():
                target_browser.forward()
                return True, "マウスジェスチャー: 進む"
            return False, "進めるページがありません"
        if action == "reload":
            if target_browser:
                target_browser.reload()
                return True, "マウスジェスチャー: 再読み込み"
            return False, "再読み込みできるタブがありません"
        if action == "new_tab":
            self.add_new_tab(QUrl(self.new_tab_url), "ホーム")
            return True, "マウスジェスチャー: 新しいタブを開きました"
        if action == "close_tab":
            if self.tabs.count() < 2 or target_browser is None:
                return False, "閉じられるタブがありません"
            index = self.tabs.indexOf(target_browser)
            if index < 0:
                index = self.tabs.currentIndex()
            self.close_current_tab(index)
            return True, "マウスジェスチャー: タブを閉じました"
        if action == "reopen_closed_tab":
            if not self.closed_tabs:
                return False, "復元できる閉じたタブがありません"
            self.reopen_closed_tab()
            return True, ""
        if action == "duplicate_tab":
            before = self.tabs.count()
            self.duplicate_current_tab()
            if self.tabs.count() > before:
                return True, "マウスジェスチャー: タブを複製しました"
            return False, ""
        if action == "open_settings":
            self.open_settings_dialog()
            return True, ""
        return False, "未対応のマウスジェスチャー操作です"

    def _build_search_qurl(self, query, engine_name=None):
        search_engines = {
            "Google": "https://www.google.com/search?q=",
            "DuckDuckGo": "https://duckduckgo.com/?q=",
            "Bing": "https://www.bing.com/search?q=",
            "Yahoo": "https://search.yahoo.com/search?p=",
            "Yahoo Japan": "https://search.yahoo.co.jp/search?p=",
        }
        engine = engine_name or self.search_engine
        base = search_engines.get(engine, "https://www.google.com/search?q=")
        return QUrl(base + str(query).strip().replace(" ", "+"))

    def _resolve_navigation_input(self, raw_text):
        text = str(raw_text or "").replace("\u3000", " ").strip()
        if not text:
            return None
        if text.lower().startswith("files://"):
            text = "file://" + text[8:]

        prefix, _, rest = text.partition(" ")
        prefix = prefix.lower()
        rest = rest.strip()
        search_prefix_map = {
            "g": "Google",
            "ddg": "DuckDuckGo",
            "b": "Bing",
            "y": "Yahoo",
            "yj": "Yahoo Japan",
        }
        if rest and prefix in search_prefix_map:
            return self._build_search_qurl(rest, search_prefix_map[prefix])
        if rest and prefix in ("yt", "youtube"):
            return QUrl(f"https://www.youtube.com/results?search_query={quote_plus(rest)}")
        if rest and prefix in ("gh", "github"):
            return QUrl(f"https://github.com/search?q={quote_plus(rest)}")
        if rest and prefix in ("wiki", "wikipedia"):
            return QUrl(f"https://en.wikipedia.org/wiki/Special:Search?search={quote_plus(rest)}")

        is_url = (
            '://' in text or
            text.startswith('localhost') or
            text.startswith('127.0.0.1') or
            text.startswith('192.168.') or
            (('.' in text or ':' in text) and ' ' not in text)
        )
        if not is_url:
            return self._build_search_qurl(text)

        qurl = QUrl.fromUserInput(text)
        if qurl.scheme().lower() == "files":
            qurl.setScheme("file")
        if qurl.scheme() == "":
            qurl.setScheme("https")
        return qurl

    def navigate_to_url(self):
        browser = self.tabs.currentWidget()
        if not browser:
            return
        url_text = self.url_bar.text().strip()
        if not url_text:
            return

        custom_qurl = QUrl(url_text)
        if custom_qurl.scheme().lower() == "verx":
            host = custom_qurl.host().strip().lower()
            if host in ("home", "dashboard"):
                self.open_verx_home()
                return
            if host == "help":
                self.open_verx_help()
                return
            if host == "api":
                self.open_verx_api_home()
                return
            if host in ("extension", "ext") and self.verx_api.resolve_page(custom_qurl):
                self.verx_api.render_extension_page(browser, custom_qurl)
                self.save_session(dirty=True)
                return

        if self.execute_url_command(url_text):
            return

        qurl = self._resolve_navigation_input(url_text)
        if qurl is None:
            return

        if qurl.isValid():
            browser.setUrl(qurl)
            self.save_session(dirty=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'tabs') and self.tabs.currentWidget():
            self.update_status_url(self.tabs.currentWidget().url(), self.tabs.currentWidget())

    def update_url_bar(self, q, browser=None):
        if browser != self.tabs.currentWidget():
            return
        self.url_bar.setText(q.toString())
        self.update_security_icon(q)

    def update_status_url(self, q, browser=None):
        if browser != self.tabs.currentWidget():
            return
        full_url = q.toString()
        self.status_url_label.setToolTip(full_url)
        metrics = self.status_url_label.fontMetrics()
        width = max(self.status_url_label.width() - 12, 80)
        elided = metrics.elidedText(full_url, Qt.TextElideMode.ElideMiddle, width)
        self.status_url_label.setText(elided)

    def update_security_icon(self, url):
        if url.scheme() == 'https':
            self.security_icon_label.setPixmap(qta.icon('fa5s.lock').pixmap(QSize(16, 16)))
            self.security_icon_label.setToolTip("安全な接続 (HTTPS)")
        else:
            self.security_icon_label.setPixmap(qta.icon('fa5s.globe').pixmap(QSize(16, 16)))
            self.security_icon_label.setToolTip("安全ではない接続 (HTTP)")

# ============================================================
# エントリポイント
# ============================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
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
