[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# QQBot プラットフォーム特性ドキュメント

QQBotAdapter は QQ 公式ボット（QQ OpenAPI）プロトコル上に構築されています。グループ・プライベート・チャンネルの全シナリオを統合し、OneBot12 標準イベント・標準 Api アクション・リクエスト操作インターフェースを提供します。

---

## ドキュメント情報

- 対応モジュールバージョン: 5.5.1
- メンテナー: ErisPulse
- 最終更新: 2026-12-26

## 基本情報

- プラットフォーム概要：QQ 公式ボット開発 API、グループ・プライベート・チャンネルなどに対応
- アダプター名：QQBotAdapter
- 接続方式：**WebSocket 長時間接続**（デフォルト）または **Webhook HTTP コールバック**（アカウントごと設定、Ed25519 検証）
- 認証方式：appId + clientSecret で access_token 取得（7200s、45s 前に自動更新）
- API ルート：`https://api.bot.qq.com`（v5 以降の公式統一ドメイン、sandbox 廃止）
- OneBot12 互換：メッセージ送受信・イベント・**標準 Api アクション**・**リクエスト操作**を完全カバー
- マルチアカウント：対応；`accounts` 配下の任意アカウントが並行（websocket/webhook モード混在可）

## v5.5.0 公式ドキュメント同期

- 自動提案（`suggest_prompt`）：単聊のテキスト/Markdown とストリーミングメッセージに対応（最大 3 件、各 20 文字以内、空不可）：`Send.To("user", uid).Suggest([...]).Text(...)`、`Markdown(..., suggest_prompt=[...])`、`Stream(..., suggest_prompt=[...])`、`stream_message(..., suggest_prompt=[...])`。
- エラー処理と再試行：失敗判定は `err_code` を優先（旧 `code` 互換）；`50000000~59999999` のサーバー内部エラーと `40011027`（トークン更新後に再試行）のみ自動再試行（指数バックオフ＋ジッター＋回数上限）、その他は再試行せず `qqbot_raw` に元レスポンスを保持。
- 新グループイベント：`GROUP_BOT_PROACTIVE_MSG_CHANGE`、`GROUP_BOT_RECV_SCOPE_CHANGE`、`GROUP_BOT_PERMISSION_CHANGE`、`GROUP_MEMBER_ROLE_CHANGE`（intent 25）→ notice の detail_type は `qqbot_group_proactive_msg_change`、`qqbot_group_recv_scope_change`、`qqbot_group_bot_permission_change`、`qqbot_group_member_role_change`；`GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` は廃止され `GROUP_BOT_RECV_SCOPE_CHANGE` に統合（旧マッピングは互換維持）；グループメッセージの `event_id` パッシブ返信は `GROUP_BOT_RECV_SCOPE_CHANGE` に対応。
- グループ告知リスト：`get_group_announces(group_openid, cursor="", limit=10)`（GET /v2/groups/{group_openid}/announces、カーソルページング、告知と入群注意事項）。
- グループフィールド：`Api.get_group_info` に `qqbot_owner_openid` / `qqbot_owner_union_openid` を追加；`get_group_bot_state` の `admin_permissions` はそのまま透過。
- 廃止：チャンネル告知 `create_announce` のエンドポイントは廃止（シグネチャ維持、呼び出し時に warning 出力）。
- グループメッセージへの個人チャット返信：`Send.To("user", sender_openid).Reply(group_msg_id)` でグループ `msg_id` を透過（友達関係が必要、グループ内返信と回数上限を共有）。

## v5.4.0 公式ドキュメント同期

- イベントフィールド：グループ/C2C メッセージに `member_nickname`、`avatar`、`union_openid`、`union_group_openid`、`member_role`（標準 `role` にマッピング）を追加。
- 構造化カード/引用受信：`ark_data` → `qqbot_ark` セグメント（`ark_type=picture` を含む）；`msg_elements` → `qqbot_quote` セグメント。
- リッチメディアカード送信：`Send.Card(title, description, url, pic_url)`（`msg_type=8`）。
- ユーザー情報：標準 `get_user_info(user_id)`（GET /v2/users/{openid}/info）。
- 素材管理：`Api.media_prepare/complete/list/delete`、`Api.upload_markdown_image()`。
- 共有リンク：`Api.generate_url_link(callback_data)`。
- 送信オプション：Markdown `force_verify_image_resource`；C2C `Send.Wakeup()`（`is_wakeup`）。

## 設定説明

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 9, 12, 25, 26, 27]"   # グローバル：購読イベント intents（JSON 配列、イベント名対応）

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                 # QQ ボットアプリケーション ID（必須）
secret = "YOUR_CLIENT_SECRET"        # QQ ボットクライアントシークレット（必須）
mode = "websocket"                   # イベント受信方式：websocket / webhook
bot_id = ""                          # ボット ID（空欄で自動取得；Using() 指定用に手動入力可）
gateway_url = ""                     # WebSocket ゲートウェイアドレス（空欄時は /gateway/bot で動的取得）
api_base_url = "https://api.bot.qq.com"  # API ルートアドレス（プロキシ用にカスタム可）
access_token_url = ""                # カスタム token エンドポイント（空欄で公式エンドポイント使用）
webhook_path = "/webhook"            # Webhook コールバックパス（mode=webhook 時に有効）
enabled = true
```

**v5 破壊的変更：**
- `sandbox` フィールドは廃止：公式は `api.bot.qq.com` に統一；旧設定の sandbox は自動移行され無視（警告を出力）
- 旧フラット設定（`[QQBot_Adapter]` 直下に appid/secret）は `accounts.default` に自動移行
- フレームワークは**軟依存**：アダプターインストールでフレームワークバージョンは引っ張られない；実行時に `ErisPulse>=2.7.1` を検出して通知

**intents 説明（ビット番号またはイベント名対応）：**

| ビット | イベント名 | 説明 |
|----|--------|------|
| 0 | GUILDS | ギルド変更 |
| 1 | GUILD_MEMBERS | ギルドメンバー変更 |
| 9 | GUILD_MESSAGES | ギルドメッセージ（私域は審査必要） |
| 10 | GUILD_MESSAGE_REACTIONS | ギルドメッセージリアクション |
| 12 | DIRECT_MESSAGE | ギルド DM |
| 24 | GROUP_MEMBER | グループメンバー変更（**v5 新規**） |
| 25 | GROUP_AND_C2C_EVENT | グループ @メッセージとプライベートメッセージ |
| 26 | INTERACTION | インタラクションイベント（ボタンなど） |
| 27 | MESSAGE_AUDIT | メッセージ審査イベント |
| 28 | FORUMS_EVENT | フォーラムイベント（私域のみ） |
| 29 | AUDIO_ACTION | 音声操作 |
| 30 | PUBLIC_GUILD_MESSAGES | ギルドメッセージ（公域） |

```toml
# 2 つの書き方は等価
intents = "[0, 9, 12, 25, 26, 27]"
intents = '["GUILDS", "GUILD_MESSAGES", "DIRECT_MESSAGE", "GROUP_AND_C2C_EVENT", "INTERACTION", "MESSAGE_AUDIT"]'
```

## 標準化アラインメント

本節はアダプターが ErisPulse 標準化規範に整合する動作を説明します。規範詳細は SDK ドキュメント《リクエスト操作規範》（`docs/zh-CN/standards/request-action-spec.md`）と《API レスポンス規範》（`docs/zh-CN/standards/api-response.md`）を参照。

### エラーコード正規化（5.3.x）

- **プラットフォームエラーは 34100 に統一**：QQ 公式 API がエラーを返すと `retcode=34100`；元レスポンス（公式 `code`/`message` を含む）は `qqbot_raw` に保持（メディアアップロード失敗も 34100）
- **未知コードの正規化（意図的に維持）**：公式が意味を公開していないエラーコード（例：`49001`）も同様に `retcode=34100` に正規化し、ローカルでの意味マッピングは行わない。呼び出し側は `qqbot_raw.code` で具体的なプラットフォームエラーを判断する
- **通知コードは成功として処理**：公式の通知系コード `304023` / `304024` は警告として成功レスポンス（`retcode=0`）を返し、元レスポンスは `qqbot_raw` に保持
- **タイムアウト 33001**：API 呼び出しタイムアウトは `retcode=33001`（旧 32000 は不使用）
- **撤回コンテキスト欠落 10003**：`delete_message` はメッセージ帰属コンテキストが見つからないと `retcode=10003`（パラメータエラー）
- **リクエスト族は 34001/34003 を保持**：リクエストが存在しない/期限切れは `34001`；ルーティングパラメータ欠落は `34003`

| retcode | 説明 |
|---------|------|
| 0 | 成功 |
| 10001 | パラメータ欠落/エンドポイント空 |
| 10002 | 非対応アクション |
| 10003 | 送信先/アカウント特定不能、撤回コンテキスト欠落などのパラメータエラー |
| 33000 | ネットワーク/API 呼び出し異常 |
| 33001 | リクエストタイムアウト |
| 34001 | リクエストが存在しないか期限切れ（Request DSL） |
| 34003 | リクエストコンテキストのルーティングパラメータ欠落（Request DSL） |
| 34100 | プラットフォーム業務エラー（元レスポンスと公式 code は `qqbot_raw` に保持） |

### エラー処理と再試行ポリシー（5.5.0）

- 失敗判定は `err_code` を優先（旧 `code` 互換）；エラーは `retcode=34100` に正規化し、元レスポンスは `qqbot_raw` に保持。
- 自動再試行は `50000000~59999999` のサーバー内部エラー（1s からの指数バックオフ、上限 8s、ジッター ≤0.5s、`API_RETRY_TIMES` により最大 2 回）と `40011027`（AccessToken 無効/期限切れ：トークン再取得後に再試行、回数に算入）のみ。
- その他のエラーは再試行しない；再試行時は同一リクエストボディを再利用し `msg_id`+`msg_seq` の冪等性を保つ。

### 通知イベント命名（5.3.x）

友達追加/削除通知イベントは標準命名に統一：

| 公式イベント | 変換後 detail_type | 説明 |
|----------|-------------------|------|
| FRIEND_ADD | `friend_increase` | 友達追加（旧 `friend_add` 廃止） |
| FRIEND_DEL | `friend_decrease` | 友達削除（旧 `friend_del` 廃止） |

### リクエストコンテキスト保持（5.3.2 以降）

入群申請イベント入口は `request_id` を申請コンテキスト（グループ/申請者 openid）にマッピングしてキャッシュ（TTL 3600 秒、上限 512 件、処理成功後に削除）；承認実行時は `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}` にルーティング。

### 拡張アクションルーティング（5.3.x）

チャンネルメンバー権限照会はプラットフォーム接頭辞付き拡張アクションで提供：

```python
result = await qqbot.Api.call("qqbot.get_channel_member_permissions", channel_id="...", member_id="...")
```

### Stream 送信は send_context を読む

ストリーミングメッセージ（`.Stream()`）は `send_context` を読む：イベントチェーン内では現在のイベント送信元アカウントを自動使用；`Using()` で明示指定したアカウントが優先。

## メッセージ送信

### 基本送信

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# テキスト送信
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# グループ @メンバー（@ は markdown メッセージでのみ描画されるため、自動で msg_type=2 として送信）
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@あなた")
await qqbot.Send.To("group", group_openid).AtAll().Text("公告")

# チャンネルメッセージ（@ は自動で <@user_id> 形式）
await qqbot.Send.To("channel", channel_id).Text("チャンネルメッセージ")

# ギルド DM（先にセッション作成）
dms = await qqbot.create_dms(user_id, source_guild_id)
await qqbot.Send.To("dms", dms["data"]["guild_id"]).Text("DM")

# 返信（パッシブ返信、msg_id 自動付与）
await qqbot.Send.To("group", group_openid).Reply(msg_id).Text("返信内容")

# マルチアカウント（Using/Account でアカウント名または bot_id 指定）
await qqbot.Send.Using("account2").To("group", group_openid).Text("2 つ目のボットから")
```

