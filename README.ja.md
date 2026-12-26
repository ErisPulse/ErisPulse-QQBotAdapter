[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-QQBotAdapter" />

# ErisPulse-QQBotAdapter

**ErisPulse QQ 公式ボットアダプター — グループ / プライベート / チャンネル**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## 概要

QQBotAdapter は [ErisPulse](https://github.com/ErisPulse/ErisPulse/) アーキテクチャ上に構築された QQ 公式ボットプロトコルアダプターです。グループ・プライベート・チャンネルの各シナリオを統合し、統一されたイベント処理とメッセージ操作インターフェースを提供します。

**v5.0 主な変更：**
- 最新公式 API に対応：統一ドメイン `api.bot.qq.com`、`X-Union-Appid` ヘッダー追加、sandbox 廃止
- **デュアル接続モード**：WebSocket 長時間接続 / Webhook HTTP コールバック（Ed25519 署名検証）
- **マルチアカウント並行**：アカウントごとに独立した接続と token 管理、`Using()` で柔軟に切替
- **OneBot12 標準 Api アクション**：`Api.get_group_info()` / `Api.delete_message()` などのクロスプラットフォーム統一呼び出し
- **リクエスト操作**：入群申請（GROUP_JOIN_REQUEST）の標準化された `accept()/reject()` 承認
- **ストリーミングメッセージ**：プライベートチャットのストリーミング出力（stream_messages）
- プラットフォーム API メソッド群を網羅：グループ管理、メニューパネル、スケジュール、スレッド、リアクション、分割アップロードなど

## プラットフォームネイティブイベントマッピング

| 公式イベント名 | アダプターイベント名 |
|--------------|----------------|
| C2C_MESSAGE_CREATE | private_message |
| GROUP_AT_MESSAGE_CREATE | group_message |
| GROUP_MESSAGE_CREATE | group_message（非@グループメッセージ；コンソールで全メッセージ受信権限の有効化が必要） |
| AT_MESSAGE_CREATE | channel_message |
| MESSAGE_CREATE | channel_message |
| DIRECT_MESSAGE_CREATE | direct_message |
| FRIEND_ADD | friend_add |
| FRIEND_DEL | friend_del |
| GROUP_ADD_ROBOT | group_add |
| GROUP_DEL_ROBOT | group_del |
| GROUP_MSG_REJECT | group_block（廃止、GROUP_BOT_RECV_SCOPE_CHANGE に統合） |
| GROUP_MSG_RECEIVE | group_allow（廃止、GROUP_BOT_RECV_SCOPE_CHANGE に統合） |
| GROUP_BOT_RECV_SCOPE_CHANGE | qqbot_group_recv_scope_change（v5.5.0 新規） |
| GROUP_BOT_PROACTIVE_MSG_CHANGE | qqbot_group_proactive_msg_change（v5.5.0 新規） |
| GROUP_BOT_PERMISSION_CHANGE | qqbot_group_bot_permission_change（v5.5.0 新規） |
| C2C_MSG_REJECT | private_block |
| C2C_MSG_RECEIVE | private_allow |
| GROUP_MEMBER_ADD | group_member_add（v5 新規） |
| GROUP_MEMBER_REMOVE | group_member_remove（v5 新規） |
| GROUP_MEMBER_ROLE_CHANGE | qqbot_group_member_role_change（v5.5.0 新規） |
| GROUP_JOIN_REQUEST | group_join_request（v5 新規、request イベント） |
| GUILD_MEMBER_ADD | guild_member_add |
| GUILD_MEMBER_UPDATE | guild_member_update |
| GUILD_MEMBER_REMOVE | guild_member_remove |
| INTERACTION_CREATE | interaction |
| MESSAGE_AUDIT_PASS | audit_pass |
| MESSAGE_AUDIT_REJECT | audit_reject |

これは `sdk.adapter.qqbot.on()` 使用時のみ有効です。標準 OneBot12 イベント（`sdk.adapter.on`）でも同様に情報を受信できます。

### OneBot12 標準イベントタイプ

| イベントタイプ | detail_type | 説明 |
|----------|-------------|------|
| メッセージイベント（プライベート） | private | ユーザーが送信したプライベートメッセージ |
| メッセージイベント（グループ） | group | グループ内メッセージ（@ または非@） |
| メッセージイベント（チャンネル） | channel | チャンネル内メッセージ |
| リクエストイベント（入群申請） | group | **type=request**、request_id を含み承認に対応 |
| 友達追加/削除 | friend_add / friend_del | ユーザーがボットを友達に追加/削除 |
| グループ増減 | group_increase / group_decrease | グループがボットを追加/削除 |
| グループメッセージ拒否/許可 | group_block / group_allow | グループがボットメッセージを拒否/許可（廃止、qqbot_group_recv_scope_change 参照） |
| グループボット能動メッセージ切替 | qqbot_group_proactive_msg_change | グループ主/管理者が能動メッセージを切替（v5.5.0 新規） |
| グループボット受信範囲変更 | qqbot_group_recv_scope_change | group_block / group_allow を置換（v5.5.0 新規） |
| グループボット管理者権限変更 | qqbot_group_bot_permission_change | 権限項目の変更（v5.5.0 新規） |
| グループメンバー役割変更 | qqbot_group_member_role_change | メンバーの管理者就任/解除など（v5.5.0 新規） |
| プライベート拒否/許可 | private_block / private_allow | ユーザーがボットのプライベートチャットを拒否/許可 |
| グループメンバー増減 | group_member_increase / group_member_decrease | **グループ**メンバー変更（v5 新規） |
| チャンネルメンバー増加/更新/減少 | guild_member_increase / guild_member_update / guild_member_decrease | **チャンネル**メンバー変更 |
| ギルド作成/更新/削除 | guild_create / guild_update / guild_delete | ギルド変更 |
| サブチャンネル作成/更新/削除 | channel_create / channel_update / channel_delete | サブチャンネル変更 |
| 音声チャンネル入退室 | qqbot_channel_enter / qqbot_channel_exit | ユーザーが音声ライブサブチャンネルに入退出（v5 新規） |
| QQBot インタラクションイベント | qqbot_interaction | ボタンクリックなどのインタラクション |
| QQBot 審査通過/拒否 | qqbot_audit_pass / qqbot_audit_reject | メッセージ審査結果 |
| QQBot リアクション追加/削除 | qqbot_reaction_add / qqbot_reaction_remove | メッセージリアクション |
| QQBot 音声開始/終了 | qqbot_audio_start / qqbot_audio_finish | 音声再生 |
| QQBot メッセージ削除 | qqbot_message_delete | メッセージが削除された |
| QQBot フォーラムイベント | qqbot_forum_* | フォーラムのスレッド/投稿/返信/審査（私域） |

---

## メッセージ送信例

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# テキストメッセージ送信
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# @付きメッセージ送信（グループの @メンバーは markdown メッセージとして送信。QQ は markdown メッセージでのみ @ を描画）
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@あなた")
await qqbot.Send.To("group", group_openid).AtAll().Text("公告通知")

# 返信送信（パッシブ返信）
await qqbot.Send.To("group", group_openid).Reply("msg_id").Text("返信内容")

# 画像送信（URL / ローカルパス / バイナリ；5MB 超は自動分割アップロード）
await qqbot.Send.To("group", group_openid).Image("https://example.com/image.png")

# Markdown 送信（ネイティブ / テンプレート）
await qqbot.Send.To("group", group_openid).Markdown("# タイトル\n- リスト項目")
await qqbot.Send.To("user", user_openid).Markdown(template_id=1, kv=[{"key": "title", "value": "通知"}])

# Ark テンプレートメッセージ送信
await qqbot.Send.To("user", user_openid).Ark(template_id=1, kv=[{"key": "title", "value": "タイトル"}])

# Embed メッセージ送信（チャンネル）
await qqbot.Send.To("channel", channel_id).Embed({"title": "タイトル", "content": "内容"})

# キーボード付きメッセージ送信（自動で markdown タイプにし bot_appid を付与）
keyboard = {"content": {"rows": [[{"label": "確認", "type": 2, "data": "confirm"}]]}}
await qqbot.Send.To("group", group_openid).Keyboard(keyboard).Text("選択してください")

# ストリーミングメッセージ（プライベートチャット）
await qqbot.Send.To("user", user_openid).Stream("回答内容")

# マルチアカウント
await qqbot.Send.Using("account2").To("group", group_openid).Text("2 つ目のボットから")

# Raw_ob12 で OneBot12 形式メッセージを送信
message = [
    {"type": "text", "data": {"text": "1 行目"}},
    {"type": "image", "data": {"file": "https://example.com/img.jpg"}},
]
await qqbot.Send.To("group", group_openid).Raw_ob12(message)
```

---

## 標準 Api アクションとリクエスト操作（v5 新規）

```python
# OneBot12 標準 Api アクション（クロスプラットフォーム統一呼び出し）
result = await qqbot.Api.get_self_info()                     # ボット情報
result = await qqbot.Api.get_group_info(group_openid)        # グループ情報
result = await qqbot.Api.get_group_member_list(group_openid) # グループメンバー一覧（自動ページング）
result = await qqbot.Api.get_guild_list()                    # ギルド一覧
result = await qqbot.Api.get_channel_list(guild_id)          # チャンネル一覧
await qqbot.Api.delete_message(message_id)                   # メッセージ撤回（エンドポイント自動ルーティング）
result = await qqbot.Api.get_status()                        # 実行状態

# リクエスト操作：入群申請承認
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join(event):
    if event.get("platform") == "qqbot":
        await event.approve()                     # 承認
        # await event.reject(comment="理由")      # 拒否
```

---

### 設定説明

初回実行時にデフォルト設定が自動生成されます。

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 25]"                  # 購読イベント intents（デフォルト最小権限：チャンネル基本+グループ/プライベートメッセージ；Dashboard で視覚的に選択）

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                  # QQ ボットアプリケーション ID（必須）
secret = "YOUR_CLIENT_SECRET"         # QQ ボットクライアントシークレット（必須）
mode = "websocket"                    # websocket / webhook
webhook_path = "/webhook"             # mode=webhook 時に有効（Dashboard では webhook モードのみ表示）
bot_id = ""                           # 空欄で自動取得（Using() 指定用に手動入力も可）
enabled = true
```

**設定項目説明：**
- `appid` / `secret`：[QQ 開放プラットフォーム](https://q.qq.com/) から取得（必須）
- `mode`：イベント受信方式、`websocket`（デフォルト、長時間接続）または `webhook`（HTTP コールバック + Ed25519 検証）
- `intents`：イベント購読、デフォルト最小権限 `[0, 25]`。**ボットが有効化した権限のみ購読**——未有効の intent を購読するとゲートウェイに拒否されます（op 9 セッション無効；アダプターは自動で最小権限に降格しログに残します）。常用ビット：`0` ギルド / `9,30` ギルドメッセージ（9 は私域）/ `12` ギルド DM / `24` グループメンバー / `25` グループと C2C（グループ能力の有効化が必要）/ `26` インタラクション / `27` 審査（私域）
- `gateway_url`：WebSocket ゲートウェイアドレス；空欄時は `/gateway/bot` で動的取得（プロキシ/プライベートデプロイ対応）
- `api_base_url`：OpenAPI ルートアドレス、デフォルト `https://api.bot.qq.com`
- マルチアカウント：`accounts` 配下に複数アカウントを追加すると並行接続（websocket/webhook モード混在可）

> **v5 破壊的変更**：公式は `api.bot.qq.com` に統一；`sandbox` 設定は廃止（自動移行され無視）；旧フラット設定は `accounts.default` に自動移行。

---

## QQBot プラットフォーム固有機能

プラットフォーム固有機能（openid 体系、ギルドシステム、グループ管理 API、メニューパネル、ストリーミングメッセージ、メッセージ審査、インタラクションイベント、Webhook 接続など）は [QQBot プラットフォーム特性ドキュメント](platform-features.md) を参照してください。

詳細なイベント変換対照は [変換対照ドキュメント](CoverToOnebot12.md) を参照してください。

## イベントリスニング例

### Event モジュール使用（推奨）

```python
from ErisPulse.Core.Event import message, notice, request

# @メッセージ（グループ内 @ボットで発火；アダプターがボット mention セグメントを自動注入）
@message.on_at_message()
async def handle_at(event):
    if event["platform"] == "qqbot":
        text = event.get_text()
        if text == "チェックイン":
            await event.reply("チェックイン済み")

@message.on_message()
async def handle_message(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "private":
            pass  # プライベートメッセージ処理
        elif detail_type == "group":
            pass  # グループメッセージ処理
        elif detail_type == "channel":
            pass  # チャンネルメッセージ処理

@notice.on_notice()
async def handle_notice(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "qqbot_interaction":
            button_id = event.get("qqbot_button_id", "")

@request.on_request()
async def handle_request(event):
    if event["platform"] == "qqbot":
        await event.approve()  # 入群申請を自動承認
```

### プラットフォームネイティブイベント使用

```python
qqbot = sdk.adapter.get("qqbot")

@qqbot.on("C2C_MESSAGE_CREATE")
async def handle_private_message(data):
    pass

@qqbot.on("GROUP_JOIN_REQUEST")
async def handle_join_request(data):
    pass
```

### OneBot12 標準イベント使用

```python
@sdk.adapter.on("message")
async def handle_message(event):
    if event["platform"] == "qqbot":
        bot_id = event["self"]["user_id"]
        print(f"メッセージ送信元 Bot: {bot_id}")
```

## 注意事項：

1. `startup()` 呼び出し前にすべてのハンドラーを登録してください
2. QQBot は QQ 番号ではなく openid 体系を使用；ユーザーとグループの識別子は openid 文字列
3. グループメッセージはデフォルトでユーザーがボットを @ した時のみ受信（`GROUP_AT_MESSAGE_CREATE`）；全グループメッセージを受信するには [QQ 開放プラットフォーム](https://q.qq.com/) のボット管理コンソールで権限を有効化（API なし）；非@メッセージは `GROUP_MESSAGE_CREATE` で配信
4. **@検出対応**：アダプターは `<@openid>`/`<qqbot-at-user>` 両マーカーを解析しボット mention セグメントを注入/正規化するため `on_at_message()`/`event.is_at_message()` が直接使用可能；各グループでのボット openid も自動学習し、全受信モードの `GROUP_MESSAGE_CREATE` 内 @メッセージも識別
5. 送信メッセージは審査が必要な場合があり、結果は `qqbot_audit_pass`/`qqbot_audit_reject` イベントで通知
6. メディアファイル（画像・動画など）はアップロード後 file_info で送信；URL・ローカルパス・バイナリに対応；5MB 超は自動分割アップロード
7. 終了時は `shutdown()` を呼びリソース解放を確実に
8. access_token の有効期間は 7200 秒；アダプターは 45 秒前に自動更新
9. グループ管理の一部 API（メンバー一覧、入群承認など）はホワイトリスト登録ボットのみ開放

---

### 参考リンク

- [ErisPulse メインリポジトリ](https://github.com/ErisPulse/ErisPulse/)
- [QQBot 公式ドキュメント](https://bot.q.qq.com/wiki/)
- [モジュール開発ガイド](https://www.erisdev.com/#docs/developer-guide/README.md)
