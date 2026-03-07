
import sys
from cx_Freeze import setup, Executable

# Keep this GUID stable across all future versions of VERX MSI.
# If this value changes, Windows Installer treats it as a different product line.
MSI_UPGRADE_CODE = "{5D11E2A9-6638-4E53-88E0-51A1F24AE8AB}"
APP_NAME = "VERX"
APP_VERSION = "0.8.4"
APP_DESCRIPTION = "VERX Application"

# Dependencies are automatically detected, but it might need fine tuning.
# Add files that your application needs to the "include_files" list
build_exe_options = {
    "packages": ["PySide6.QtWidgets", "PySide6.QtCore", "PySide6.QtGui"],
    "include_files": [
        "VERX.ico",
        "VERX.png",
    ],
}

# Options for creating the MSI installer
bdist_msi_options = {
    "upgrade_code": MSI_UPGRADE_CODE,
    "data": {
        "Shortcut": [
            (
                "DesktopShortcut",        # Shortcut
                "DesktopFolder",          # Directory
                "VERX",                   # Name
                "TARGETDIR",              # Component
                "[TARGETDIR]verx.exe",    # Target
                None,                     # Arguments
                "VERX Application",       # Description
                None,                     # Hotkey
                None,                     # Icon
                None,                     # IconIndex
                None,                     # ShowCmd
                "TARGETDIR",              # WkDir
            ),
            (
                "ProgramMenuShortcut",    # Shortcut
                "ProgramMenuFolder",      # Directory
                "VERX",                   # Name
                "TARGETDIR",              # Component
                "[TARGETDIR]verx.exe",    # Target
                None,                     # Arguments
                "VERX Application",       # Description
                None,                     # Hotkey
                None,                     # Icon
                None,                     # IconIndex
                None,                     # ShowCmd
                "TARGETDIR",              # WkDir
            ),
        ]
    }
}

# base="gui" should be used only for Windows GUI app
base = None
if sys.platform == "win32":
    base = "gui"

setup(
    name=APP_NAME,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options,
    },
    executables=[Executable("verx.py", base=base, icon="VERX.ico")],
)