グループの `@メンバー`（`At()`、`mention` セグメント、`event.reply(..., at_sender=True)`）：QQ は `<qqbot-at-user id="member_openid" />` を markdown メッセージでのみ描画するため、`mention` セグメントを含むグループのテキストメッセージは自動で markdown メッセージ（`msg_type=2`）として送信され、本文は `markdown.content` に入り Markdown として描画されます。ネイティブ `Markdown()` との併用では `@` タグを `markdown.content` の先頭にマージし、テンプレート Markdown には `@` を注入できません。リッチメディアセグメント（image/voice/video/file、`msg_type=7`）との併用では `@` は描画されないため、アダプターは `@` タグを除去し warning を出力します。`AtAll()`（`<qqbot-at-everyone />`）はテキストメッセージで描画可能（ボットがグループ管理者であること、1 グループにつき 1 日 1 回）で、メッセージタイプは切り替わりません。チャンネル（`<@user_id>`）と私聊（`<qqbot-at-user>`）の `mention` セグメントは引き続きテキストメッセージの `content` に書き込まれます。

### リッチメディア

```python
# URL / ローカルパス / バイナリ対応；5MB 超は自動分割アップロード
await qqbot.Send.To("group", gid).Image("https://example.com/img.png")
await qqbot.Send.To("user", uid).Image("/path/to/local.png")
await qqbot.Send.To("user", uid).Voice(open("audio.mp3", "rb").read())
await qqbot.Send.To("user", uid).Video("https://example.com/v.mp4")
await qqbot.Send.To("user", uid).File(b"...", filename="doc.pdf")

# チャンネル画像は multipart 直接アップロード（file_image）
await qqbot.Send.To("channel", cid).Image(open("img.png", "rb").read())
```

