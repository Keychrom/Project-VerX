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


__all__ = [
    'DARK_STYLESHEET',
    'LIGHT_STYLESHEET',
    'CURRENT_THEME',
    '_normalize_hex_color',
    '_lighter_color',
    '_darker_color',
    'themed_stylesheet',
]
