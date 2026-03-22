# VerX-API ガイド

VerX-API は、VerX に Python 製の拡張機能を追加するための仕組みです。

## できること

- URLバーコマンドを追加する
- `verx://extension/...` で開ける内部ページを追加する
- 現在タブの情報を取得する
- ステータスメッセージを表示する
- 任意の URL を VerX 内で開く

## 読み込み場所

拡張機能の `.py` ファイルは次のどちらかに置きます。

- プロジェクト同梱: `VERX/extensions/`
- ユーザーデータ: `extensions` フォルダ

プロジェクト側にはサンプルとして [sample_extension.py](/d:/Project-VerX/VERX/extensions/sample_extension.py) を入れてあります。

## 基本仕様

拡張ファイルには次の2つを用意します。

```python
EXTENSION_INFO = {
    "id": "my-extension",
    "name": "My Extension",
    "version": "1.0.0",
    "description": "説明",
    "permissions": ["ui.dialog", "ui.menu", "tabs.control", "storage.settings"],
    "settings": [
        {"key": "username", "label": "User Name", "type": "text", "default": "VerX"},
    ],
}

def register(api):
    ...
```

`register(api)` で利用できる主な API:

- `api.register_command(name, handler, description="", usage="", aliases=None, arg_schema=None, completion_provider=None)`
- `api.register_page(slug, title, renderer, description="")`
- `api.show_message(text, timeout=3500)`
- `api.show_info(title, text)` / `api.show_warning(title, text)` / `api.show_error(title, text)`
- `api.ask_confirm(title, text, default=False)`
- `api.ask_text(title, label, default_text="")`
- `api.open_url(url, new_tab=True, label="Extension")`
- `api.open_extension_page(slug, new_tab=True, query=None)`
- `api.make_extension_url(slug="", query=None)`
- `api.render_html_page(title="", body="", head="", lang="ja")`
- `api.get_current_tab_info()`
- `api.list_tabs()` / `api.get_tab_info(index=None)` / `api.switch_tab(index)`
- `api.close_tab(index=None)` / `api.reload_tab(index=None, hard=False)`
- `api.navigate_tab(url, index=None)` / `api.set_tab_html(html_text, base_url="about:blank", index=None)`
- `api.go_back(index=None)` / `api.go_forward(index=None)`
- `api.get_app_info()`
- `api.get_manifest()`
- `api.get_permissions()` / `api.has_permission(name)`
- `api.get_extension_dir()`
- `api.get_asset_path(relative_path="")`
- `api.make_asset_url(relative_path="")`
- `api.read_asset_text(relative_path, encoding="utf-8")`
- `api.http_get_text(url, headers=None, timeout=8.0, encoding="utf-8")`
- `api.http_get_json(url, headers=None, timeout=8.0)`
- `api.get_storage(default=None)` / `api.save_storage(payload)`
- `api.get_settings_schema()` / `api.get_settings()`
- `api.get_setting(key, default=None)` / `api.set_setting(key, value)`
- `api.open_settings_dialog()`
- `api.select_open_file(title="ファイルを選択", directory="", file_filter="All Files (*.*)")`
- `api.select_save_file(title="保存先を選択", directory="", file_filter="All Files (*.*)")`
- `api.select_directory(title="フォルダを選択", directory="")`
- `api.notify(title, text="", level="info", timeout=5000)`
- `api.log(message, level="info")`
- `api.get_logs(limit=50)` / `api.clear_logs()` / `api.open_log_dialog()`
- `api.run_in_background(name, handler, payload=None, notify=True)`
- `api.get_value(key, default=None)` / `api.set_value(key, value)` / `api.delete_value(key)`
- `api.list_extensions()` / `api.list_commands()` / `api.list_pages()`
- `api.execute_command(name, arg="", show_message=False)`
- `api.get_command_suggestions(prefix="")`
- `api.parse_command_args(arg, schema)`
- `api.on_event(name, handler)` / `api.emit_event(name, payload=None)`
- `api.add_menu_action(title, handler, menu_path="拡張機能", tooltip="", shortcut="")`
- `api.add_toolbar_action(title, handler, tooltip="", shortcut="", toolbar_name="拡張")`
- `api.reload_extensions()` / `api.refresh_api_home()`

## タブ操作

現在の V1 では、拡張から既存タブの状態取得や簡易操作もできます。