`file_type` マッピング：画像=1、動画=2、音声=3、ファイル=4（セグメントタイプで自動判定、`file` セグメントは拡張子で推定）。

### Markdown / Ark / Embed / Keyboard

```python
# ネイティブ Markdown
await qqbot.Send.To("group", gid).Markdown("# タイトル\n- リスト項目")

# テンプレート Markdown
await qqbot.Send.To("user", uid).Markdown(template_id=1, kv=[{"key": "title", "value": "通知"}])
await qqbot.Send.To("user", uid).Markdown(custom_template_id="23456", kv=[...])

# Ark テンプレート
await qqbot.Send.To("user", uid).Ark(23, [{"key": "a", "value": "b"}])

# Embed（チャンネル/ギルド DM のみ）
await qqbot.Send.To("channel", cid).Embed({"title": "タイトル", "content": "内容"})

# キーボード（自動で markdown タイプにし bot_appid 付与）
keyboard = {"content": {"rows": [[{"label": "確認", "type": 2, "data": "ok"}]]}}
await qqbot.Send.To("group", gid).Keyboard(keyboard).Text("選択してください")

# まとめ転送（公式 md に折りたたみ構文なし、引用リストとして描画；ネイティブ Markdown 権限必要、失敗時は自動でプレーンテキストにフォールバック）
await qqbot.Send.To("group", gid).MergeForward(nodes)
```

