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


__all__ = [
    'sanitize_extension_key',
    'VerxExtensionAPI',
    'VerxApiManager',
]
