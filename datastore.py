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
    import paths as _paths
    active = sanitize_profile_name(name)
    _paths.CURRENT_PROFILE_NAME = active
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
        import paths as _paths
        if data is None and sanitize_profile_name(_paths.CURRENT_PROFILE_NAME) == DEFAULT_PROFILE_NAME:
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
import paths as _paths
_paths.CURRENT_PROFILE_NAME = load_active_profile_name()
CURRENT_PROFILE_NAME = _paths.CURRENT_PROFILE_NAME


__all__ = [
    '_apply_fresh_storage_policy_once',
    'VerxDataStore',
    'DATA_STORE',
    'LEGACY_JSON_DATASETS',
    'load_profile_names',
    'save_profile_names',
    'load_active_profile_name',
    'set_active_profile_name',
    '_deepcopy_default',
    '_read_json_file',
    '_write_json_file',
    '_data_load',
    '_data_save',
    '_payload_is_valid_for_key',
    '_payload_is_effectively_empty',
    'migrate_legacy_json_to_db',
    'LAST_JSON_DB_MIGRATION_SUMMARY',
    'CURRENT_PROFILE_NAME',
]