### ストリーミングメッセージ（v5 新規、プライベートチャット）

```python
# 一括ストリーミング送信（input_state=10 で直接完了）
await qqbot.Send.To("user", openid).Stream("回答内容")

# 複数ラウンド追加ストリーミング
r = await qqbot.stream_message(openid, "第一段", input_state=1, msg_id=パッシブmsg_id)
stream_id = r["data"]["id"]
r = await qqbot.stream_message(openid, "第二段", stream_msg_id=stream_id, index=1, input_state=1)
r = await qqbot.stream_message(openid, "最後段", stream_msg_id=stream_id, index=2, input_state=10)
```

### メッセージ撤回

```python
# 標準 Api アクション：メッセージ送信元（グループ/プライベート/チャンネル/DM）に応じて撤回エンドポイントへ自動ルーティング
await qqbot.Api.delete_message(message_id)
```

アダプターは送受信メッセージの帰属先を自動登録；group_id/channel_id の手動指定不要；コンテキスト欠落時は `retcode=10003`。

## OneBot12 標準 Api アクション（v5 新規）

```python
# ボット情報
result = await qqbot.Api.get_self_info()

# グループ管理
result = await qqbot.Api.get_group_info(group_openid)          # {group_id, group_name}
result = await qqbot.Api.get_group_member_list(group_openid)   # 自動ページング集約
result = await qqbot.Api.get_group_member_info(group_openid, member_openid)

# ギルド
result = await qqbot.Api.get_guild_list()
result = await qqbot.Api.get_guild_info(guild_id)
result = await qqbot.Api.get_guild_member_list(guild_id)
result = await qqbot.Api.get_channel_list(guild_id)
result = await qqbot.Api.get_channel_info(guild_id, channel_id)
await qqbot.Api.set_channel_name(guild_id, channel_id, "新名称")
await qqbot.Api.leave_channel(guild_id, channel_id)            # サブチャンネル削除

# メタアクション
result = await qqbot.Api.get_status()   # {"good": bool, "bots": [...]}
result = await qqbot.Api.get_version()  # {"impl": "ErisPulse-QQBotAdapter", "onebot_version": "12"}

# マルチアカウント
result = await qqbot.Api.Using("account2").get_self_info()
```

