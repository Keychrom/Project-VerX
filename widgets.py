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
            info.setHttpHeader(b"Sec-GPC", b"1")
        if self.ad_blocker.should_block(info):
            info.block(True)
            self.ad_blocker.note_blocked(info)

class AdBlocker(QWidget):
    # 1 件ブロックするたびに (ブロックされたリクエストの first-party host) を通知する。
    blocked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rules = set()
        self.tracker_rules = set()
        self.interceptor = UrlRequestInterceptor(self)
        self.manager = QNetworkAccessManager()
        self.manager.finished.connect(self.on_list_downloaded)
        self.blocklist_urls = []
        self.is_enabled = False
        # 配線が入るまでは OFF。MainWindow 側が set_enhanced_tracking で制御する予定。
        self.enhanced_tracking = False
        self.total_blocked = 0
        # ページ(first-party host)ごとのブロック数
        self.per_page_blocked = {}
        # プロファイル分離で追加された QWebEngineProfile 群
        self._extra_profiles = []

    def set_enabled(self, enabled):
        self.is_enabled = bool(enabled)
        self.apply_to_profile()

    def set_blocklists(self, urls):
        self.blocklist_urls = urls
        if self.is_enabled:
            self.load_blocklists()

    def set_do_not_track(self, enabled):
        self.interceptor.set_do_not_track(enabled)

    def set_enhanced_tracking(self, enabled):
        self.enhanced_tracking = bool(enabled)
        self._rebuild_tracker_rules()
        self._apply_interceptor_all()

    def _rebuild_tracker_rules(self):
        if self.enhanced_tracking:
            self.tracker_rules = {d.lower() for d in BUILTIN_TRACKER_DOMAINS}
        else:
            self.tracker_rules = set()

    def note_blocked(self, info):
        """interceptor から呼ばれる。ブロック数を加算しシグナルを出す。"""
        self.total_blocked += 1
        try:
            host = info.firstPartyUrl().host().lower()
        except Exception:
            host = ""
        if host:
            self.per_page_blocked[host] = self.per_page_blocked.get(host, 0) + 1
        self.blocked.emit(host)

    def blocked_count_for_host(self, host):
        if not host:
            return 0
        return self.per_page_blocked.get(host.lower(), 0)

    def reset_page_count(self, host):
        if host:
            self.per_page_blocked.pop(host.lower(), None)

    def _all_profiles(self):
        profiles = []
        try:
            profiles.append(QWebEngineProfile.defaultProfile())
        except Exception:
            pass
        for profile in self._extra_profiles:
            if profile is not None and not any(p is profile for p in profiles):
                profiles.append(profile)
        return profiles

    def _apply_interceptor_to(self, profile):
        if profile is None:
            return
        try:
            if self.is_enabled or self.enhanced_tracking:
                profile.setUrlRequestInterceptor(self.interceptor)
            else:
                profile.setUrlRequestInterceptor(None)
        except Exception:
            pass

    def _apply_interceptor_all(self):
        for profile in self._all_profiles():
            self._apply_interceptor_to(profile)

    def register_profile(self, profile):
        """プロファイル分離で作られた個別プロファイルにインターセプターを登録する。"""
        if profile is None:
            return
        if not any(p is profile for p in self._extra_profiles):
            self._extra_profiles.append(profile)
        self._apply_interceptor_to(profile)

    def unregister_profile(self, profile):
        if profile is None:
            return
        self._extra_profiles = [p for p in self._extra_profiles if p is not profile]
        try:
            profile.setUrlRequestInterceptor(None)
        except Exception:
            pass

    def apply_to_profile(self, profile=None):
        self._rebuild_tracker_rules()
        if profile is not None:
            self.register_profile(profile)
        else:
            self._apply_interceptor_all()
        if self.is_enabled:
            if profile is None:
                self.load_blocklists()
            elif not self.rules and self.blocklist_urls:
                self.load_blocklists()
        elif not self.enhanced_tracking:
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
        # 広告ブロックOFFでも強化トラッキング防止がONならトラッカーは遮断する
        if not self.is_enabled and not self.enhanced_tracking:
            return False
        url = info.requestUrl()
        domain = url.host().lower()
        parts = domain.split('.')
        for i in range(len(parts)):
            subdomain = '.'.join(parts[i:])
            if self.is_enabled and subdomain in self.rules:
                return True
            if self.enhanced_tracking and subdomain in self.tracker_rules:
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
class ReportDialog(QDialog):
    """テキストレポートを表示し、コピー・保存できるダイアログ。"""

    def __init__(self, parent=None, title="レポート", report_text="", summary=""):
        super().__init__(parent)
        self.setWindowTitle(str(title or "レポート"))
        self.resize(760, 560)
        self.report_text = str(report_text or "")
        layout = QVBoxLayout(self)

        if summary:
            summary_label = QLabel(str(summary))
            summary_label.setWordWrap(True)
            summary_label.setStyleSheet("color: #a0a0a0;")
            layout.addWidget(summary_label)

        self.editor = QTextEdit()
        self.editor.setReadOnly(True)
        self.editor.setFont(QFont("Courier New", 10))
        self.editor.setPlainText(self.report_text)
        layout.addWidget(self.editor, 1)

        row = QHBoxLayout()
        self.copy_btn = QPushButton(qta.icon("fa5s.copy"), "コピー")
        self.copy_btn.setObjectName("secondary_btn")
        self.copy_btn.clicked.connect(self.copy_report)
        row.addWidget(self.copy_btn)
        self.save_btn = QPushButton(qta.icon("fa5s.save"), "テキストを保存...")
        self.save_btn.setObjectName("secondary_btn")
        self.save_btn.clicked.connect(self.save_report)
        row.addWidget(self.save_btn)
        row.addStretch(1)
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        layout.addLayout(row)

    def copy_report(self):
        QApplication.clipboard().setText(self.report_text)
        self.copy_btn.setText("コピーしました")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("コピー"))

    def save_report(self):
        safe_title = re.sub(r'[\\/:*?"<>|]+', "_", self.windowTitle().strip() or "report")
        default_name = f"{safe_title}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default_path = os.path.join(downloads, default_name)
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "レポートを保存",
            default_path,
            "Text Files (*.txt);;All Files (*.*)",
        )
        if not save_path:
            return
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(self.report_text)
        except OSError as e:
            QMessageBox.warning(self, "保存失敗", f"レポートを保存できませんでした。\n{e}")
            return
        self.save_btn.setText("保存しました")
        QTimer.singleShot(1500, lambda: self.save_btn.setText("テキストを保存..."))


