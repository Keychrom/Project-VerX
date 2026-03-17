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
}

def register(api):
    ...
```

`register(api)` で利用できる主な API:

- `api.register_command(name, handler, description="", usage="", aliases=None)`
- `api.register_page(slug, title, renderer, description="")`
- `api.show_message(text, timeout=3500)`
- `api.open_url(url, new_tab=True, label="Extension")`
- `api.open_extension_page(slug, new_tab=True)`
- `api.get_current_tab_info()`
- `api.get_app_info()`

## コマンドの作り方

```python
def register(api):
    def hello(ctx, arg):
        text = arg.strip() or "hello"
        ctx.show_message(text, 3000)
        return f"Executed: {text}"

    api.register_command(
        "hello",
        hello,
        description="メッセージを表示します",
        usage=":hello [message]",
    )
```

実行例:

```text
:hello
:hello VerX-API ready
```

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

ページレンダラ:

```python
def renderer(ctx, params):
    ...
```

- `ctx`: VerX-API オブジェクト
- `params`: URL クエリ文字列を辞書化したもの

## すぐ試す方法

1. VerX を起動する
2. URLバーで `:ext-reload` を実行する
3. `:api` を実行する
4. `:hello test` を実行する
5. `verx://extension/sample-tools/dashboard` を開く

## 注意

- 拡張は Python としてそのまま実行されます。
- 信頼できるコードだけを配置してください。
- 読み込みエラーは `:api` の `Load Errors` に表示されます。