対応標準アクション：`get_self_info` / `get_user_info` / `get_group_info` / `get_group_member_info` / `get_group_member_list` / `get_guild_info` / `get_guild_list` / `get_guild_member_info` / `get_guild_member_list` / `get_channel_info` / `get_channel_list` / `set_channel_name` / `leave_channel` / `delete_message` / `get_status` / `get_version` / `get_supported_actions` / `upload_file` / `upload_file_fragmented`（段階メソッド含む）。非対応アクションは `retcode=10002`（例 `get_friend_list`、QQ 公式に対応エンドポイントなし）。

### 標準ファイルアクション

- `upload_file`：`/v2/{users|groups}/{id}/files`（`url` / `file_data`）経由でリッチメディアをアップロードし、プラットフォーム `file_info` を `file_id` として返す（TTL 付き、同一ターゲットのみ使用可）。**署名拡張**：`target_type`（`user`/`group`）と `target_id` を必須提供しセッションターゲットを紐付け（プラットフォームエンドポイントはターゲットコンテキストを要求）、OB12 標準署名から逸脱。
- `upload_file_fragmented`：prepare / transfer / finish の 3 段階；アダプターはローカルでフラグメントをバッファし、finish でファイル全体 SHA256 を検証後プラットフォーム `upload_prepare → PUT → upload_part_finish → マージ` フロー。prepare も `target_type` / `target_id` 必須。
- `get_file`：QQ 開放プラットフォームはファイルダウンロードエンドポイントを提供せず；`retcode=10002`。

## リクエスト操作（Request DSL、v5 新規）

`GROUP_JOIN_REQUEST`（入群申請）イベントは1 対 1 のインタラクティブな `request` イベントに変換され、標準化承認に対応：

```python
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join_request(event):
    if event.get("platform") != "qqbot":
        return
    # 自動承認
    result = await event.approve()
    # または拒否：await event.reject(comment="条件不一致")
    # またはアカウント指定：await qqbot.Request(event["request_id"]).Using("account2").accept()
```

- `request_id` = 公式 `join_request_id`
- アダプターは申請コンテキスト（グループ/申請者 openid）を自動キャッシュし、実行時 `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}` にルーティング
- 拒否には `reject_reason` を付与可；コンテキスト期限切れは `retcode=34001`

プラットフォームメソッドの直接呼び出しも可能：

```python
await qqbot.approve_group_join(group_openid, member_openid, join_request_id, approve=True)
await qqbot.approve_group_join(group_openid, member_openid, approve=False, reject_reason="理由")
```

## プラットフォームネイティブ API メソッド群

アダプターは QQ 公式 API 全体を公開（第 1 引数は通常ターゲット ID、`account_id` でアカウント指定可）：

### ボット / インタラクション
`get_me()`, `reply_interaction(interaction_id, code=0)`

### ギルド（Guild）
`get_guilds()`, `get_guild(guild_id)`, `mute_guild_all(guild_id, mute_seconds)`, 
`get_guild_roles` / `create_guild_role` / `update_guild_role` / `delete_guild_role`, 
`get_guild_api_permission`, `demand_guild_api_permission(guild_id, channel_id, path, method, desc)`

### サブチャンネル（Channel）
`get_channels`, `get_channel`, `create_channel(guild_id, name, type=0, ...)`, `update_channel(channel_id, name=..., ...)`, `delete_channel`, 
`get_channel_pins`, `pin_message`, `unpin_message`