```python
def register(api):
    def next_tab(ctx, arg):
        tabs = ctx.list_tabs()
        if not tabs:
            return "No tabs"
        current = ctx.get_current_tab_info()
        target = (current["index"] + 1) % len(tabs)
        ctx.switch_tab(target)
        return f"Switched to tab {target}"

    api.register_command("next-tab-demo", next_tab)
```

HTML を現在タブへ直接描画する例:

```python
api.set_tab_html(
    api.render_html_page("Demo", "<h1>Hello from VerX-API</h1>")
)
```

## メニューとツールバー

拡張独自の GUI アクションを追加できます。

```python
def register(api):
    def open_dashboard(ctx):
        ctx.open_extension_page("dashboard")

    api.add_menu_action(
        "My Dashboard",
        open_dashboard,
        menu_path="拡張機能/My Extension",
        tooltip="サンプルダッシュボードを開きます",
    )

    api.add_toolbar_action(
        "Quick Demo",
        lambda ctx: ctx.open_url("https://example.com"),
        tooltip="デモページを開きます",
    )
```

## コマンドの作り方

```python
def register(api):
    def hello(ctx, params):
        text = str(params.get("name") or "hello")
        ctx.show_message(text, 3000)
        return f"Executed: {text}"

    api.register_command(
        "hello",
        hello,
        description="メッセージを表示します",
        usage=":hello [name]",
        arg_schema=[
            {"name": "name", "type": "str", "default": "VerX", "rest": True}
        ],
    )
```

実行例:

```text
:hello
:hello VerX Team
```

`arg_schema` を指定しない場合、従来どおり `handler(ctx, arg_string)` のまま動きます。

## コマンド補完と structured args

V1 の仕上げとして、拡張コマンドは補完候補と構造化引数を持てます。

```python
def register(api):
    def greet(ctx, params):
        name = str(params.get("name") or "VerX")
        level = str(params.get("level") or "info")
        ctx.notify("Greeting", f"{name} さん、ようこそ", level=level)
        return f"greeted: {name}"

    def greet_completion(ctx, current_arg):
        current = str(current_arg or "").strip().lower()
        options = ["VerX", "Developer", "Power User"]
        return [
            {"value": item, "description": "name 候補"}
            for item in options
            if not current or current in item.lower()
        ]

    api.register_command(
        "greet",
        greet,
        description="補完付きコマンドの例",
        usage=":greet [name]",
        arg_schema=[
            {"name": "name", "type": "str", "default": "VerX", "rest": True}
        ],
        completion_provider=greet_completion,
    )
```

`arg_schema` で使える主なキー:

- `name`
- `type`: `str` / `int` / `float` / `bool`
- `required`
- `default`
- `choices`
- `rest`
- `description`

補完候補は URL バーの `:command` 実行とコマンドパレットの両方で利用されます。

## 内部ページの作り方

```python
def register(api):
    def page(ctx, params):
        info = ctx.get_current_tab_info()
        return f"<h1>Hello</h1><p>{info['url']}</p>"

    api.register_page(
        "dashboard",
        "My Dashboard",
        page,
        description="サンプルページ",
    )
```

この場合の URL は次です。

```text
verx://extension/my-extension/dashboard
```

クエリ付き URL を作る場合:

```python
url = api.make_extension_url("dashboard", {"name": "VerX", "mode": "demo"})
api.open_extension_page("dashboard", query={"name": "VerX"})
```

`api.render_html_page(...)` を使うと、HTML 全体のテンプレートを簡単に返せます。

```python
def page(ctx, params):
    body = f"<h1>Hello</h1><p>{params.get('name', 'Guest')}</p>"
    return ctx.render_html_page("My Page", body)
```

## VerX 側の操作

- `:api`
  読み込み済み拡張、コマンド、ページ一覧を表示
- `:ext-list`
  拡張 ID 一覧をステータスバーに表示
- `:ext-reload`
  拡張を再読み込み
- `:ext-manage`
  拡張機能マネージャーを開く
- `verx://api`
  API ホームを開く

## 拡張機能マネージャー

VerX 本体に「拡張機能マネージャー」を追加してあります。

- Tools Hub から開く
- メインメニューから開く
- `:ext-manage` で開く

この画面から次ができます。

- 拡張機能一覧の確認
- `.py` 拡張ファイルのインポート
- 選択した拡張機能のエクスポート
- ユーザー拡張フォルダを開く
- 拡張機能の再読み込み

## ハンドラの引数

コマンドハンドラ:

```python
def handler(ctx, arg):
    ...
```

