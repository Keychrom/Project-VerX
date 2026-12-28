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
    ("完了", "Completed"),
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
    ("v0.9.8 の新機能", "New in v0.9.8"),
    ("v0.9.7 の新機能", "New in v0.9.7"),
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
    # メニュー・ツールバー
    ("ページ操作", "Page Tools"),
    ("拡張機能", "Extensions"),
    ("保存・共有", "Save & Share"),
    ("タブ・表示", "Tabs & View"),
    ("ライブラリ", "Library"),
    ("管理・分析", "Manage & Analyze"),
    ("ヘルプ", "Help"),
    ("終了", "Exit"),
    ("サイトルールセンター", "Site Rule Center"),
    ("サイト権限マネージャ", "Site Permission Manager"),
    ("ルール自動化", "Rule Automation"),
    ("拡張機能マネージャー", "Extension Manager"),
    ("プロファイル管理", "Profile Manager"),
    ("現在タブを複製 (Ctrl+Shift+D)", "Duplicate Current Tab (Ctrl+Shift+D)"),
    ("現在タブを複製", "Duplicate Current Tab"),
    ("分割ビュー切替 (Ctrl+\\)", "Toggle Split View (Ctrl+\\)"),
    ("分割ビュー切替", "Toggle Split View"),
    ("Tools Hubを開く", "Open Tools Hub"),
    ("リーディングリストを開く", "Open Reading List"),
    ("休止中のタブを管理", "Manage Sleeping Tabs"),
    ("株価表示ツール", "Stock Quotes"),
    ("アップデートを確認", "Check for Updates"),
    ("バルクURLオープナー", "Bulk URL Opener"),
    ("タブ健全性レポート", "Tab Health Report"),
    ("読了時間インサイト", "Reading Time Insight"),
    ("ランダムなブックマークを開く", "Open Random Bookmark"),
    ("重複タブを整理", "Clean Up Duplicate Tabs"),
    ("タブルーレット", "Tab Roulette"),
    ("フォーカスモード開始", "Start Focus Mode"),
    ("セッション分析レポートを作成", "Create Session Insight Report"),
    ("セッション分析レポート", "Session Insight Report"),
    ("VerX Homeをカスタマイズ", "Customize VerX Home"),
    ("ヘルプを開く", "Open Help"),
    ("ブックマークを管理...", "Manage Bookmarks..."),
    ("ブックマークバー", "Bookmarks Bar"),
    ("ブックマーク一覧", "All Bookmarks"),
    ("ブックマーク追加", "Add Bookmark"),
    ("左側のタブを閉じる", "Close Tabs to the Left"),
    ("タブを休止", "Sleep Tab"),
    ("タブを復帰", "Wake Tab"),
    ("タブグループ", "Tab Group"),
    # 設定・ダイアログ
    ("タブ自動休止", "Tab Auto-Sleep"),
    ("休止までの時間:", "Sleep After:"),
    ("ピン留めタブは自動休止しない", "Exclude pinned tabs from auto-sleep"),
    ("休止中のタブにサムネイルを表示", "Show thumbnails on sleeping tabs"),
    ("起動スプラッシュ:", "Startup Splash:"),
    ("Custom設定を開く...", "Open Custom Settings..."),
    ("※次回起動時に反映されます。", "Applies on next launch."),
    ("マウスジェスチャー", "Mouse Gestures"),
    ("マウスジェスチャーを有効化", "Enable Mouse Gestures"),
    ("JavaScriptを有効化", "Enable JavaScript"),
    ("'Do Not Track' ヘッダーを送信", "Send 'Do Not Track' header"),
    ("サイト別設定", "Per-site Settings"),
    ("サイトごとの設定（許可・ズーム等）", "Per-site settings (permissions, zoom, etc.)"),
    ("閲覧履歴", "Browsing History"),
    ("Cookie とサイトデータ", "Cookies and site data"),
    ("キャッシュされた画像とファイル", "Cached images and files"),
    ("訪問済みリンク（リンクの色）", "Visited links (link colors)"),
    ("閲覧データを削除", "Clear Browsing Data"),
    ("削除する項目を選択してください。この操作は元に戻せません。", "Select items to delete. This action cannot be undone."),
    ("削除する項目が選択されていません", "No items selected for deletion"),
    ("すべての閲覧データを削除...", "Clear All Browsing Data..."),
    ("ダウンロード自動仕分け", "Download Auto-Sort"),
    ("設定を検索...", "Search settings..."),
    ("現在のプロファイル:", "Current profile:"),
    ("新規作成", "New"),
    ("切替", "Switch"),
    ("プロファイル削除", "Delete Profile"),
    ("プロファイル名 (英数字/-/_):", "Profile name (alphanumeric/-/_):"),
    ("スナップショット差分", "Snapshot Diff"),
    ("テキスト差分チェッカー", "Text Diff Checker"),
    ("クイック文字列ユーティリティ", "Quick String Utilities"),
    ("すべてのCookieを削除しました。", "All cookies have been deleted."),
    ("Cookie削除", "Delete Cookies"),
    ("ダウンロード再試行", "Retry Download"),
    # ダイアログ共通・レポート・翻訳・メモ
    ("コピー", "Copy"),
    ("コピーしました", "Copied"),
    ("閉じる", "Close"),
    ("テキストを保存...", "Save as Text..."),
    ("テキストを保存", "Save Text"),
    ("保存しました", "Saved"),
    ("保存済み", "Saved"),
    ("保存済み ", "Saved "),
    ("レポートを保存", "Save Report"),
    ("保存失敗", "Save Failed"),
    ("レポートを保存できませんでした。", "Failed to save the report."),
    ("翻訳先:", "Translate to:"),
    ("翻訳", "Translate"),
    ("このページの本文をページ内で翻訳します。", "Translate this page's content in place."),
    ("※ 翻訳には Google 翻訳の公開エンドポイントを利用します。", "Uses Google Translate's public endpoint."),
    ("ページを翻訳しました", "Page translated"),
    ("原文に戻しました", "Restored the original text"),
    ("翻訳するテキストを収集中...", "Collecting text to translate..."),
    ("翻訳できるテキストが見つかりませんでした", "No translatable text was found"),
    ("翻訳対象のテキストを取得できませんでした", "Could not get the text to translate"),
    ("翻訳に失敗しました:", "Translation failed:"),
    ("翻訳結果を取得できませんでした", "Could not get translation results"),
    ("ページ翻訳を実行中です...", "Page translation is running..."),
    ("未保存（自動保存待ち...）", "Unsaved (waiting to autosave...)"),
    # サイドパネル・サイトルール・ダウンロード等
    ("サイトルール", "Site Rules"),
    ("履歴を削除", "Clear History"),
    ("完了を削除", "Delete Completed"),
    ("失敗を削除", "Delete Failed"),
    ("失敗を再試行", "Retry Failed"),
    ("履歴検索: ファイル名/URL/失敗理由", "Search downloads: filename/URL/failure reason"),
    ("ブックマークを検索（タイトル / URL / 保存先）", "Search bookmarks (title / URL / location)"),
    ("ブックマークを検索...", "Search bookmarks..."),
    ("ページ内を検索...", "Find in page..."),
    ("JavaScriptを許可", "Allow JavaScript"),
    ("このサイトをミュート", "Mute this site"),
    ("このサイト自動ミュートを解除", "Disable auto-mute for this site"),
    ("このサイト自動ミュートを有効化", "Enable auto-mute for this site"),
    ("自動ミュート", "Auto Mute"),
    ("自動Reader", "Auto Reader"),
    ("自動Split", "Auto Split"),
    ("分割ビューは無効です", "Split view is disabled"),
    ("現在", "Current"),
    ("読込", "Load"),
    ("通知を許可", "Allow Notifications"),
    ("通知", "Notifications"),
    ("拡張", "Extensions"),
    ("カメラ+マイク", "Camera + Microphone"),
    ("カメラ", "Camera"),
    ("マイク", "Microphone"),
    ("位置情報", "Location"),
    ("ズーム:", "Zoom:"),
    ("ダイアログ", "Dialogs"),
    ("すべて", "All"),
    ("中断", "Cancelled"),
    ("失敗", "Failed"),
    ("進行中", "In Progress"),
    # 設定画面・ショートカット・マウスジェスチャー
    ("サイドパネル切替 (Ctrl+Shift+S)", "Toggle Side Panel (Ctrl+Shift+S)"),
    ("履歴クリア", "Clear History"),
    ("User-Agentモード", "User-Agent Mode"),
    ("VerX-API の新機能", "New VerX-API Features"),
    ("※アクセントカラーの変更は再起動後に完全反映されます。", "Accent color changes take full effect after restart."),
    ("※言語変更は再起動後に完全反映されます。", "Language changes take full effect after restart."),
    ("なし", "None"),
    ("カスタム", "Custom"),
    ("カスタムUser-Agent", "Custom User-Agent"),
    ("コマンドパレットを有効化", "Enable Command Palette"),
    ("スロット 1:", "Slot 1:"),
    ("スロット 2:", "Slot 2:"),
    ("スロット 3:", "Slot 3:"),
    ("スロット 4:", "Slot 4:"),
    ("スロット 5:", "Slot 5:"),
    ("スロット 6:", "Slot 6:"),
    ("スロット 7:", "Slot 7:"),
    ("スロット 8:", "Slot 8:"),
    ("セッション分析レポートを有効化", "Enable Session Insight Report"),
    ("タブ健全性レポートを有効化", "Enable Tab Health Report"),
    ("タブ自動化機能を有効化（重複整理 / ルーレット / フォーカス）", "Enable Tab Automation (dedupe / roulette / focus)"),
    ("タブ複製機能を有効化", "Enable Duplicate Tab Tools"),
    ("ダウンロード自動仕分け設定を有効化", "Enable Download Auto-sort Settings"),
    ("デフォルト (Chromium)", "Default (Chromium)"),
    ("デフォルトに戻す", "Reset to Defaults"),
    ("バルクURLオープナーを有効化", "Enable Bulk URL Opener"),
    ("ベンチマーク機能を有効化", "Enable Benchmark"),
    ("ページ出力機能を有効化（スクリーンショット / HTML / PDF / ソース）", "Enable Page Export (screenshot / HTML / PDF / source)"),
    ("ホームカスタマイズ機能を有効化", "Enable Home Customization"),
    ("リーディングリスト機能を有効化", "Enable Reading List"),
    ("ログをコピー", "Copy Log"),
    ("ログフォルダを開く", "Open Log Folder"),
    ("一定時間非アクティブなタブを自動で休止する", "Automatically sleep inactive tabs after a while"),
    ("一括タブ機能を有効化（自動更新 / 全再読み込み / 全ミュート）", "Enable Bulk Tab Tools (auto-refresh / reload all / mute all)"),
    ("使える方向: L=左 / R=右 / U=上 / D=下  例: `L`, `DR`, `UDL`", "Directions: L=Left / R=Right / U=Up / D=Down  e.g. `L`, `DR`, `UDL`"),
    ("例: L / DR / UDL", "e.g. L / DR / UDL"),
    ("例: Mozilla/5.0 ...", "e.g. Mozilla/5.0 ..."),
    ("例: https://www.google.com", "e.g. https://www.google.com"),
    ("再読み込み - 現在のページを再読み込み", "Reload - Reload the current page"),
    ("割り当てをクリア", "Clear Assignments"),
    ("割り当て一覧", "Assignments"),
    ("右クリックを押したまま方向へドラッグして実行するマウスジェスチャーを設定します。", "Configure mouse gestures executed by right-click drag."),
    ("右クリックドラッグのマウスジェスチャーを有効化", "Enable right-click drag mouse gestures"),
    ("戻る - 履歴を1つ戻る", "Back - Go back one page"),
    ("新しいタブ - ホームを新しいタブで開く", "New Tab - Open Home in a new tab"),
    ("日本語", "Japanese"),
    ("分", " min"),
    ("最近の実装・強化一覧", "Recent Improvements"),
    ("未使用", "Unused"),
    ("株価表示ツールを有効化", "Enable Stock Quotes"),
    ("設定を開く - 設定ダイアログを開く", "Open Settings - Open the Settings dialog"),
    ("読了時間インサイトを有効化", "Enable Reading Time Insight"),
    ("進む - 履歴を1つ進む", "Forward - Go forward one page"),
    ("閉じたタブを復元 - 最後に閉じたタブを復元", "Reopen Closed Tab - Reopen the last closed tab"),
    ("タブを複製 - 現在のタブを複製する", "Duplicate Tab - Duplicate the current tab"),
    ("タブを閉じる - 現在のタブを閉じる", "Close Tab - Close the current tab"),
    (
        "🧩 <b>VerX-API を追加</b> - Python 製の拡張機能を VerX に読み込めるようになりました<br>⌨️ <b>拡張コマンド対応</b> - 拡張側から URL コマンドを登録して機能を追加できます<br>🖥️ <b>拡張ページ対応</b> - <code>verx://extension/...</code> で独自の内部ページを表示できます<br>🛠️ <b>管理ツールを追加</b> - 設定内ツールや <code>:ext-manage</code> から拡張の一覧確認、インポート、エクスポート、再読み込みが可能です<br>📘 <b>ガイドを同梱</b> - 詳細は <code>VERX_API_GUIDE.md</code> とサンプル拡張で確認できます<br>",
        "🧩 <b>VerX-API added</b> - Python extensions can now be loaded into VerX<br>⌨️ <b>Extension commands</b> - Extensions can register URL commands to add features<br>🖥️ <b>Extension pages</b> - Extensions can show custom internal pages at <code>verx://extension/...</code><br>🛠️ <b>Management tools</b> - View, import, export, and reload extensions from the settings tools or <code>:ext-manage</code><br>📘 <b>Bundled guide</b> - See <code>VERX_API_GUIDE.md</code> and the sample extension for details<br>",
    ),
    (
        "<b>プライバシー</b><br>• 強化トラッキング防止を追加（既知トラッカーを内蔵リストで遮断）<br>• ステータスバーにブロック数バッジを追加（現在ページの遮断件数を表示、各種トグルへ即アクセス）<br>• 全閲覧データ削除を追加（履歴・Cookie・キャッシュ・訪問済みリンク・サイト設定を選択削除）<br>• Do Not Track に加え Sec-GPC ヘッダの送信に対応<br><br><b>設定</b><br>• 設定画面を左カテゴリ式に全面刷新<br>• 設定内検索を追加（日本語・英語キーワードでカテゴリを絞り込み）<br>• 「VERXについて」からログフォルダを開く / ログをコピーする導線を追加<br><br><b>安定性</b><br>• 設定の読み込みを堅牢化（スキーマ検証 + 壊れた項目だけ部分復旧）<br>• 履歴・ブックマーク・セッションの読み込みを部分復旧化（壊れたエントリのみスキップ）<br>• メモ・スナップショット・ワークスペース・リーディングリストも部分復旧化<br>• クラッシュ時のログ出力を追加（アプリデータ領域に verx.log を記録）<br><br><b>その他</b><br>• 株価表示ツールを修正（認証不要の取得方式に変更、401エラーを解消）<br>• タブの閉じる（×）ボタンを qtawesome アイコンに統一<br>• 内部構成をモジュール分割（保守性向上、動作は従来どおり）",
        "<b>Privacy</b><br>• Added enhanced tracking protection (blocks known trackers with a built-in list)<br>• Added a block count badge in the status bar (shows blocks on the current page and quick access to toggles)<br>• Added clear-all-browsing-data (selectively clear history, cookies, cache, visited links, and site settings)<br>• Added Sec-GPC header support in addition to Do Not Track<br><br><b>Settings</b><br>• Redesigned settings into a left-category layout<br>• Added settings search (filter categories with Japanese/English keywords)<br>• Added quick actions from About VERX to open the log folder / copy the log<br><br><b>Stability</b><br>• Hardened settings loading (schema validation + partial recovery of broken items)<br>• Added partial recovery for history, bookmarks, and sessions (skip only broken entries)<br>• Added partial recovery for notes, snapshots, workspaces, and reading list<br>• Added crash logging to verx.log in the app data folder<br><br><b>Other</b><br>• Fixed the stock quotes tool (switched to an auth-free data source, resolving 401 errors)<br>• Unified tab close (×) buttons to qtawesome icons<br>• Split the internal structure into modules for maintainability (behavior unchanged)",
    ),
    (
        "<b>ブラウジング</b><br>• ページ内検索にヒット件数表示（例: 1 / 3）を追加<br>• 休止タブのサムネイル表示設定を実際の休止処理に反映<br>• セッション復元を拡張（ピン留め・タブグループ・分割ビューの状態を保存・復元）<br>• リーダーモードをテーマ追従（ダーク/ライト）と日本語読了時間に対応<br><br><b>ツール・データ</b><br>• ダウンロード管理に一時停止/再開/キャンセルを追加し、履歴を保存・復元<br>• ブックマーク管理にインポート/エクスポート（HTML / JSON）を追加",
        "<b>Browsing</b><br>• Added match count display to in-page find (e.g. 1 / 3)<br>• Made the sleeping-tab thumbnail setting actually affect tab sleep handling<br>• Expanded session restore to save and restore pinned tabs, tab groups, and split view state<br>• Added theme-aware styling (dark/light) and Japanese reading time to Reader Mode<br><br><b>Tools & Data</b><br>• Added pause/resume/cancel to downloads and persisted download history<br>• Added bookmark import/export (HTML / JSON) to Bookmark Manager",
    ),
    (
        "<b>ブラウジング・プライバシー</b><br>• ページ翻訳を刷新：ページ内の本文をその場で翻訳し、再実行で原文に戻せるように（翻訳先言語の選択・設定保存に対応）<br>• プロファイルごとに WebEngine データを分離（Cookie・キャッシュ・localStorage をプロファイル別に永続保存）<br>• 「閲覧データの削除」「Cookieを削除」を全プロファイル対象に拡大<br>• 強化トラッキング防止が広告ブロックOFF時に適用されない問題を修正<br>• Chromium セキュリティ修正版（QtWebEngine 6.140.0 / Chromium 140.0.7339.264）以降を必須化<br><br><b>更新・ツール</b><br>• 自己アップデーターを実装：GitHub Releases から配布ファイルをダウンロードしてインストーラーを起動（.exe / .msi 対応）<br>• 株価表示ツールを非同期・並列取得＋キャッシュ化し、UIが固まらないように改善<br>• VerX Home のマーケットウォッチをバックグラウンド更新に変更<br>• 履歴ダイアログに「選択削除」「すべて削除」を追加<br>• 読了時間インサイト・セッション分析レポートを専用ダイアログ化（コピー・テキスト保存に対応）<br>• クイックメモに自動保存（デバウンス）と文字数・行数表示を追加<br><br><b>設定・UI・拡張</b><br>• ショートカット一覧を実装と単一ソース化し、実際の割り当て 43 項目と一致するよう修正<br>• 英語UIを大幅拡充（メニュー・ツールバー・設定画面・管理ダイアログ・Tools Hub・オンボーディング）<br>• 部分一致による不自然な混在翻訳を防ぐよう i18n の置換ルールを改善<br>• VerX-API サンプル拡張（sample_extension.py）を同梱し、構文チェックを全 .py 対応に強化<br>• 不要な一時ファイルを削除",
        "<b>Browsing & Privacy</b><br>• Revamped page translation: translate page content in place and click again to restore the original text (choose target language and save it in settings)<br>• Isolated WebEngine data per profile (cookies, cache, and localStorage are persisted separately for each profile)<br>• Expanded Clear Browsing Data and Delete Cookies to cover all profiles<br>• Fixed enhanced tracking protection not being applied when ad blocking was off<br>• Required the Chromium security-fixed version (QtWebEngine 6.140.0 / Chromium 140.0.7339.264) or later<br><br><b>Updates & Tools</b><br>• Implemented a self-updater: downloads release assets from GitHub Releases and launches the installer (.exe / .msi support)<br>• Improved Stock Quotes with async, parallel fetching and caching so the UI no longer freezes<br>• Changed VerX Home Market Watch to update in the background<br>• Added Delete Selected and Delete All to the History dialog<br>• Turned Reading Time Insight and Session Insight Report into dedicated dialogs with copy and text export<br>• Added debounced autosave plus character and line counts to Quick Notes<br><br><b>Settings, UI & Extensions</b><br>• Unified the shortcut list with a single source of truth and matched it to the actual 43 bindings<br>• Expanded English UI (menus, toolbar, settings, management dialogs, Tools Hub, onboarding)<br>• Improved i18n replacement rules to prevent awkward mixed translations from partial matches<br>• Bundled the VerX-API sample extension (sample_extension.py) and extended syntax checks to all .py files<br>• Removed obsolete temporary files",
    ),
    # Tools Hub
    ("Slug化", "Slugify"),
    ("VerX-API 拡張の管理、インポート、エクスポートを行います。", "Manage, import, and export VerX-API extensions."),
    ("VerX-API: 利用不可", "VerX-API: Unavailable"),
    ("テキストA", "Text A"),
    ("テキストB", "Text B"),
    ("再読み込み", "Reload"),
    ("左右を入れ替え", "Swap Left/Right"),
    ("差分をコピー", "Copy Diff"),
    ("差分を比較", "Compare Diff"),
    ("差分結果...", "Diff Result..."),
    ("管理ツールを開く", "Open Management Tool"),
    ("統計", "Statistics"),
    ("行をソート", "Sort Lines"),
    ("行を逆順", "Reverse Lines"),
    ("重複行を除去", "Remove Duplicate Lines"),
    # 株価ツール
    ("株価表示ツール", "Stock Quotes"),
    ("銘柄コードを入力して検索。例: AAPL, NVDA, TSLA, 7203.T", "Enter a ticker symbol to search. e.g. AAPL, NVDA, TSLA, 7203.T"),
    ("銘柄コード (複数はカンマ区切り) 例: AAPL,MSFT,7203.T", "Ticker symbols (comma-separated) e.g. AAPL,MSFT,7203.T"),
    ("検索", "Search"),
    ("お気に入り更新", "Refresh Favorites"),
    ("お気に入り追加", "Add Favorite"),
    ("お気に入り削除", "Remove Favorite"),
    ("コード", "Symbol"),
    ("銘柄名", "Name"),
    ("現在値", "Price"),
    ("前日比", "Change"),
    ("市場", "Market"),
    ("時刻", "Time"),
    ("表示する銘柄がありません。", "No symbols to display."),
    ("銘柄コードを入力してください。", "Please enter a ticker symbol."),
    ("追加する銘柄コードを入力してください。", "Please enter a ticker symbol to add."),
    ("お気に入りを更新しました。", "Favorites updated."),
    ("削除するお気に入りを選択してください。", "Select a favorite to remove."),
    ("株価取得に失敗しました。時間を置いて再試行してください。", "Failed to fetch quotes. Please try again later."),
    (" 銘柄の株価を取得中...", " symbols: fetching quotes..."),
    ("株価取得に失敗しました: ", "Failed to fetch quotes: "),
    (" 件の株価を表示しました。", " quotes shown."),
    # 管理ダイアログ
    ("選択をピン切替", "Toggle Pin for Selected"),
    ("選択を複製", "Duplicate Selected"),
    ("選択を閉じる", "Close Selected"),
    ("閉じたタブを5件復元", "Restore 5 Closed Tabs"),
    ("スナップショットを選択すると本文サイズや差分概要を表示します。", "Select a snapshot to see content size and diff summary."),
    ("現在ページを再取得して比較", "Re-fetch Current Page and Compare"),
    ("直前との差分", "Diff with Previous"),
    ("スマート保存", "Smart Save"),
    ("ワークスペースを選択すると概要を表示します。", "Select a workspace to see its summary."),
    ("タイトルまたはURLで検索...", "Search by title or URL..."),
    ("優先度+1", "Priority +1"),
    ("既読/未読", "Toggle Read/Unread"),
    ("既読を一括削除", "Delete All Read"),
    ("実行", "Run"),
    ("機能検索、URL入力、または :command を実行...", "Search features, enter a URL, or run :command..."),
    ("現在のタブ構成からスマート命名でワークスペース保存", "Save current tabs as a workspace with a smart name"),
    ("VerX-API 拡張機能の一覧、インポート、エクスポート、再読み込みを行います。", "List, import, export, and reload VerX-API extensions."),
    ("インポート", "Import"),
    ("エクスポート", "Export"),
    ("ユーザー拡張フォルダを開く", "Open User Extensions Folder"),
    ("ログ", "Logs"),
    ("ブックマーク管理", "Manage Bookmarks"),
    ("保存先切替", "Toggle Location"),
    ("編集", "Edit"),
    ("選択削除", "Delete Selected"),
    ("履歴をすべて削除しますか？", "Delete all browsing history?"),
    # ベンチマーク・オンボーディング
    ("CPU整数/浮動小数点・ハッシュ・JSON・正規表現・圧縮・メモリ帯域・I/O・AST・ソート・差分解析を計測します。", "Measures CPU integer/float, hashing, JSON, regex, compression, memory bandwidth, I/O, AST, sorting, and diff parsing."),
    ("CSV保存", "Save CSV"),
    ("プリセット:", "Preset:"),
    ("実行時間 目安: 40-110秒 / サンプル 4 回", "Estimated time: 40-110s / 4 samples"),
    ("比較: -", "Compare: -"),
    ("総合スコア: -", "Overall Score: -"),
    ("「完了」を押すと設定が保存されます。後からでも設定画面で変更できます。", "Press \"Finish\" to save your settings. You can change them later in Settings."),
    ("このウィザードで、よく使う設定をまとめて決められます。", "Use this wizard to set up common options in one place."),
    ("これで初期設定は完了です。", "Initial setup is complete."),
    ("・ホームURL\n・検索エンジン\n・外観テーマ\n・プライバシー設定\n・主要ツールの有効/無効\n", "• Home URL\n• Search engine\n• Appearance theme\n• Privacy settings\n• Enable/disable key tools\n"),
    ("初回設定をガイドします。下の「次へ」「戻る」で進んでください。", "Let's walk through the initial setup. Use Next and Back below."),
    # ダウンロード操作・ブックマーク入出力
    ("再開", "Resume"),
    ("キャンセル", "Cancel"),
    ("再試行", "Retry"),
    ("ブックマークをエクスポート", "Export Bookmarks"),
    ("ブックマークをインポート", "Import Bookmarks"),
    ("エクスポート失敗", "Export Failed"),
    ("インポート失敗", "Import Failed"),
    ("エクスポート完了", "Export Complete"),
    ("インポート完了", "Import Complete"),
]