class ShortcutsDialog(QDialog):
    def __init__(self, parent=None, shortcuts=None):
        super().__init__(parent)
        self.setWindowTitle("キーボードショートカット")
        self.resize(540, 560)
        layout = QVBoxLayout(self)

        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["操作", "ショートカット"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)

        # 呼び出し元 (MainWindow) の実装済みショートカット定義をそのまま表示する。
        entries = list(shortcuts or [])
        table.setRowCount(len(entries))
        for i, (action, shortcut) in enumerate(entries):
            table.setItem(i, 0, QTableWidgetItem(str(action)))
            table.setItem(i, 1, QTableWidgetItem(str(shortcut)))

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
    def __init__(
        self,
        filename,
        source_url="",
        retry_callback=None,
        changed_callback=None,
        parent=None,
        pause_callback=None,
        resume_callback=None,
        cancel_callback=None,
        persist_callback=None,
        created_at=None,
    ):
        super().__init__(parent)
        self.setObjectName("DownloadItem")
        self.filename = str(filename or "")
        self.source_url = str(source_url or "")
        self.saved_path = ""
        self.status_key = "active"
        self.failure_reason = ""
        self.retry_callback = retry_callback
        self.changed_callback = changed_callback
        self.pause_callback = pause_callback
        self.resume_callback = resume_callback
        self.cancel_callback = cancel_callback
        self.persist_callback = persist_callback
        self.paused = False
        self.received_bytes = 0
        self.total_bytes = 0
        self.created_at = str(created_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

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
        self.pause_btn = QPushButton("一時停止")
        self.pause_btn.setObjectName("secondary_btn")
        self.pause_btn.setVisible(callable(pause_callback))
        self.pause_btn.clicked.connect(self._pause_clicked)
        row.addWidget(self.pause_btn)
        self.resume_btn = QPushButton("再開")
        self.resume_btn.setObjectName("secondary_btn")
        self.resume_btn.setVisible(False)
        self.resume_btn.clicked.connect(self._resume_clicked)
        row.addWidget(self.resume_btn)
        self.cancel_btn = QPushButton("キャンセル")
        self.cancel_btn.setObjectName("secondary_btn")
        self.cancel_btn.setVisible(callable(cancel_callback))
        self.cancel_btn.clicked.connect(self._cancel_clicked)
        row.addWidget(self.cancel_btn)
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

    def _hide_active_controls(self):
        self.paused = False
        self.pause_btn.setVisible(False)
        self.resume_btn.setVisible(False)
        self.cancel_btn.setVisible(False)

    def _notify_persist(self):
        if callable(self.persist_callback):
            try:
                self.persist_callback()
            except Exception as e:
                print(f"ダウンロード履歴保存エラー: {e}")

    def update_progress(self, received, total):
        try:
            self.received_bytes = int(received)
            self.total_bytes = int(total)
        except Exception:
            pass
        if self.total_bytes > 0:
            pct = int(self.received_bytes / self.total_bytes * 100)
            self.progress.setValue(pct)
            size_text = f"{self.received_bytes // 1024} / {self.total_bytes // 1024} KB"
        else:
            size_text = f"{self.received_bytes // 1024} KB"
        if self.paused:
            self.status_label.setText(f"Paused ({size_text})")
            self.status_label.setStyleSheet("color: #ffd60a; font-size: 9pt;")
            self.pause_btn.setVisible(False)
            self.resume_btn.setVisible(bool(self.resume_callback))
            self.cancel_btn.setVisible(bool(self.cancel_callback))
        else:
            self.status_label.setText(size_text if self.total_bytes > 0 else f"{size_text} downloaded...")
            self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        self.status_key = "active"
        self.failure_reason = ""
        if self.saved_path:
            self.meta_label.setText(f"{self.created_at} | {self.saved_path}")
        if callable(self.changed_callback):
            self.changed_callback()

    def mark_paused(self):
        self.paused = True
        self.status_key = "active"
        if self.total_bytes > 0:
            self.status_label.setText(
                f"Paused ({self.received_bytes // 1024} / {self.total_bytes // 1024} KB)"
            )
        else:
            self.status_label.setText(f"Paused ({self.received_bytes // 1024} KB)")
        self.status_label.setStyleSheet("color: #ffd60a; font-size: 9pt;")
        self.pause_btn.setVisible(False)
        self.resume_btn.setVisible(bool(self.resume_callback))
        self.cancel_btn.setVisible(bool(self.cancel_callback))
        if callable(self.changed_callback):
            self.changed_callback()

    def mark_resumed(self):
        self.paused = False
        self.status_key = "active"
        self.status_label.setText("Resuming...")
        self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        self.pause_btn.setVisible(bool(self.pause_callback))
        self.resume_btn.setVisible(False)
        self.cancel_btn.setVisible(bool(self.cancel_callback))
        if callable(self.changed_callback):
            self.changed_callback()

    def _pause_clicked(self):
        if not callable(self.pause_callback):
            return
        try:
            self.pause_callback()
        except Exception:
            return
        self.mark_paused()

    def _resume_clicked(self):
        if not callable(self.resume_callback):
            return
        try:
            self.resume_callback()
        except Exception:
            return
        self.mark_resumed()

    def _cancel_clicked(self):
        if not callable(self.cancel_callback):
            return
        try:
            self.cancel_callback()
        except Exception:
            return
        self.mark_cancelled()

    def to_history_dict(self):
        return {
            "filename": self.filename,
            "source_url": self.source_url,
            "saved_path": self.saved_path,
            "status_key": self.status_key,
            "failure_reason": self.failure_reason,
            "created_at": self.created_at,
        }

    def mark_finished(self, path):
        self.progress.setValue(100)
        self.saved_path = str(path or "")
        self.status_key = "completed"
        self.failure_reason = ""
        self._hide_active_controls()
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
        self._notify_persist()

    def mark_cancelled(self):
        self.status_key = "cancelled"
        self._hide_active_controls()
        self.status_label.setText("Cancelled")
        self.status_label.setStyleSheet("color: #ff453a; font-size: 9pt;")
        self.meta_label.setText(f"{self.created_at} | Cancelled")
        self.retry_btn.setVisible(False)
        self.open_file_btn.setVisible(False)
        self.open_folder_btn.setVisible(False)
        self.copy_path_btn.setVisible(bool(self.saved_path))
        if callable(self.changed_callback):
            self.changed_callback()
        self._notify_persist()

    def mark_failed(self, reason="", path=""):
        self.saved_path = str(path or self.saved_path or "")
        self.status_key = "failed"
        self._hide_active_controls()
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
        self._notify_persist()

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
    def __init__(self, parent=None, main_window=None):
        super().__init__(parent)
        self.main_window = main_window
        self._loading_history = False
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
        self.load_history()

    def add_download(
        self,
        filename,
        source_url="",
        retry_callback=None,
        pause_callback=None,
        resume_callback=None,
        cancel_callback=None,
    ):
        if self.empty_label.isVisible():
            self.empty_label.hide()
        item = DownloadItemWidget(
            filename,
            source_url=source_url,
            retry_callback=retry_callback,
            changed_callback=self.apply_filter,
            pause_callback=pause_callback,
            resume_callback=resume_callback,
            cancel_callback=cancel_callback,
            persist_callback=self.save_history,
        )
        self.content_layout.insertWidget(0, item)
        self.items.append(item)
        self.apply_filter()
        return item

    def save_history(self):
        if self._loading_history:
            return
        entries = []
        for item in reversed(self.items):
            if getattr(item, "status_key", "active") == "active":
                continue
            try:
                entries.append(item.to_history_dict())
            except Exception:
                continue
            if len(entries) >= 200:
                break
        try:
            _data_save(DATA_KEY_DOWNLOAD_HISTORY, entries, legacy_path=None)
        except Exception as e:
            print(f"ダウンロード履歴保存失敗: {e}")

    def load_history(self):
        raw = []
        try:
            raw = _data_load(DATA_KEY_DOWNLOAD_HISTORY, default=[], legacy_path=None)
        except Exception as e:
            print(f"ダウンロード履歴読込失敗: {e}")
            raw = []
        if not isinstance(raw, list):
            return
        self._loading_history = True
        try:
            for entry in reversed(raw):
                if not isinstance(entry, dict):
                    continue
                filename = str(entry.get("filename") or "").strip()
                if not filename:
                    continue
                status_key = str(entry.get("status_key") or "").strip().lower()
                if status_key not in ("completed", "failed", "cancelled"):
                    continue
                source_url = str(entry.get("source_url") or "")
                saved_path = str(entry.get("saved_path") or "")
                failure_reason = str(entry.get("failure_reason") or "")
                created_at = str(entry.get("created_at") or "") or None
                item = DownloadItemWidget(
                    filename,
                    source_url=source_url,
                    changed_callback=None,
                    created_at=created_at,
                )
                if status_key == "failed" and source_url and self.main_window is not None:
                    item.retry_callback = self._retry_download_url
                    item.source_url = source_url
                if status_key == "completed":
                    item.mark_finished(saved_path)
                elif status_key == "cancelled":
                    item.mark_cancelled()
                else:
                    item.mark_failed(failure_reason, saved_path)
                self.content_layout.insertWidget(0, item)
                self.items.append(item)
        finally:
            self._loading_history = False
        self.apply_filter()

    def _retry_download_url(self, source_url):
        url = str(source_url or "").strip()
        if not url or self.main_window is None:
            return
        self.main_window.add_new_tab(QUrl.fromUserInput(url), "Download Retry")
        if hasattr(self.main_window, "status_bar"):
            self.main_window.status_bar.showMessage(f"ダウンロード再試行: {url}", 2500)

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
        self.save_history()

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
        self.save_history()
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
        self._loading = False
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
        self.editor.textChanged.connect(self._on_text_changed)
        layout.addWidget(self.editor)

        footer = QHBoxLayout()
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        footer.addWidget(self.count_label)
        footer.addStretch(1)
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        footer.addWidget(self.status_label)
        layout.addLayout(footer)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(900)
        self.save_timer.timeout.connect(self.save_notes)

        self.load_notes()

    def _update_count(self):
        text = self.editor.toPlainText()
        lines = len(text.splitlines()) if text else 0
        if current_app_language() == "en":
            self.count_label.setText(f"{len(text)} chars / {lines} lines")
        else:
            self.count_label.setText(f"{len(text)} 文字 / {lines} 行")

    def _on_text_changed(self):
        if self._loading:
            return
        self._update_count()
        self.status_label.setText("未保存（自動保存待ち...）")
        self.save_timer.start()

    def load_notes(self):
        self._loading = True
        try:
            data = _data_load(DATA_KEY_NOTES, default={}, legacy_path=NOTES_FILE)
            content = ""
            if isinstance(data, dict):
                raw = data.get('content', '')
                content = raw if isinstance(raw, str) else str(raw or "")
            elif isinstance(data, str):
                # 旧形式や破損で文字列がそのまま入っていた場合も拾う
                content = data
            self.editor.setPlainText(content)
        except Exception as e:
            print(f"メモ読込失敗: {e}")
        finally:
            self._loading = False
            self._update_count()
            self.status_label.setText("")

    def save_notes(self):
        self.save_timer.stop()
        try:
            _data_save(
                DATA_KEY_NOTES,
                {'content': self.editor.toPlainText()},
                legacy_path=NOTES_FILE,
            )
            self.status_label.setText(f"保存済み {datetime.now().strftime('%H:%M:%S')}")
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


class _StackedTabShim:
    """旧 QTabWidget API の最小互換シム。

    SettingsDialog が QListWidget+QStackedWidget 構成に変わったため、
    外部の呼び出し(dialog.tab_widget.setCurrentIndex(...))を
    左カテゴリ選択へ橋渡しする。
    """

    def __init__(self, dialog):
        self._dialog = dialog

    def setCurrentIndex(self, index):
        try:
            self._dialog.category_list.setCurrentRow(int(index))
        except Exception:
            pass

    def currentIndex(self):
        return self._dialog.category_list.currentRow()


class SettingsDialog(QDialog):
    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self.language = settings.get('language', 'ja') if settings else 'ja'
        self.setWindowTitle(i18n_text(self.language, "settings_title", "設定"))
        self.resize(760, 540)
        self.settings = settings if settings else {}

        self.layout = QVBoxLayout(self)

        # 左: カテゴリ一覧 / 右: ページ切り替え
        body_row = QHBoxLayout()
        body_row.setSpacing(0)
        self.layout.addLayout(body_row, 1)

        # 左カラム(検索ボックス + カテゴリ一覧)を縦に積む
        left_col = QWidget()
        left_col.setFixedWidth(180)
        left_layout = QVBoxLayout(left_col)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        self.category_search = QLineEdit()
        self.category_search.setObjectName("settings_category_search")
        self.category_search.setPlaceholderText(
            i18n_text(self.language, "settings_search_placeholder", "設定を検索...")
        )
        self.category_search.setClearButtonEnabled(True)
        self.category_search.setStyleSheet(
            "QLineEdit#settings_category_search {"
            "  margin: 8px 8px 4px 8px; padding: 6px 8px; border-radius: 6px;"
            "  border: 1px solid rgba(128,128,128,0.3); background: rgba(0,0,0,0.10);"
            "}"
        )
        left_layout.addWidget(self.category_search)

        self.category_list = QListWidget()
        self.category_list.setObjectName("settings_category_list")
        self.category_list.setFrameShape(QFrame.Shape.NoFrame)
        self.category_list.setStyleSheet(
            "QListWidget#settings_category_list {"
            "  background: rgba(0,0,0,0.12); border-right: 1px solid rgba(128,128,128,0.25);"
            "  outline: none; padding: 6px 4px;"
            "}"
            "QListWidget#settings_category_list::item {"
            "  padding: 9px 12px; border-radius: 6px; margin: 1px 4px;"
            "}"
            "QListWidget#settings_category_list::item:selected {"
            "  background: rgba(128,128,128,0.28);"
            "}"
        )
        left_layout.addWidget(self.category_list, 1)
        body_row.addWidget(left_col)

        # カテゴリごとの検索キーワード(行インデックス -> 検索対象文字列)
        self._category_keywords = {}

        self.pages_stack = QStackedWidget()
        body_row.addWidget(self.pages_stack, 1)

        # 旧 QTabWidget 互換シム: 外部コード(main_window)が
        # dialog.tab_widget.setCurrentIndex(about_tab_index) を呼ぶため、
        # ページ切替と左カテゴリ選択の両方を同期させる小さなラッパーを噛ませる。
        self.tab_widget = _StackedTabShim(self)

        general_tab = QWidget()
        appearance_tab = QWidget()
        adblock_tab_page = QWidget()
        privacy_tab = QWidget()
        mouse_gesture_tab = QWidget()
        tools_tab = QWidget()
        release_notes_tab = QWidget()
        about_tab_page = QWidget()

        def _add_category(widget, label, icon_name=None, keywords=""):
            self.pages_stack.addWidget(widget)
            item = QListWidgetItem(label)
            if icon_name:
                try:
                    item.setIcon(qta.icon(icon_name, color="#a0a0a0"))
                except Exception:
                    pass
            self.category_list.addItem(item)
            row = self.pages_stack.count() - 1
            # ラベル + 補助キーワードを小文字でまとめて検索対象にする
            self._category_keywords[row] = (str(label) + " " + str(keywords)).lower()
            return row

        _add_category(
            general_tab, i18n_text(self.language, "tab_general", "一般"), "fa5s.cog",
            "general home page new tab url search engine startup session restore 起動 ホーム 検索エンジン セッション 言語 language",
        )
        _add_category(
            appearance_tab, i18n_text(self.language, "tab_appearance", "表示"), "fa5s.palette",
            "appearance theme dark light accent color font size tab bar 表示 テーマ ダーク ライト アクセント フォント 色",
        )
        _add_category(
            privacy_tab, i18n_text(self.language, "tab_privacy", "プライバシー"), "fa5s.user-shield",
            "privacy security tracking do not track cookie javascript permissions data clear プライバシー セキュリティ トラッキング クッキー 権限 削除",
        )
        _add_category(
            adblock_tab_page, i18n_text(self.language, "tab_adblock", "広告ブロック"), "fa5s.ban",
            "adblock ad block filter list easylist 広告 ブロック フィルタ リスト",
        )
        _add_category(
            mouse_gesture_tab, "マウスジェスチャー", "fa5s.hand-pointer",
            "mouse gesture binding マウス ジェスチャー 操作",
        )
        _add_category(
            tools_tab, i18n_text(self.language, "tab_tools", "ツール"), "fa5s.toolbox",
            "tools hub tab manager reader snapshot workspace translate stock benchmark download ツール リーダー スナップショット ワークスペース 翻訳 株価 ベンチマーク ダウンロード",
        )
        _add_category(
            release_notes_tab, i18n_text(self.language, "tab_new_features", "新機能一覧"), "fa5s.star",
            "release notes new features 新機能 更新",
        )
        self.about_tab_index = _add_category(
            about_tab_page, i18n_text(self.language, "tab_about", "VERXについて"), "fa5s.info-circle",
            "about version license update バージョン ライセンス アップデート 情報",
        )

        self.category_list.currentRowChanged.connect(self.pages_stack.setCurrentIndex)
        self.category_list.setCurrentRow(0)
        self.category_search.textChanged.connect(self._filter_categories)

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

        v098_group = QGroupBox("v0.9.8 の新機能")
        v098_layout = QVBoxLayout(v098_group)
        v098_label = QLabel(
            "<b>ブラウジング</b><br>"
            "• ページ内検索にヒット件数表示（例: 1 / 3）を追加<br>"
            "• 休止タブのサムネイル表示設定を実際の休止処理に反映<br>"
            "• セッション復元を拡張（ピン留め・タブグループ・分割ビューの状態を保存・復元）<br>"
            "• リーダーモードをテーマ追従（ダーク/ライト）と日本語読了時間に対応<br>"
            "<br><b>ツール・データ</b><br>"
            "• ダウンロード管理に一時停止/再開/キャンセルを追加し、履歴を保存・復元<br>"
            "• ブックマーク管理にインポート/エクスポート（HTML / JSON）を追加"
        )
        v098_label.setWordWrap(True)
        v098_layout.addWidget(v098_label)
        release_content_layout.addWidget(v098_group)

        today_group = QGroupBox("v0.9.7 の新機能")
        today_layout = QVBoxLayout(today_group)
        today_label = QLabel(
            "<b>ブラウジング・プライバシー</b><br>"
            "• ページ翻訳を刷新：ページ内の本文をその場で翻訳し、再実行で原文に戻せるように（翻訳先言語の選択・設定保存に対応）<br>"
            "• プロファイルごとに WebEngine データを分離（Cookie・キャッシュ・localStorage をプロファイル別に永続保存）<br>"
            "• 「閲覧データの削除」「Cookieを削除」を全プロファイル対象に拡大<br>"
            "• 強化トラッキング防止が広告ブロックOFF時に適用されない問題を修正<br>"
            "• Chromium セキュリティ修正版（QtWebEngine 6.140.0 / Chromium 140.0.7339.264）以降を必須化<br>"
            "<br><b>更新・ツール</b><br>"
            "• 自己アップデーターを実装：GitHub Releases から配布ファイルをダウンロードしてインストーラーを起動（.exe / .msi 対応）<br>"
            "• 株価表示ツールを非同期・並列取得＋キャッシュ化し、UIが固まらないように改善<br>"
            "• VerX Home のマーケットウォッチをバックグラウンド更新に変更<br>"
            "• 履歴ダイアログに「選択削除」「すべて削除」を追加<br>"
            "• 読了時間インサイト・セッション分析レポートを専用ダイアログ化（コピー・テキスト保存に対応）<br>"
            "• クイックメモに自動保存（デバウンス）と文字数・行数表示を追加<br>"
            "<br><b>設定・UI・拡張</b><br>"
            "• ショートカット一覧を実装と単一ソース化し、実際の割り当て 43 項目と一致するよう修正<br>"
            "• 英語UIを大幅拡充（メニュー・ツールバー・設定画面・管理ダイアログ・Tools Hub・オンボーディング）<br>"
            "• 部分一致による不自然な混在翻訳を防ぐよう i18n の置換ルールを改善<br>"
            "• VerX-API サンプル拡張（sample_extension.py）を同梱し、構文チェックを全 .py 対応に強化<br>"
            "• 不要な一時ファイルを削除"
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

        # --- ログへの導線(不具合報告用) ---
        log_row = QHBoxLayout()
        log_row.setContentsMargins(12, 6, 12, 10)
        open_log_btn = QPushButton(qta.icon("fa5s.folder-open"), i18n_text(self.language, "settings_open_log_folder", "ログフォルダを開く"))
        open_log_btn.setObjectName("secondary_btn")
        open_log_btn.clicked.connect(self._open_log_folder)
        copy_log_btn = QPushButton(qta.icon("fa5s.copy"), i18n_text(self.language, "settings_copy_log", "ログをコピー"))
        copy_log_btn.setObjectName("secondary_btn")
        copy_log_btn.clicked.connect(self._copy_log_to_clipboard)
        log_row.addWidget(open_log_btn)
        log_row.addWidget(copy_log_btn)
        log_row.addStretch(1)
        about_page_layout.addLayout(log_row)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.layout.addWidget(self.buttons)

    def clear_cookies(self):
        profiles = []
        parent = self.parent()
        if parent is not None and hasattr(parent, "_iter_web_profiles"):
            try:
                profiles = list(parent._iter_web_profiles())
            except Exception:
                profiles = []
        if not profiles:
            profiles = [QWebEngineProfile.defaultProfile()]
        for profile in profiles:
            try:
                store = profile.cookieStore()
                if store is not None:
                    store.deleteAllCookies()
            except Exception:
                pass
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

    def _open_log_folder(self):
        try:
            folder = os.path.dirname(LOG_FILE)
            os.makedirs(folder, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        except Exception as e:
            QMessageBox.warning(
                self,
                i18n_text(self.language, "settings_log_title", "ログ"),
                i18n_text(self.language, "settings_log_open_failed", "ログフォルダを開けませんでした:") + f"\n{e}",
            )

    def _copy_log_to_clipboard(self):
        # ログ末尾(直近)を読み取ってクリップボードへ。報告用に最大 200KB に制限。
        try:
            if not os.path.exists(LOG_FILE):
                QMessageBox.information(
                    self,
                    i18n_text(self.language, "settings_log_title", "ログ"),
                    i18n_text(self.language, "settings_log_empty", "まだログがありません。"),
                )
                return
            max_bytes = 200_000
            size = os.path.getsize(LOG_FILE)
            with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as f:
                if size > max_bytes:
                    f.seek(size - max_bytes)
                text = f.read()
            QApplication.clipboard().setText(text)
            QMessageBox.information(
                self,
                i18n_text(self.language, "settings_log_title", "ログ"),
                i18n_text(self.language, "settings_log_copied", "直近のログをクリップボードにコピーしました。"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                i18n_text(self.language, "settings_log_title", "ログ"),
                i18n_text(self.language, "settings_log_copy_failed", "ログのコピーに失敗しました:") + f"\n{e}",
            )

    def _filter_categories(self, text):
        """検索ボックスの入力でカテゴリを絞り込む。"""
        query = str(text or "").strip().lower()
        first_visible = -1
        for row in range(self.category_list.count()):
            item = self.category_list.item(row)
            if not query:
                match = True
            else:
                keywords = self._category_keywords.get(row, item.text().lower())
                match = query in keywords
            item.setHidden(not match)
            if match and first_visible < 0:
                first_visible = row
        # 現在選択中の項目が隠れたら、最初に見える項目へ移す
        current = self.category_list.currentRow()
        if first_visible >= 0:
            cur_item = self.category_list.item(current) if current >= 0 else None
            if cur_item is None or cur_item.isHidden():
                self.category_list.setCurrentRow(first_visible)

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

    def __init__(self, history_data, parent=None, main_window=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("履歴")
        self.resize(800, 600)
        source = list(history_data or [])
        self.history_data = sorted(source, key=lambda item: item.get('timestamp', ''), reverse=True)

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
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(self.on_item_double_clicked)
        layout.addWidget(self.table)

        row = QHBoxLayout()
        delete_btn = QPushButton("選択削除")
        delete_btn.setObjectName("secondary_btn")
        delete_btn.clicked.connect(self.delete_selected)
        row.addWidget(delete_btn)
        clear_btn = QPushButton("すべて削除")
        clear_btn.setObjectName("secondary_btn")
        clear_btn.clicked.connect(self.clear_all)
        row.addWidget(clear_btn)
        row.addStretch(1)
        close_btn = QPushButton("閉じる")
        close_btn.setObjectName("secondary_btn")
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        layout.addLayout(row)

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
            title_item.setData(
                Qt.ItemDataRole.UserRole,
                (str(item.get("url", "")), str(item.get("timestamp", ""))),
            )
            self.table.setItem(row_position, 0, title_item)
            self.table.setItem(row_position, 1, url_item)
            self.table.setItem(row_position, 2, date_item)
            url_item.setData(Qt.ItemDataRole.UserRole, item.get("url", ""))

    def _source_history(self):
        if self.main_window is not None and hasattr(self.main_window, "history"):
            return self.main_window.history
        return self.history_data

    def _save_source(self):
        if self.main_window is not None and hasattr(self.main_window, "save_history"):
            try:
                self.main_window.save_history()
            except Exception:
                pass

    def _reload_history_data(self):
        source = self._source_history()
        self.history_data = sorted(
            list(source),
            key=lambda item: item.get('timestamp', ''),
            reverse=True,
        )
        self.search_history(self.search_input.text())

    def delete_selected(self):
        keys = set()
        for item in self.table.selectedItems():
            if item.column() != 0:
                continue
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and len(data) == 2:
                keys.add(data)
        if not keys:
            return
        source = self._source_history()
        kept = [
            entry for entry in source
            if (str(entry.get("url", "")), str(entry.get("timestamp", ""))) not in keys
        ]
        if len(kept) == len(source):
            return
        if self.main_window is not None and hasattr(self.main_window, "history"):
            self.main_window.history = kept
        else:
            self.history_data = kept
        self._save_source()
        self._reload_history_data()

    def clear_all(self):
        source = self._source_history()
        if not source:
            return
        reply = QMessageBox.question(
            self,
            "履歴削除",
            "履歴をすべて削除しますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        if self.main_window is not None and hasattr(self.main_window, "history"):
            self.main_window.history = []
            self._save_source()
        else:
            self.history_data = []
        self._reload_history_data()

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
        import_btn = QPushButton("インポート")
        import_btn.setObjectName("secondary_btn")
        import_btn.clicked.connect(self.import_bookmarks)
        row.addWidget(import_btn)
        export_btn = QPushButton("エクスポート")
        export_btn.setObjectName("secondary_btn")
        export_btn.clicked.connect(self.export_bookmarks)
        row.addWidget(export_btn)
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

    @staticmethod
    def _bookmark_key(url):
        return str(url or "").strip().rstrip("/").lower()

    @staticmethod
    def _sanitize_import_entry(entry):
        if not isinstance(entry, dict):
            return None
        title = str(entry.get("title") or "").strip()
        url = str(entry.get("url") or entry.get("href") or "").strip()
        if not url:
            return None
        qurl = QUrl.fromUserInput(url)
        if not qurl.isValid() or not qurl.toString().strip():
            return None
        location = str(entry.get("location") or "menu").strip().lower()
        if location not in ("bar", "menu"):
            location = "menu"
        return {"title": title or url, "url": url, "location": location}

    def export_bookmarks(self):
        bookmarks = list(self.main_window.bookmarks)
        default_name = f"verx-bookmarks-{datetime.now().strftime('%Y%m%d-%H%M%S')}.html"
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        save_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "ブックマークをエクスポート",
            os.path.join(downloads, default_name),
            "HTML (*.html);;JSON (*.json);;All Files (*.*)",
        )
        if not save_path:
            return
        lower = save_path.lower()
        use_json = lower.endswith(".json") or (
            "json" in str(selected_filter or "").lower() and not lower.endswith((".html", ".htm"))
        )
        valid_bookmarks = [
            b for b in bookmarks
            if isinstance(b, dict) and str(b.get("url", "")).strip()
        ]
        try:
            if use_json:
                if not lower.endswith(".json"):
                    save_path += ".json"
                payload = [
                    {
                        "title": str(b.get("title", "Untitled")),
                        "url": str(b.get("url", "")),
                        "location": str(b.get("location", "menu")),
                    }
                    for b in valid_bookmarks
                ]
                with open(save_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
            else:
                if not lower.endswith((".html", ".htm")):
                    save_path += ".html"
                lines = [
                    "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
                    '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
                    "<TITLE>Bookmarks</TITLE>",
                    "<H1>Bookmarks</H1>",
                    "<DL><p>",
                ]
                for b in valid_bookmarks:
                    url = str(b.get("url", "")).strip()
                    title = html.escape(str(b.get("title") or "Untitled"), quote=True)
                    href = html.escape(url, quote=True)
                    loc = html.escape(str(b.get("location", "menu")), quote=True)
                    lines.append(f'    <DT><A HREF="{href}" VERX_LOCATION="{loc}">{title}</A>')
                lines.append("</DL><p>")
                with open(save_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
        except OSError as e:
            QMessageBox.warning(self, "エクスポート失敗", f"ブックマークを保存できませんでした。\n{e}")
            return
        QMessageBox.information(
            self,
            "エクスポート完了",
            f"{len(valid_bookmarks)} 件のブックマークをエクスポートしました。\n{save_path}",
        )

    def import_bookmarks(self):
        open_path, _ = QFileDialog.getOpenFileName(
            self,
            "ブックマークをインポート",
            "",
            "Bookmark Files (*.html *.htm *.json);;HTML (*.html *.htm);;JSON (*.json);;All Files (*.*)",
        )
        if not open_path:
            return
        try:
            if open_path.lower().endswith(".json"):
                with open(open_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    data = data.get("bookmarks", [])
                if not isinstance(data, list):
                    raise ValueError("JSON形式が不正です")
                entries = [self._sanitize_import_entry(item) for item in data]
            else:
                entries = self._parse_bookmarks_html(open_path)
        except Exception as e:
            QMessageBox.warning(self, "インポート失敗", f"ブックマークを読み込めませんでした。\n{e}")
            return

        entries = [entry for entry in entries if isinstance(entry, dict)]
        existing = {
            self._bookmark_key(b.get("url", ""))
            for b in self.main_window.bookmarks
            if isinstance(b, dict)
        }
        added = 0
        skipped = 0
        for entry in entries:
            key = self._bookmark_key(entry.get("url", ""))
            if not key or key in existing:
                skipped += 1
                continue
            self.main_window.bookmarks.append({
                "title": entry.get("title") or entry.get("url"),
                "url": entry.get("url"),
                "location": entry.get("location", "menu"),
            })
            existing.add(key)
            added += 1
        if added:
            self.main_window.save_bookmarks()
            self.main_window.refresh_bookmark_bar()
            self.populate()
        QMessageBox.information(
            self,
            "インポート完了",
            f"追加: {added} 件 / スキップ(重複・無効): {skipped} 件",
        )

    def _parse_bookmarks_html(self, path):
        from html.parser import HTMLParser

        class _BookmarkHTMLParser(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.items = []
                self._in_a = False
                self._href = ""
                self._verx_location = ""
                self._text_parts = []
                self._in_h3 = False
                self._h3_text = []
                self._h3_toolbar = False
                self.in_bar_folder = False

            def handle_starttag(self, tag, attrs):
                t = str(tag or "").lower()
                attr_map = {str(k).lower(): str(v or "") for k, v in attrs}
                if t == "a":
                    self._in_a = True
                    self._href = attr_map.get("href", "").strip()
                    self._verx_location = attr_map.get(
                        "verx_location",
                        attr_map.get("data-location", ""),
                    ).strip().lower()
                    self._text_parts = []
                elif t == "h3":
                    self._in_h3 = True
                    self._h3_text = []
                    self._h3_toolbar = str(
                        attr_map.get("personal_toolbar_folder", "")
                    ).lower() in ("true", "1", "yes")

            def handle_data(self, data):
                if self._in_a:
                    self._text_parts.append(data)
                if self._in_h3:
                    self._h3_text.append(data)

            def handle_endtag(self, tag):
                t = str(tag or "").lower()
                if t == "a" and self._in_a:
                    self._in_a = False
                    title = "".join(self._text_parts).strip()
                    if self._href:
                        location = self._verx_location
                        if location not in ("bar", "menu"):
                            location = "bar" if self.in_bar_folder else "menu"
                        self.items.append({
                            "title": title or self._href,
                            "url": self._href,
                            "location": location,
                        })
                    self._href = ""
                    self._verx_location = ""
                    self._text_parts = []
                elif t == "h3" and self._in_h3:
                    self._in_h3 = False
                    text = "".join(self._h3_text).strip()
                    lowered = text.lower()
                    self.in_bar_folder = (
                        bool(self._h3_toolbar)
                        or "bookmarks bar" in lowered
                        or "favorites bar" in lowered
                        or "ブックマーク バー" in text
                        or "ブックマークバー" in text
                    )
                    self._h3_text = []

        parser = _BookmarkHTMLParser()
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            parser.feed(f.read())
        parser.close()
        return [self._sanitize_import_entry(item) for item in parser.items]

# ============================================================
# WebEngineView (カスタム)
# ============================================================
class WebEngineView(QWebEngineView):
    loadFinishedSignal = Signal(dict)
    download_item_created = Signal(object, str)
    _handled_download_items = set()
    GESTURE_TRIGGER_DISTANCE = 80

    def __init__(self, is_private=False, download_panel=None, main_window=None, parent=None, profile=None):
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
        elif profile is not None:
            page = QWebEnginePage(profile, self)
            self.setPage(page)
            profile.downloadRequested.connect(self.handle_download)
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
                    retry_callback=self._retry_download_request,
                    pause_callback=getattr(download_item, "pause", None),
                    resume_callback=getattr(download_item, "resume", None),
                    cancel_callback=getattr(download_item, "cancel", None),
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

    def _make_close_button(self):
        """qtawesome の × アイコンを使ったタブ閉じるボタンを作る(VERX の流儀に統一)。"""
        btn = QToolButton(self)
        btn.setObjectName("tab_close_button")
        btn.setAutoRaise(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIcon(qta.icon("fa5s.times", color="#a0a0a0", color_active="#ffffff"))
        btn.setIconSize(QSize(11, 11))
        btn.setFixedSize(18, 18)
        btn.setStyleSheet(
            "QToolButton#tab_close_button { border: none; border-radius: 4px; }"
            "QToolButton#tab_close_button:hover { background-color: #4c4c4e; }"
        )
        return btn

    def tabInserted(self, index):
        super().tabInserted(index)
        if not self.tabsClosable():
            return
        # Qt 標準の閉じるボタンを qtawesome ベースの自前ボタンに差し替える
        existing = self.tabButton(index, QTabBar.ButtonPosition.RightSide)
        if isinstance(existing, QToolButton) and existing.objectName() == "tab_close_button":
            return
        btn = self._make_close_button()
        btn.clicked.connect(lambda _=False, b=btn: self._emit_close_for_button(b))
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, btn)

    def _emit_close_for_button(self, button):
        # ボタンが今どのタブに属しているかを実行時に解決して閉じる
        for i in range(self.count()):
            if self.tabButton(i, QTabBar.ButtonPosition.RightSide) is button:
                self.tabCloseRequested.emit(i)
                return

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
        self.download_panel = DownloadManagerPanel(main_window=self.main_window)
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


class TranslateDialog(QDialog):
    def __init__(self, parent=None, current_target="ja", languages=None):
        super().__init__(parent)
        self.setWindowTitle("ページ翻訳")
        self.resize(380, 170)
        layout = QVBoxLayout(self)

        info = QLabel("このページの本文をページ内で翻訳します。")
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QFormLayout()
        self.target_combo = QComboBox()
        for code, label in (languages or TRANSLATE_TARGET_LANGUAGES.items()):
            self.target_combo.addItem(label, code)
        index = self.target_combo.findData(str(current_target or "ja"))
        if index >= 0:
            self.target_combo.setCurrentIndex(index)
        form.addRow("翻訳先:", self.target_combo)
        layout.addLayout(form)

        note = QLabel("※ 翻訳には Google 翻訳の公開エンドポイントを利用します。")
        note.setStyleSheet("color: #a0a0a0; font-size: 9pt;")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button:
            ok_button.setText("翻訳")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_target_language(self):
        return str(self.target_combo.currentData() or "ja")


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
            if sys.platform.startswith("win"):
                preferred_suffixes = (".exe", ".msi")
            elif sys.platform == "darwin":
                preferred_suffixes = (".dmg", ".pkg", ".zip")
            else:
                preferred_suffixes = (".appimage", ".deb", ".rpm", ".tar.gz", ".zip")
            for item in assets:
                if not isinstance(item, dict):
                    continue
                dl = str(item.get("browser_download_url") or "").strip()
                if not dl:
                    continue
                asset_name = str(item.get("name") or "").strip()
                if not first_asset_url:
                    first_asset_url = dl
                    first_asset_name = asset_name
                if asset_name.lower().endswith(preferred_suffixes):
                    first_asset_url = dl
                    first_asset_name = asset_name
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


__all__ = [
    'UrlRequestInterceptor',
    'AdBlocker',
    'AboutTab',
    'ReportDialog',
    'ShortcutsDialog',
    'AutoRefreshDialog',
    'DownloadItemWidget',
    'DownloadManagerPanel',
    'NotesPanel',
    'ToolsHubPanel',
    'ExtensionManagerDialog',
    'TabManagerDialog',
    'SnapshotDialog',
    'WorkspaceManagerDialog',
    'SleepingTabsDialog',
    'CommandPaletteDialog',
    'ReadingListDialog',
    'BenchmarkWorker',
    'BenchmarkDialog',
    'StartupSplashCustomDialog',
    'SettingsDialog',
    'OnboardingWizardDialog',
    'HistoryDialog',
    'BookmarkManagerDialog',
    'WebEngineView',
    'FindWidget',
    'HorizontalLabelTabBar',
    'BookmarkSidePanel',
    'HistorySidePanel',
    'SiteRuleSidePanel',
    'SidePanel',
    'TranslateDialog',
    'UpdateCheckWorker',
]
