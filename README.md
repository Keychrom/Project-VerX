# VERX

VERX は `PySide6` と `QtWebEngine` で構築されたデスクトップブラウザアプリです。  
単一ファイル実装（`verx.py`）を中心に、タブ操作・ツールハブ・ワークスペース管理などを備えています。

## 主な機能

- マルチタブブラウジング
- 設定画面（一般/表示/広告ブロック/プライバシー/ツール）
- Tools Hub / Tab Manager
- Reader Mode
- ページスナップショット管理
- ワークスペース保存・復元
- ページ翻訳（機能フラグで有効化）
- 日本語/英語UI切替

## 必要環境

- Python 3.10 以上（推奨）
- pip
- OS: macOS / Windows / Linux（PySide6 が動作する環境）

## セットアップ

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

## 起動方法

```bash
python verx.py
```

## 配布用ビルド（cx_Freeze）

実行ファイルを作る:

```bash
python setup.py build
```

Windows 向け MSI を作る（標準 MSI UI）:

```bash
python setup.py bdist_msi
```

バージョンを一時上書きして作る場合:

```bash
set VERX_VERSION=0.8.5
python setup.py bdist_msi
```

## モダン見た目の Windows インストーラー（Inno Setup）

`cx_Freeze` の MSI UI は Windows Installer 標準のため外観カスタマイズが限定的です。  
見た目を新しくしたい場合は Inno Setup を利用します。

### 事前準備

1. Inno Setup 6 をインストール
2. `ISCC.exe` が PATH に無い場合は環境変数 `INNO_SETUP_ISCC` にフルパスを設定

### ビルド

MSI のみ作る（既定）:

```bash
py scripts/build_installer.py
```

Inno Setup EXE のみ作る:

```bash
py scripts/build_installer.py --target inno
```

MSI と Inno Setup EXE の両方を作る:

```bash
py scripts/build_installer.py --target both
```

バッチから実行する場合:

```bash
build_installer.bat --target both
```

生成物:

- `dist/VERX-Setup-<version>.exe`

補足:

- Inno Setup スクリプトは `installer/VERX.iss`
- バージョンは `setup.py` の `APP_VERSION`（または環境変数 `VERX_VERSION`）を参照

## データ保存ファイル

アプリ実行中に以下の JSON ファイルがプロジェクト直下に生成されます。

- `settings.json`
- `history.json`
- `bookmarks.json`
- `session.json`
- `session_state.json`
- `notes.json`
- `snapshots.json`
- `workspaces.json`
- `reading_list.json`

## プロジェクト構成

- `verx.py`: メインアプリケーション本体
- `setup.py`: cx_Freeze 用ビルド設定
- `VERX.ico` / `VERX.png`: アプリアセット

## 補足

- 現在の既定バージョンは `setup.py` の `APP_VERSION` で管理しています。
- 依存関係は `requirements.txt` で管理しています。