- `ctx`: VerX-API オブジェクト
- `arg`: コマンドの引数文字列

structured args を使う場合:

```python
def handler(ctx, params):
    ...
```

- `params`: `arg_schema` に従って変換された辞書

ページレンダラ:

```python
def renderer(ctx, params):
    ...
```

- `ctx`: VerX-API オブジェクト
- `params`: URL クエリ文字列を辞書化したもの

## ストレージ

拡張ごとに保存領域を持てます。

```python
def register(api):
    api.set_value("count", int(api.get_value("count", 0)) + 1)
```

辞書ごと保存したい場合:

```python
state = api.get_storage(default={})
state["enabled"] = True
api.save_storage(state)
```

## manifest の permissions / settings

`permissions` を書いた拡張は、その一覧に含まれる機能だけを使う想定になります。
省略した場合は V1 互換のため従来どおり動作します。

代表例:

- `ui.dialog`
- `ui.menu`
- `ui.toolbar`
- `tabs.control`
- `network.open_url`
- `network.http`
- `storage.settings`
- `files.dialog`
- `notifications.send`

`settings` は簡易設定画面を自動生成するための定義です。

対応型:

- `text`
- `bool`
- `int`
- `select`

## アセット

拡張と同じフォルダに置いた CSS / 画像などへアクセスできます。

```python
def page(ctx, params):
    css_url = ctx.make_asset_url("style.css")
    body = "<main class='demo'><h1>Hello</h1></main>"
    head = f"<link rel='stylesheet' href='{css_url}'>"
    return ctx.render_html_page("Demo", body, head=head)
```

## HTTP ヘルパー

簡単な GET リクエストを行えます。

```python
def register(api):
    def fetch_demo(ctx):
        data = ctx.http_get_json("https://httpbin.org/json", timeout=5.0)
        ctx.log(str(data))

    api.add_menu_action("Fetch Demo", fetch_demo, menu_path="拡張機能/My Extension")
```

例:

```python
EXTENSION_INFO = {
    "id": "demo",
    "name": "Demo",
    "permissions": ["storage.settings"],
    "settings": [
        {"key": "enabled", "label": "Enabled", "type": "bool", "default": True},
        {"key": "display_name", "label": "Display Name", "type": "text", "default": "VerX"},
    ],
}
```

## イベント

拡張同士や VerX 本体イベントに反応できます。

```python
def register(api):
    def on_ready(ctx, event):
        ctx.show_message(f"extensions={event['payload'].get('extensions', 0)}")

    api.on_event("extensions-ready", on_ready)
```

主なイベント:

- `extensions-ready`
- `command-executed`
- `page-rendered`
- `tab-changed`
- `url-changed`
- `title-changed`
- `load-finished`
- `settings-saved`
- `task-started`
- `task-completed`
- `task-failed`

任意イベントを送る例:

```python
api.emit_event("sample-changed", {"value": 123})
```

## ダイアログ

拡張から簡単な対話 UI を呼べます。

```python
def register(api):
    def ask_name(ctx):
        result = ctx.ask_text("Name", "名前を入力してください", "VerX")
        if result["accepted"]:
            ctx.show_info("Hello", f"こんにちは {result['value']}")

    api.add_menu_action("Ask Name", ask_name, menu_path="拡張機能/My Extension")
```

## ファイル選択とログ

```python
def register(api):
    def pick_file(ctx):
        path = ctx.select_open_file("Open", "", "Text Files (*.txt);;All Files (*.*)")
        if path:
            ctx.notify("File Selected", path)
            ctx.log(f"selected file: {path}")

    api.add_menu_action("Pick File", pick_file, menu_path="拡張機能/My Extension")
```

ログは `api.open_log_dialog()` で確認できます。

## バックグラウンドタスク

重い処理や待機を UI を止めずに実行できます。

```python
import time

def register(api):
    def worker(ctx, payload):
        time.sleep(1.0)
        ctx.log(f"payload={payload}")
        return {"ok": True}

    api.run_in_background("demo-job", worker, payload={"source": "menu"})
```

## すぐ試す方法

1. VerX を起動する
2. URLバーで `:ext-reload` を実行する
3. `:api` を実行する
4. `:sample-hello VerX` を実行する
5. `verx://extension/sample-tools/dashboard` を開く

## 注意

- 拡張は Python としてそのまま実行されます。
- 信頼できるコードだけを配置してください。
- 読み込みエラーは `:api` の `Load Errors` に表示されます。
