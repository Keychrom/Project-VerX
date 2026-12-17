"""VerX-API サンプル拡張。

試し方:
1. VerX を起動する
2. URL バーで ``:ext-reload`` を実行する
3. ``:sample-hello VerX`` を実行する
4. ``verx://extension/sample-tools/dashboard`` を開く
"""

import html

EXTENSION_INFO = {
    "id": "sample-tools",
    "name": "Sample Tools",
    "version": "1.0.0",
    "description": "VerX-API のサンプル拡張（コマンド・内部ページ・設定・ストレージ・イベント）",
    "author": "Project VerX",
    "permissions": [
        "ui.dialog",
        "ui.menu",
        "ui.toolbar",
        "tabs.control",
        "storage.settings",
        "notifications.send",
    ],
    "settings": [
        {"key": "greeting", "label": "挨拶", "type": "text", "default": "こんにちは"},
        {"key": "show_notification", "label": "通知を表示する", "type": "bool", "default": True},
    ],
}


def _greeting(api):
    return str(api.get_setting("greeting", "こんにちは") or "こんにちは")


def register(api):
    def hello(ctx, params):
        name = str(params.get("name") or "VerX").strip() or "VerX"
        count = int(ctx.get_value("hello_count", 0) or 0) + 1
        ctx.set_value("hello_count", count)
        message = f"{_greeting(ctx)}、{name} さん！ (実行回数: {count})"
        if bool(ctx.get_setting("show_notification", True)):
            ctx.notify("Sample Tools", message, level="info")
        else:
            ctx.show_message(message, 3000)
        ctx.log(f"sample-hello: name={name}, count={count}")
        return message

    api.register_command(
        "sample-hello",
        hello,
        description="サンプル拡張の挨拶コマンド",
        usage=":sample-hello [name]",
        aliases=["sample-greet"],
        arg_schema=[
            {"name": "name", "type": "str", "default": "VerX", "rest": True},
        ],
    )

    def dashboard(ctx, params):
        tab = ctx.get_current_tab_info() or {}
        tabs = ctx.list_tabs() or []
        count = int(ctx.get_value("hello_count", 0) or 0)
        greeting = html.escape(_greeting(ctx))
        current_title = html.escape(str(tab.get("title") or "-"))
        current_url = html.escape(str(tab.get("url") or "-"))
        rows = "".join(
            "<tr><td>{idx}</td><td>{title}</td><td>{url}</td></tr>".format(
                idx=html.escape(str(item.get("index", ""))),
                title=html.escape(str(item.get("title") or "-")),
                url=html.escape(str(item.get("url") or "-")),
            )
            for item in tabs
        ) or '<tr><td colspan="3">タブはありません</td></tr>'
        body = f"""
<main class="sample">
  <h1>Sample Tools Dashboard</h1>
  <p class="lead">{greeting}！ このページは VerX-API のサンプル拡張が描画しています。</p>
  <section>
    <h2>現在のタブ</h2>
    <p><strong>{current_title}</strong><br><code>{current_url}</code></p>
  </section>
  <section>
    <h2>開いているタブ ({len(tabs)})</h2>
    <table>
      <thead><tr><th>#</th><th>タイトル</th><th>URL</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </section>
  <section>
    <h2>ストレージ</h2>
    <p><code>:sample-hello</code> の実行回数: <strong>{count}</strong></p>
  </section>
</main>
<style>
  body {{ margin: 0; background: #0f1218; color: #e6edf5; font-family: "Segoe UI", "Yu Gothic UI", sans-serif; }}
  .sample {{ max-width: 860px; margin: 0 auto; padding: 40px 24px 80px; line-height: 1.7; }}
  h1 {{ margin: 0 0 8px; font-size: 28px; }}
  h2 {{ margin: 28px 0 8px; font-size: 18px; color: #9ed8ff; }}
  .lead {{ color: #b7c2cf; }}
  code {{ background: #1b2230; padding: 2px 6px; border-radius: 5px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #232b39; text-align: left; vertical-align: top; word-break: break-all; }}
  th {{ color: #9aa7b8; font-weight: 600; }}
</style>
"""
        return ctx.render_html_page("Sample Tools Dashboard", body)

    api.register_page(
        "dashboard",
        "Sample Tools Dashboard",
        dashboard,
        description="サンプル拡張のダッシュボード",
    )

    def open_dashboard(ctx):
        ctx.open_extension_page("dashboard")

    api.add_menu_action(
        "Open Sample Dashboard",
        open_dashboard,
        menu_path="Extensions/Sample Tools",
        tooltip="Open the Sample Tools dashboard",
    )
    api.add_toolbar_action(
        "Sample",
        open_dashboard,
        tooltip="Sample Tools ダッシュボードを開く",
        toolbar_name="拡張",
    )

    def on_ready(ctx, event):
        payload = event.get("payload", {}) if isinstance(event, dict) else {}
        ctx.log(f"extensions-ready: count={payload.get('extensions', 0)}")

    api.on_event("extensions-ready", on_ready)