### ギルドメンバー
`get_guild_members`, `get_guild_member`, `mute_guild_members` (batch / whole guild), `mute_guild_member`, 
`add_guild_member_role` / `remove_guild_member_role`, `kick_guild_member`

### 権限 / 公告 / リアクション
`get_channel_role_permissions`, `update_channel_role_permissions`, `get_channel_member_permissions` (extension action `qqbot.get_channel_member_permissions`), `update_channel_member_permissions`, `create_announce` (廃止、互換維持),
`add_reaction`, `delete_reaction`, `get_reaction_users`

### スケジュール / スレッド / 音声
`get_schedules`, `get_schedule`, `create_schedule`, `update_schedule`, `delete_schedule`, 
`get_threads`, `get_thread`, `publish_thread(channel_id, title, content, format=3)`, `delete_thread`, 
`control_audio(channel_id, audio_url, text, status)`, `mic_online`, `mic_offline`

### グループ管理（v2、**一部エンドポイントはホワイトリストボットのみ**）
```python
await qqbot.get_group_info_raw(group_openid)          # グループ情報
await qqbot.get_group_bot_state(group_openid)         # グループ内ボット状態（admin_permissions 含む）
await qqbot.get_group_announces(group_openid)         # グループ告知リスト（カーソルページング、入群注意事項含む）
await qqbot.get_group_members(group_openid)           # メンバー一覧（next_cursor 含む）
await qqbot.get_group_member(group_openid, member_openid)
await qqbot.batch_remove_group_members(group_openid, [member_openid], add_to_blacklist=False)
await qqbot.get_group_member_blacklist(group_openid)
await qqbot.update_group_member_blacklist(group_openid, "add", [member_openid])
await qqbot.get_group_join_requests(group_openid)     # 入群申請一覧
await qqbot.approve_group_join(...)                   # 入群承認
await qqbot.get_group_restrict_setting(group_openid)  # ミュート設定
await qqbot.set_group_restrict(group_openid, [{"op": "add", "member_openid": "...", "mute_expire_at": 123}])
# 入群承認ポリシー
await qqbot.get_join_approval_strategies()
await qqbot.create_join_approval_strategy(strategy_dict)
await qqbot.update_join_approval_strategy(strategy_id, **fields)
await qqbot.delete_join_approval_strategy(strategy_id)
await qqbot.execute_join_approval_strategy(strategy_id)
await qqbot.update_join_approval_strategy_whitelist(strategy_id, "add", [user_ids])
```

### カスタムメニュー / コマンドパネル（v5 新規）
```python
# グローバルカスタムメニュー（C2C のみ；サブメニュー最大 5 項目、ネスト不可）
menu_items = [
    {"type": "send_message", "content": {"label": "ヘルプ", "content": "/help"}},
    {"type": "link", "content": {"label": "公式", "content": "https://example.com"}},
]
await qqbot.update_custom_menu(menu_items)
result = await qqbot.get_custom_menu()

# コマンドパネル（scope: c2c/group/channel/dm；ボットごと最大 20）
await qqbot.create_command_panel("c2c", [
    {"type": "command", "content": {"label": "天気確認", "content": "/weather"}},
    {"type": "link", "content": {"label": "その他", "content": "https://example.com"}},
], remark="パネル備考", target_type="all")
await qqbot.get_command_panels("c2c")
await qqbot.get_command_panel(panel_id)
await qqbot.update_command_panel(panel_id, items)
await qqbot.delete_command_panel(panel_id)
await qqbot.update_command_panel_targets(panel_id, "add", user_openids=[...])
```

## WebSocket 接続

### 接続フロー

1. appId + clientSecret で access_token 取得（`POST https://bots.qq.com/app/getAppAccessToken`）
2. `GET /gateway/bot` でゲートウェイアドレスを動的取得（`gateway_url` 設定時は直接使用）
3. OP_HELLO（op=10）受信、ハートビート間隔取得
4. OP_IDENTIFY（op=2）送信で認証（intents はビット演算組合せ対応）
5. READY 受信、session_id と bot_id 取得、connect meta イベント送信
6. ハートビートループ（op=1）とイベント分配（op=0）

