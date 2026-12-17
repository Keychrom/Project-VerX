
import os
import sys
from pathlib import Path

from cx_Freeze import Executable, setup

# Keep this GUID stable across all future versions of VERX MSI.
# If this value changes, Windows Installer treats it as a different product line.
MSI_UPGRADE_CODE = "{5D11E2A9-6638-4E53-88E0-51A1F24AE8AB}"

APP_NAME = "VERX"
APP_VERSION = os.environ.get("VERX_VERSION", "0.9.7")
APP_DESCRIPTION = "VERX Application"
APP_PUBLISHER = "Studio Nosa"

ROOT_DIR = Path(__file__).resolve().parent


def existing_include_files():
    files = []
    for rel_path in ("VERX.ico", "VERX.png"):
        abs_path = ROOT_DIR / rel_path
        if abs_path.exists():
            files.append(rel_path)
    # サンプル拡張などの単体ファイルだけを同梱する（__pycache__ 等は含めない）
    extensions_dir = ROOT_DIR / "VERX" / "extensions"
    if extensions_dir.is_dir():
        for item in sorted(extensions_dir.iterdir()):
            if item.is_file():
                files.append((str(item), f"VERX/extensions/{item.name}"))
    return files


build_exe_options = {
    "packages": [
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
    ],
    "excludes": ["tkinter", "unittest", "pydoc_data"],
    # verx.py was split into these sibling modules; make sure cx_Freeze bundles them.
    "includes": [
        "paths",
        "datastore",
        "config",
        "i18n",
        "theme",
        "widgets",
        "extensions",
        "main_window",
    ],
    "include_files": existing_include_files(),
    "include_msvcr": True,
    "optimize": 1,
}

bdist_msi_options = {
    "upgrade_code": MSI_UPGRADE_CODE,
    "all_users": True,
    "install_icon": "VERX.ico",
    "summary_data": {
        "author": APP_PUBLISHER,
        "comments": APP_DESCRIPTION,
        "keywords": "browser,verx,qt,pyside6",
    },
    "data": {
        "Shortcut": [
            (
                "DesktopShortcut",
                "DesktopFolder",
                APP_NAME,
                "TARGETDIR",
                "[TARGETDIR]verx.exe",
                None,
                APP_DESCRIPTION,
                None,
                None,
                None,
                None,
                "TARGETDIR",
            ),
            (
                "ProgramMenuShortcut",
                "ProgramMenuFolder",
                APP_NAME,
                "TARGETDIR",
                "[TARGETDIR]verx.exe",
                None,
                APP_DESCRIPTION,
                None,
                None,
                None,
                None,
                "TARGETDIR",
            ),
        ]
    },
}

# cx_Freeze (current versions) expects "gui" for Windows GUI apps.
base = "gui" if sys.platform == "win32" else None

setup(
    name=APP_NAME,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
    options={"build_exe": build_exe_options, "bdist_msi": bdist_msi_options},
    executables=[
        Executable(
            script="verx.py",
            target_name="verx.exe",
            base=base,
            icon="VERX.ico",
            shortcut_name=APP_NAME,
            shortcut_dir="ProgramMenuFolder",
        ),
        Executable(
            script="verx_updater.py",
            target_name="verx_updater.exe",
            base=base,
            icon="VERX.ico",
        ),
    ],
)
