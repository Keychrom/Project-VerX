import argparse
import glob
import os
import re
import subprocess
import sys


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SETUP_PY = os.path.join(ROOT_DIR, "setup.py")
ISS_FILE = os.path.join(ROOT_DIR, "installer", "VERX.iss")


def read_app_version():
    try:
        with open(SETUP_PY, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return "0.9.3"
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text)
    if m:
        return m.group(1).strip()
    m = re.search(r'version\s*=\s*"([^"]+)"', text)
    if m:
        return m.group(1).strip()
    return "0.9.3"


def find_build_dir():
    candidates = [p for p in glob.glob(os.path.join(ROOT_DIR, "build", "exe.*")) if os.path.isdir(p)]
    if not candidates:
        return ""
    candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return candidates[0]


def find_iscc():
    env_path = os.environ.get("INNO_SETUP_ISCC", "").strip()
    if env_path and os.path.exists(env_path):
        return env_path
    common = [
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    for path in common:
        if os.path.exists(path):
            return path
    return "ISCC.exe"


def run(cmd, cwd=None):
    print(">>", " ".join(cmd))
    return subprocess.check_call(cmd, cwd=cwd or ROOT_DIR)


def main():
    parser = argparse.ArgumentParser(description="Build VERX installer with cx_Freeze + Inno Setup.")
    parser.add_argument(
        "--target",
        choices=["msi", "inno", "both"],
        default="msi",
        help="Installer target. Default: msi",
    )
    parser.add_argument("--skip-build", action="store_true", help="Skip cx_Freeze build step for Inno Setup.")
    parser.add_argument("--version", default="", help="Override installer version.")
    parser.add_argument("--iscc", default="", help="Path to ISCC.exe")
    args = parser.parse_args()

    if args.target in ("msi", "both"):
        run([sys.executable, "setup.py", "bdist_msi"], cwd=ROOT_DIR)

    if args.target in ("inno", "both"):
        if not args.skip_build:
            run([sys.executable, "setup.py", "build"], cwd=ROOT_DIR)

        build_dir = find_build_dir()
        if not build_dir:
            print("ERROR: build/exe.* directory was not found. Run setup.py build first.")
            return 1

        version = (args.version or read_app_version()).strip() or "0.9.3"
        iscc = args.iscc.strip() or find_iscc()

        cmd = [
            iscc,
            f"/DMyAppVersion={version}",
            f"/DMySourceDir={build_dir}",
            ISS_FILE,
        ]
        run(cmd, cwd=ROOT_DIR)

    print("\nInstaller build completed. Output folder: dist/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
