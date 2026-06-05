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


__all__ = [
    'I18N',
    'i18n_text',
    'UI_TEXT_PAIRS',
    '_ui_text_map',
    'localize_text_value',
    'localize_widget_tree',
    '_I18N_PATCHED',
    '_ORIG_MB_INFORMATION',
    '_ORIG_MB_WARNING',
    '_ORIG_MB_CRITICAL',
    '_ORIG_MB_QUESTION',
    '_ORIG_INPUT_GETTEXT',
    '_ORIG_FILE_GETSAVE',
    '_ORIG_FILE_GETOPEN',
    'current_app_language',
    '_translate_dialog_text',
    'patch_dialog_i18n',
]
