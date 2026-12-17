# VERX

VERX は `PySide6` と `QtWebEngine` で構築されたデスクトップブラウザアプリです。
タブ操作・ツールハブ・ワークスペース管理に加え、プライバシー保護機能や設定の自動復旧など、日常使いに耐える機能を備えています。

## 主な機能

### ブラウジング

- マルチタブブラウジング、タブのグループ化・並べ替え
- セッション復元（クラッシュ後の自動復元を含む）
- タブ自動休止（メモリ節約）
- 分割ビュー（縦/横）
- マウスジェスチャー
- コマンドパレット
- 日本語 / 英語 UI 切替、ダーク / ライトテーマ

### プライバシーとセキュリティ

- 広告ブロック（EasyList 互換のブロックリストに対応）
- 強化トラッキング防止（既知トラッカーを内蔵リストで遮断）
- ステータスバーのブロック数バッジ（現在ページの遮断件数を表示・各種トグルへのクイックアクセス）
- Do Not Track / Sec-GPC ヘッダ送信
- ワンクリックでの閲覧データ削除（履歴・Cookie・キャッシュ・訪問済みリンク・サイト設定を選択削除）
- サイトごとの権限・ズーム・JavaScript 設定

### ツール

- Tools Hub / Tab Manager
- Reader Mode（リーダーモード）
- ページスナップショット管理
- ワークスペース保存・復元
- ページ翻訳（機能フラグで有効化）
- リーディングリスト
- 株価表示ツール
- ベンチマークツール、ダウンロード自動振り分け など

各ツールは設定画面の「ツール」カテゴリで個別に有効化 / 無効化できます。

## 必要環境

- Python 3.10 以上（推奨）
- `uv`（推奨）または `pip`
- OS: macOS / Windows / Linux（PySide6 が動作する環境）

## セットアップ

[Astral uv](https://github.com/astral-sh/uv) を使う場合:

```bash
uv venv
uv pip install -r requirements.txt
```

`pip` を使う場合:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

実行時の主な依存は `PySide6`（6.12.1 以上。Chromium のセキュリティ修正を含む QtWebEngine 6.140.0 以降）と `qtawesome`（1.3 以上）です。`requirements.txt` にはビルド/パッケージング用の `cx-Freeze`（7.0 以上）も含まれており、`uv pip install -r requirements.txt`（または `pip install -r requirements.txt`）で実行・ビルドの両方に必要なものがまとめて入ります。

## 起動方法

```bash
uv run python verx.py
```

仮想環境を有効化している場合は `python verx.py` でも起動できます。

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
set VERX_VERSION=0.9.7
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

## データ保存

ユーザーデータは SQLite データベース（`verx_data.db`）に保存され、保存先は OS ごとのアプリケーションデータ領域です。

- Windows: `%LOCALAPPDATA%\VERX`
- macOS: `~/Library/Application Support/VERX`
- Linux: `$XDG_DATA_HOME/verx`（未設定時は `~/.local/share/verx`）

保存される主なデータは、設定・履歴・ブックマーク・セッション・メモ・スナップショット・ワークスペース・リーディングリスト・ベンチマーク履歴・拡張機能ストレージなどです。

旧バージョンが同フォルダに残した個別の JSON ファイル（`settings.json`、`history.json` など）は、初回起動時に DB へ自動移行されます。設定・履歴・ブックマーク・セッションの各データは、一部が破損していても壊れたエントリだけをスキップして読み込みを継続します。

## プロジェクト構成

VERX はかつて単一ファイル（`verx.py`）でしたが、保守性のため機能ごとのモジュールに分割されています。

- `verx.py`: エントリポイント
- `verx_updater.py`: 自己アップデーター（配布ファイルのダウンロードとインストーラー起動）
- `theme.py`: テーマ定義・スタイルシート
- `paths.py`: アプリデータのパスと永続化キー
- `datastore.py`: SQLite データストアと JSON からの移行
- `config.py`: アプリ定数・設定スキーマ・正規化処理
- `i18n.py`: 国際化（日本語 / 英語）
- `widgets.py`: ダイアログ・パネル・各種ウィジェット
- `extensions.py`: 拡張機能 API
- `main_window.py`: メインウィンドウとブラウザ本体
- `VERX/extensions/sample_extension.py`: VerX-API のサンプル拡張
- `setup.py`: cx_Freeze 用ビルド設定（`verx.exe` と `verx_updater.exe` を生成）
- `VERX.ico` / `VERX.png`: アプリアセット

これらのモジュールは同じ階層に配置してください。起動・ビルドの方法は分割前と変わりません。

## 補足

- 現在の既定バージョンは `setup.py` の `APP_VERSION` で管理しています。
- 依存関係は `requirements.txt` で管理しています。
- プロファイルごとの WebEngine データ（Cookie・キャッシュ・localStorage）は、アプリデータ領域の `web_profiles/<profile>/` 配下に分離保存されます。
- ページ翻訳はページ内の本文テキストを取得して翻訳し、再実行すると原文に戻せます。翻訳先言語は翻訳ダイアログで選択でき、設定に保存されます。
- アップデート確認は `setup.py` の既定リポジトリ（または設定の `update_repo`）の GitHub Releases を参照します。ビルド時に同梱される `verx_updater.exe` が配布ファイルをダウンロードしてインストールを開始します。
