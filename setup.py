
import sys
from cx_Freeze import setup, Executable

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
    name="VERX",
    version="0.9",
    description="VERX Application",
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options,
    },
    executables=[Executable("verx.py", base=base, icon="VERX.ico")],
)