def _ui_text_map(lang):
    mapping = {}
    for ja_text, en_text in UI_TEXT_PAIRS:
        mapping[ja_text] = en_text if lang == "en" else ja_text
        mapping[en_text] = ja_text if lang == "ja" else en_text
    return mapping

def _is_dynamic_text_fragment(src):
    """「件削除しました」のような動的メッセージ断片かを判定する。

    通常のラベル(「新しいタブ」など)を文中に部分置換すると
    「New Tab - ホームをNew Tabで開く」のように文が混ざるため、
    部分置換は動的メッセージの断片にだけ許可する。
    """
    if not src:
        return False
    if src[0].isspace() or src[-1].isspace():
        return True
    if ":" in src or "：" in src:
        return True
    for token in ("ました", "します", "ですか", "ください", "下さい", "件"):
        if token in src:
            return True
    if src.startswith("変更あり") or src.startswith("残り"):
        return True
    return False


def localize_text_value(text, lang):
    if not isinstance(text, str) or not text:
        return text
    m = _ui_text_map(lang)
    if text in m:
        return m[text]
    out = text
    for src, dst in sorted(m.items(), key=lambda x: len(x[0]), reverse=True):
        if len(src) < 4 or not _is_dynamic_text_fragment(src):
            continue
        if src in out:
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
        if isinstance(widget, QSpinBox):
            suffix = widget.suffix()
            if suffix:
                widget.setSuffix(localize_text_value(suffix, lang))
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
