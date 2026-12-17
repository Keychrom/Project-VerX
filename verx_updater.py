"""VERX 自己アップデーター。

VerX 本体から以下の引数で起動され、GitHub Releases の配布ファイルを
ダウンロードしてインストーラーを起動する。

    verx_updater.py --repo owner/repo --current-version 0.9.7
                    --latest-version 0.9.7 --release-url https://...
                    --asset-url https://... --asset-name VERX-Setup-0.9.7.exe
                    --parent-pid 1234
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import unquote, urlparse


class DownloadCancelled(Exception):
    pass


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="VERX updater")
    parser.add_argument("--repo", default="")
    parser.add_argument("--current-version", default="")
    parser.add_argument("--latest-version", default="")
    parser.add_argument("--release-url", default="")
    parser.add_argument("--asset-url", default="")
    parser.add_argument("--asset-name", default="")
    parser.add_argument("--parent-pid", type=int, default=0)
    return parser.parse_args(argv)


def _user_agent():
    return "VerX-Updater/1.0"


def _platform_suffixes():
    if sys.platform.startswith("win"):
        return (".exe", ".msi")
    if sys.platform == "darwin":
        return (".dmg", ".pkg", ".zip")
    return (".appimage", ".deb", ".rpm", ".tar.gz", ".zip")


def pick_asset(assets):
    """配布ファイルの中から現在の OS に合うものを選ぶ。"""
    if not isinstance(assets, list):
        return "", ""
    suffixes = _platform_suffixes()
    fallback_url = ""
    fallback_name = ""
    for item in assets:
        if not isinstance(item, dict):
            continue
        url = str(item.get("browser_download_url") or "").strip()
        if not url:
            continue
        name = str(item.get("name") or "").strip() or Path(urlparse(url).path).name
        if not fallback_url:
            fallback_url, fallback_name = url, name
        lower = name.lower()
        if lower.endswith(suffixes):
            return url, name
    return fallback_url, fallback_name


def fetch_latest_asset(repo):
    if not repo:
        return "", ""
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": _user_agent(),
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    if not isinstance(data, dict):
        return "", ""
    return pick_asset(data.get("assets"))


def updates_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        root = os.path.join(base, "VERX")
    elif sys.platform == "darwin":
        root = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "VERX")
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        root = os.path.join(xdg, "verx") if xdg else os.path.join(os.path.expanduser("~"), ".local", "share", "verx")
    return os.path.join(root, "updates")


def safe_asset_filename(asset_name, asset_url):
    name = str(asset_name or "").strip()
    if not name:
        name = unquote(Path(urlparse(str(asset_url or "")).path).name)
    name = os.path.basename(name.replace("\\", "/")).strip()
    cleaned = "".join(ch if ch.isalnum() or ch in "._-+()" else "_" for ch in name)
    return cleaned or "verx-update.bin"


def download_file(url, dest, progress_cb=None):
    """dest へダウンロードする。progress_cb(downloaded_bytes, total_bytes) を呼ぶ。"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
        os.replace(part, dest)
        return downloaded
    except Exception:
        try:
            if part.exists():
                part.unlink()
        except OSError:
            pass
        raise


def wait_for_process_exit(pid, timeout=15.0):
    if not pid or pid <= 0:
        return True
    deadline = time.time() + max(0.0, timeout)
    if sys.platform.startswith("win"):
        import ctypes

        SYNCHRONIZE = 0x00100000
        WAIT_OBJECT_0 = 0x00000000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if not handle:
            return True
        try:
            while time.time() < deadline:
                if kernel32.WaitForSingleObject(handle, 250) == WAIT_OBJECT_0:
                    return True
            return False
        finally:
            kernel32.CloseHandle(handle)
    while time.time() < deadline:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return True
        time.sleep(0.25)
    return False


def build_installer_command(installer_path):
    path = Path(installer_path)
    suffix = path.suffix.lower()
    if suffix == ".msi":
        return ["msiexec", "/i", str(path), "/qb"]
    if suffix == ".exe":
        cmd = [str(path)]
        lower = path.name.lower()
        if "setup" in lower or "installer" in lower:
            # Inno Setup 系インストーラー向けの非対話スイッチ
            cmd += ["/SILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"]
        return cmd
    return []