### 切断再接続

- 最大再接続 50 回、指数バックオフ `min(5 * 2^n, 300)` 秒
- OP_RECONNECT（op=7）はセッション保持（Resume）；OP_INVALID_SESSION（op=9）は再 Identify
- 送受信正常時は再接続カウントを自動リセット

### Token 管理

- access_token 有効期間 7200 秒、**45 秒前に自動更新**（リクエスト時遅延チェック）
- 更新失敗は自動再試行 3 回（増加遅延）
- リクエストヘッダー：`Authorization: QQBot {token}` + **`X-Union-Appid: {appid}`**（v5 新規）

## Webhook 接続（v5 新規）

アカウント `mode` を `webhook` にすると HTTP コールバックでイベント受信：

```toml
[QQBot_Adapter.accounts.mybot]
appid = "..."
secret = "..."
mode = "webhook"
webhook_path = "/webhook"    # 複数 webhook アカウントはアカウント名を自動付加し衝突回避
```

- アダプターは ErisPulse router で HTTP ルートを登録；起動ログに完全なコールバック URL を出力
- **Ed25519 検証**：シード = secret を 32 バイトまで循環パディング；`X-Signature-Timestamp + body` に対する `X-Signature-Ed25519` 署名を検証
- op=13 署名検証ハンドシェイク（コールバック URL 設定検証）と op=0 イベント分配を自動処理
- `cryptography` ライブラリに依存（アダプターと共にインストール）

## イベント購読と openid 体系

1. QQBot は QQ 番号ではなく openid 体系を使用；ユーザー/グループ識別子は openid 文字列
2. グループメッセージはデフォルトでユーザーがボットを @ した時のみ受信（`GROUP_AT_MESSAGE_CREATE`）
3. **全グループメッセージ受信**：[QQ 開放プラットフォーム](https://q.qq.com/) のボット管理コンソールで該当権限を有効化（設定 API なし）；有効化後、非@グループメッセージは `GROUP_MESSAGE_CREATE` で配信、アダプターは変換を完全サポート（`qqbot_is_at_message=false` とマーク；メッセージに @ボットマーカーがあれば自動で @メッセージと識別）
4. **@検出**：QQ の「被@」はイベント名が担い、グループ @マーカーは `<@{グループ空間 openid}>`（READY bot_id とは異なる id 体系）。アダプターは両マーカー形式を解析しボット mention セグメントを注入/正規化して `on_at_message()`/`is_at_message()` を保証；各グループのボット openid も自動学習し、全受信モードの `GROUP_MESSAGE_CREATE` 内 @メッセージも識別（元 openid は mention セグメント `data.qqbot_openid` に保持）
5. パッシブ返信：グループ/プライベートメッセージは `msg_id` または `event_id` が必要；アダプターが自動キャッシュ・付与
6. `event_id` はリッチメディアと混送不可（公式制限）；アダプターが自動降格
7. 送信は審査をトリガーする場合あり；結果は `qqbot_audit_pass` / `qqbot_audit_reject` イベントで通知
8. 終了時 `shutdown()` でリソース解放

## 使用例

### グループメッセージ処理（@検出）

```python
from ErisPulse.Core.Event import message

@message.on_at_message()
async def handle_at(event):
    if event.get("platform") != "qqbot":
        return
    text = event.get_text()
    if text == "チェックイン":
        await event.reply("チェックイン済み")
```

### ボタンインタラクション処理

```python
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_interaction(event):
    if event.get("detail_type") != "qqbot_interaction":
        return
    button_id = event.get("qqbot_button_id")
    await qqbot.reply_interaction(event.get("qqbot_interaction_id"), code=0)
    if button_id == "confirm":
        await qqbot.Send.To("group", event.get("group_id")).Text("確認済み")
```

### マルチアカウント起動

```toml
[QQBot_Adapter.accounts.bot_a]
appid = "A_APPID"
secret = "..."
enabled = true

[QQBot_Adapter.accounts.bot_b]
appid = "B_APPID"
secret = "..."
mode = "webhook"
enabled = true
```

2 アカウントは並行起動：bot_a は WebSocket、bot_b は Webhook、互いに影響なし。