def _fallback_console(args, asset_url, asset_name):
    print("VERX Updater")
    print(f"Current: {args.current_version} -> Latest: {args.latest_version}")
    if not asset_url:
        print("配布ファイルが見つかりません。リリースページを開きます。")
        if args.release_url:
            webbrowser.open(args.release_url)
        return 1
    dest = Path(updates_dir()) / safe_asset_filename(asset_name, asset_url)
    print(f"Downloading {asset_url} -> {dest}")
    try:
        download_file(asset_url, dest)
        cmd = build_installer_command(dest)
        if not cmd:
            print("この配布ファイルは自動インストールに対応していません。")
            return 1
        wait_for_process_exit(args.parent_pid)
        subprocess.Popen(cmd)
        return 0
    except Exception as e:
        print(f"更新に失敗しました: {e}")
        return 1


def run_gui(args, qt_app):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox, QProgressDialog

    asset_url = str(args.asset_url or "").strip()
    asset_name = str(args.asset_name or "").strip()
    if not asset_url and args.repo:
        try:
            asset_url, asset_name = fetch_latest_asset(args.repo)
        except Exception:
            pass

    if not asset_url:
        if args.release_url:
            QMessageBox.information(
                None,
                "VERX アップデーター",
                "配布ファイルが見つからないため、リリースページを開きます。",
            )
            webbrowser.open(args.release_url)
        else:
            QMessageBox.warning(
                None,
                "VERX アップデーター",
                "ダウンロードできる配布ファイルが見つかりませんでした。",
            )
        return 1

    version_text = ""
    if args.current_version or args.latest_version:
        version_text = f"\n現在: {args.current_version or '?'} -> 最新: {args.latest_version or '?'}"
    answer = QMessageBox.question(
        None,
        "VERX アップデート",
        f"新しいバージョンの準備ができています。{version_text}\n\n"
        f"{asset_name or 'インストーラー'} をダウンロードしてインストールしますか？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return 0

    filename = safe_asset_filename(asset_name, asset_url)
    dest = Path(updates_dir()) / filename
    progress = QProgressDialog("ダウンロードを準備中...", "キャンセル", 0, 100)
    progress.setWindowTitle("VERX アップデート")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(0)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    progress.setValue(0)
    progress.show()

    def on_progress(done, total):
        if progress.wasCanceled():
            raise DownloadCancelled()
        mb = done / (1024 * 1024)
        if total > 0:
            progress.setRange(0, 100)
            progress.setValue(min(100, int(done * 100 / total)))
            progress.setLabelText(
                f"{filename} をダウンロード中... {mb:.1f} / {total / (1024 * 1024):.1f} MB"
            )
        else:
            progress.setRange(0, 0)
            progress.setLabelText(f"{filename} をダウンロード中... {mb:.1f} MB")
        qt_app.processEvents()

    try:
        downloaded = download_file(asset_url, dest, progress_cb=on_progress)
    except DownloadCancelled:
        progress.close()
        return 0
    except Exception as e:
        progress.close()
        QMessageBox.critical(
            None,
            "VERX アップデート",
            f"ダウンロードに失敗しました。\n{e}",
        )
        if args.release_url:
            webbrowser.open(args.release_url)
        return 1
    progress.close()

    cmd = build_installer_command(dest)
    if not cmd:
        QMessageBox.warning(
            None,
            "VERX アップデート",
            f"この配布ファイルは自動インストールに対応していません。\n{dest}",
        )
        if args.release_url:
            webbrowser.open(args.release_url)
        return 1

    if not wait_for_process_exit(args.parent_pid):
        pass  # アプリがまだ終了していなくても、インストーラー側の終了処理に任せる

    try:
        subprocess.Popen(cmd)
    except Exception as e:
        QMessageBox.critical(
            None,
            "VERX アップデート",
            f"インストーラーを起動できませんでした。\n{e}\n保存先: {dest}",
        )
        return 1

    QMessageBox.information(
        None,
        "VERX アップデート",
        f"インストーラーを起動しました ({downloaded / (1024 * 1024):.1f} MB)。\n"
        "画面の指示に従って更新を完了してください。",
    )
    return 0


def main(argv=None):
    args = parse_args(argv)
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication(sys.argv[:1])
        app.setApplicationName("VERX Updater")
        return run_gui(args, app)
    except ImportError:
        asset_url = str(args.asset_url or "").strip()
        asset_name = str(args.asset_name or "").strip()
        if not asset_url and args.repo:
            try:
                asset_url, asset_name = fetch_latest_asset(args.repo)
            except Exception:
                pass
        return _fallback_console(args, asset_url, asset_name)


if __name__ == "__main__":
    raise SystemExit(main())
