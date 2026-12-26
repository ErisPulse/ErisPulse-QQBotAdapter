[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# QQBot平台特性文件

QQBotAdapter 是基於QQ官方機器人（QQ OpenAPI）協議構建的適配器，整合群聊、私聊、頻道等全場景功能，提供 OneBot12 標準事件、標準Api動作與請求操作接口。

---

## 文件訊息

- 對應模塊版本: 5.5.1
- 維護者: ErisPulse
- 最後更新: 2026-12-26

## 基本資訊

- 平台簡介：QQ官方機器人開發接口，支持群聊、私聊、頻道等多種場景
- 適配器名稱：QQBotAdapter
- 連線方式：**WebSocket 長連線**（預設）或 **Webhook HTTP 回調**（按帳戶配置，Ed25519 驗籤）
- 認證方式：appId + clientSecret 獲取 access_token（7200s，提前45s自動刷新）
- API根地址：`https://api.bot.qq.com`（v5 起官方統一域名，sandbox 已廢棄）
- OneBot12相容：訊息收發、事件、**標準Api動作**、**請求操作**全覆蓋
- 多帳戶：支持，`accounts` 下任意帳戶並行（可混合 websocket/webhook 模式）

## v5.5.0 官方文件增量

- 自動建議（`suggest_prompt`）：單聊文字/Markdown 與流式訊息支援自動建議（最多 3 條、每條 ≤20 個漢字、不能為空）：`Send.To("user", uid).Suggest([...]).Text(...)`、`Markdown(..., suggest_prompt=[...])`、`Stream(..., suggest_prompt=[...])`、`stream_message(..., suggest_prompt=[...])`。
- 錯誤處理與重試：失敗依 `err_code` 判定（相容舊 `code`）；僅 `50000000~59999999` 伺服器內部錯誤與 `40011027`（重新取得憑證後重試）自動重試（指數退避＋抖動＋次數上限），其餘錯誤不重試，原始回應保留在 `qqbot_raw`。
- 新群事件：`GROUP_BOT_PROACTIVE_MSG_CHANGE`、`GROUP_BOT_RECV_SCOPE_CHANGE`、`GROUP_BOT_PERMISSION_CHANGE`、`GROUP_MEMBER_ROLE_CHANGE`（intent 25）→ notice detail_type 為 `qqbot_group_proactive_msg_change`、`qqbot_group_recv_scope_change`、`qqbot_group_bot_permission_change`、`qqbot_group_member_role_change`；`GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` 已下線並合併至 `GROUP_BOT_RECV_SCOPE_CHANGE`（舊映射保留相容）；群訊息 `event_id` 被動回覆支援 `GROUP_BOT_RECV_SCOPE_CHANGE`。
- 群公告列表：`get_group_announces(group_openid, cursor="", limit=10)`（GET /v2/groups/{group_openid}/announces，游標分頁，含公告與入群須知）。
- 群欄位：`Api.get_group_info` 補充 `qqbot_owner_openid` / `qqbot_owner_union_openid`；`get_group_bot_state` 回應的 `admin_permissions` 原樣透傳。
- 下線：頻道公告 `create_announce` 對應接口已下線（保留方法簽名並輸出 warning）。
- 群訊息私聊回覆：`Send.To("user", sender_openid).Reply(group_msg_id)` 顯式攜帶群訊息 `msg_id` 即可（需好友關係，次數與群內回覆共用）。

## v5.4.0 官方文件增量

- 事件欄位：群/C2C 訊息補充 `member_nickname`、`avatar`、`union_openid`、`union_group_openid`、`member_role`（映射標準 `role`）。
- 結構化卡片/引用接收：`ark_data` → `qqbot_ark` 段（含 `ark_type=picture`）；`msg_elements` → `qqbot_quote` 段。
- 圖文卡片發送：`Send.Card(title, description, url, pic_url)`（`msg_type=8`）。
- 用戶資訊：標準 `get_user_info(user_id)`（GET /v2/users/{openid}/info）。
- 素材管理：`Api.media_prepare/complete/list/delete`、`Api.upload_markdown_image()`。
- 分享連結：`Api.generate_url_link(callback_data)`。
- 發送參數：Markdown `force_verify_image_resource`；單聊 `Send.Wakeup()`（`is_wakeup`）。

## 配置說明

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 9, 12, 25, 26, 27]"   # 全局：订阅的事件 intents（JSON数组，支持事件名）

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                 # QQ机器人应用ID（必填）
secret = "YOUR_CLIENT_SECRET"        # QQ机器人客户端密钥（必填）
mode = "websocket"                   # 事件接收方式：websocket / webhook
bot_id = ""                          # 机器人ID（留空自动获取；可手动填写用于 Using() 定位）
gateway_url = ""                     # WebSocket网关地址（留空通过 /gateway/bot 动态获取）
api_base_url = "https://api.bot.qq.com"  # API根地址（可自定义用于代理）
access_token_url = ""                # 自定义token接口（留空使用官方接口）
webhook_path = "/webhook"            # Webhook回调路径（mode=webhook 时生效）
enabled = true
```

**v5 破壞性變更：**
- `sandbox` 欄位已廢棄：官方統一使用 `api.bot.qq.com`，舊配置中的 sandbox 會自動遷移並忽略（列印警告）
- 舊版扁平配置（`[QQBot_Adapter]` 下直接寫 appid/secret）會自動遷移到 `accounts.default`
- 框架為**軟依賴**：安裝適配器不會拉動框架版本；運行時檢測 `ErisPulse>=2.7.1` 並提示

**intents 說明（支持位序號或事件名）：**

| 位 | 事件名 | 說明 |
|----|--------|------|
| 0 | GUILDS | 頻道變更 |
| 1 | GUILD_MEMBERS | 頻道成員變更 |
| 9 | GUILD_MESSAGES | 頻道訊息（私域需審核） |
| 10 | GUILD_MESSAGE_REACTIONS | 頻道訊息表態 |
| 12 | DIRECT_MESSAGE | 頻道私信 |
| 24 | GROUP_MEMBER | 群成員變更（**v5新增**） |
| 25 | GROUP_AND_C2C_EVENT | 群@訊息與私聊訊息 |
| 26 | INTERACTION | 交互事件（按鈕等） |
| 27 | MESSAGE_AUDIT | 訊息審核事件 |
| 28 | FORUMS_EVENT | 論壇事件（僅私域） |
| 29 | AUDIO_ACTION | 音頻操作 |
| 30 | PUBLIC_GUILD_MESSAGES | 頻道訊息（公域） |

```toml
# 两种写法等价
intents = "[0, 9, 12, 25, 26, 27]"
intents = '["GUILDS", "GUILD_MESSAGES", "DIRECT_MESSAGE", "GROUP_AND_C2C_EVENT", "INTERACTION", "MESSAGE_AUDIT"]'
```

## 標準化對齊

本節說明適配器與 ErisPulse 標準化規範對齊的行為。規範詳情參見 SDK 文件《請求操作規範》（`docs/zh-CN/standards/request-action-spec.md`）與《API 響應規範》（`docs/zh-CN/standards/api-response.md`）。

### 錯誤碼規範化（5.3.x）

- **平台錯誤統一 34100**：QQ官方 API 返回錯誤時返回 `retcode=34100`，原始響應（含官方 `code`/`message`）保留在 `qqbot_raw` 欄位（媒體上傳失敗同樣使用 34100）
- **未知錯誤碼歸一化（有意保留）**：官方未公開語義的錯誤碼（如 `49001`）同樣歸一化為 `retcode=34100`，不做本地語義映射；呼叫方按 `qqbot_raw.code` 判斷具體平台錯誤
- **提示碼按成功處理**：官方提示類碼 `304023` / `304024` 視為警告，按成功響應（`retcode=0`）返回，原始響應保留在 `qqbot_raw`
- **超時 33001**：API 調用超時返回 `retcode=33001`（原 32000 不再使用）
- **撤回上下文缺失 10003**：`delete_message` 未找到訊息歸屬上下文時返回 `retcode=10003`（參數錯誤）
- **請求族保留 34001/34003**：請求不存在或已過期返回 `34001`；請求上下文缺少路由參數返回 `34003`

| retcode | 說明 |
|---------|------|
| 0 | 成功 |
| 10001 | 參數缺失/端點為空 |
| 10002 | 不支持的動作 |
| 10003 | 無法確定發送目標/帳戶、撤回上下文缺失等參數錯誤 |
| 33000 | 網路/API調用異常 |
| 33001 | 請求超時 |
| 34001 | 請求不存在或已過期（Request DSL） |
| 34003 | 請求上下文缺少路由參數（Request DSL） |
| 34100 | 平台業務錯誤（原始響應與官方 code 保留在 `qqbot_raw`） |

### 錯誤處理與重試策略（5.5.0）

- 失敗依 `err_code` 判定（相容舊 `code`）；錯誤統一歸一化為 `retcode=34100`，原始回應保留在 `qqbot_raw`。
- 自動重試僅限 `50000000~59999999` 伺服器內部錯誤（1s 起指數退避、上限 8s、抖動 ≤0.5s，`API_RETRY_TIMES` 最多重試 2 次）與 `40011027`（AccessToken 無效/過期：重新取得 token 後重試，計入上限）。
- 其餘錯誤不重試；重試復用同一請求體，確保 `msg_id`+`msg_seq` 冪等。

### 通知事件命名（5.3.x）

好友增刪通知事件統一為標準命名：

| 官方事件 | 轉換後 detail_type | 說明 |
|----------|-------------------|------|
| FRIEND_ADD | `friend_increase` | 好友添加（原 `friend_add` 已廢棄） |
| FRIEND_DEL | `friend_decrease` | 好友刪除（原 `friend_del` 已廢棄） |

### 請求上下文留存（5.3.2 起）

入群申請事件入口將 `request_id` 映射到申請上下文（群/申請人 openid）並快取（TTL 3600 秒、上限 512 條，請求處理成功後清理），執行審批時路由到 `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`。

### 擴展動作路由（5.3.x）

頻道成員權限查詢通過帶平台前綴的擴展動作提供：

```python
result = await qqbot.Api.call("qqbot.get_channel_member_permissions", channel_id="...", member_id="...")
```

### Stream 發送讀 send_context

流式訊息（`.Stream()`）讀取 `send_context`：事件鏈內自動使用當前事件來源帳戶，顯式 `Using()` 指定的帳戶優先。

## 訊息發送

### 基礎發送

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# 发送文本
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# 群聊@成员（平台仅 markdown 消息渲染 @，自动以 msg_type=2 发送）
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@你")
await qqbot.Send.To("group", group_openid).AtAll().Text("公告")

# 频道消息（@ 自动使用 <@user_id> 格式）
await qqbot.Send.To("channel", channel_id).Text("频道消息")

# 频道私信（先创建会话）
dms = await qqbot.create_dms(user_id, source_guild_id)
await qqbot.Send.To("dms", dms["data"]["guild_id"]).Text("私信")

# 回复消息（被动回复，自动携带 msg_id）
await qqbot.Send.To("group", group_openid).Reply(msg_id).Text("回复内容")

# 多账户（Using/Account 指定账户名或 bot_id）
await qqbot.Send.Using("account2").To("group", group_openid).Text("来自第二个机器人")
```

群聊 `@成員`（`At()`、`mention` 段、`event.reply(..., at_sender=True)`）：QQ 官方僅在 markdown 訊息中渲染 `<qqbot-at-user id="member_openid" />`，含 `mention` 段的群文字訊息因此自動作為 markdown 訊息（`msg_type=2`）傳送，正文寫入 `markdown.content` 並按 Markdown 語法渲染；與原生 `Markdown()` 同用時 `@` 標籤併入 `markdown.content` 開頭，範本 Markdown 無法注入 `@`。與富媒體段（image/voice/video/file）同發時 `msg_type=7` 不渲染 `@`，適配器移除 `@` 標籤並列印 warning。`AtAll()`（`<qqbot-at-everyone />`）在文字訊息中即可渲染，需機器人為群管理員且每群每天 1 次，不觸發型別切換。頻道（`<@user_id>`）與單聊（`<qqbot-at-user>`）的 `mention` 段仍寫入文字訊息的 `content`。

### 富媒體

```python
# URL / 本地路径 / 二进制三态支持；超过5MB自动分片上传
await qqbot.Send.To("group", gid).Image("https://example.com/img.png")
await qqbot.Send.To("user", uid).Image("/path/to/local.png")
await qqbot.Send.To("user", uid).Voice(open("audio.mp3", "rb").read())
await qqbot.Send.To("user", uid).Video("https://example.com/v.mp4")
await qqbot.Send.To("user", uid).File(b"...", filename="doc.pdf")

# 频道图片走 multipart 直传（file_image）
await qqbot.Send.To("channel", cid).Image(open("img.png", "rb").read())
```

`file_type` 映射：圖片=1、視頻=2、語音=3、文件=4（按訊息段類型自動判定，`file` 段按擴展名推斷）。

### Markdown / Ark / Embed / Keyboard

```python
# 原生 Markdown
await qqbot.Send.To("group", gid).Markdown("# 标题\n- 列表项")

# 模板 Markdown
await qqbot.Send.To("user", uid).Markdown(template_id=1, kv=[{"key": "title", "value": "通知"}])
await qqbot.Send.To("user", uid).Markdown(custom_template_id="23456", kv=[...])

# Ark 模板
await qqbot.Send.To("user", uid).Ark(23, [{"key": "a", "value": "b"}])

# Embed（仅频道/频道私信）
await qqbot.Send.To("channel", cid).Embed({"title": "标题", "content": "内容"})

# 键盘（自动置为 markdown 类型并附带 bot_appid）
keyboard = {"content": {"rows": [[{"label": "确认", "type": 2, "data": "ok"}]]}}
await qqbot.Send.To("group", gid).Keyboard(keyboard).Text("请选择")

# 合并转发（官方 md 无折叠语法，渲染为引用列表；需原生 Markdown 权限，失败自动回退纯文本）
await qqbot.Send.To("group", gid).MergeForward(nodes)
```

### 流式訊息（v5 新增，單聊）

```python
# 一次性流式发送（input_state=10 直接完成）
await qqbot.Send.To("user", openid).Stream("回答内容")

# 多轮追加流式
r = await qqbot.stream_message(openid, "第一段", input_state=1, msg_id=被动msg_id)
stream_id = r["data"]["id"]
r = await qqbot.stream_message(openid, "第二段", stream_msg_id=stream_id, index=1, input_state=1)
r = await qqbot.stream_message(openid, "最后一段", stream_msg_id=stream_id, index=2, input_state=10)
```

### 撤回訊息

```python
# 标准 Api 动作：自动按消息来源（群/私聊/频道/私信）路由到对应撤回端点
await qqbot.Api.delete_message(message_id)
```

適配器自動登記收發訊息的歸屬目標，無需手工傳入 group_id/channel_id；上下文缺失時返回 `retcode=10003`。

## OneBot12 標準Api動作（v5 新增）

```python
# 机器人信息
result = await qqbot.Api.get_self_info()

# 群管理
result = await qqbot.Api.get_group_info(group_openid)          # {group_id, group_name}
result = await qqbot.Api.get_group_member_list(group_openid)   # 自动分页聚合
result = await qqbot.Api.get_group_member_info(group_openid, member_openid)

# 频道
result = await qqbot.Api.get_guild_list()
result = await qqbot.Api.get_guild_info(guild_id)
result = await qqbot.Api.get_guild_member_list(guild_id)
result = await qqbot.Api.get_channel_list(guild_id)
result = await qqbot.Api.get_channel_info(guild_id, channel_id)
await qqbot.Api.set_channel_name(guild_id, channel_id, "新名称")
await qqbot.Api.leave_channel(guild_id, channel_id)            # 删除子频道

# 元动作
result = await qqbot.Api.get_status()   # {"good": bool, "bots": [...]}
result = await qqbot.Api.get_version()  # {"impl": "ErisPulse-QQBotAdapter", "onebot_version": "12"}

# 多账户
result = await qqbot.Api.Using("account2").get_self_info()
```

支持的標準動作：`get_self_info` / `get_user_info` / `get_group_info` / `get_group_member_info` / `get_group_member_list` / `get_guild_info` / `get_guild_list` / `get_guild_member_info` / `get_guild_member_list` / `get_channel_info` / `get_channel_list` / `set_channel_name` / `leave_channel` / `delete_message` / `get_status` / `get_version` / `get_supported_actions` / `upload_file` / `upload_file_fragmented`（含階段方法）。不支持的動作返回 `retcode=10002`（如 `get_friend_list`，QQ官方無對應接口）。

### 標準文件動作

- `upload_file`：經 `/v2/{users|groups}/{id}/files`（`url` / `file_data`）上傳富媒體，返回平台 `file_info` 作為 `file_id`（帶 TTL，僅可用於同一目標）。**籤名擴展**：必須提供 `target_type`（`user`/`group`）與 `target_id` 綁定會話目標（平台接口要求目標上下文），偏離 OB12 標準籤名。
- `upload_file_fragmented`：prepare / transfer / finish 三階段；適配器在本地緩衝分片，finish 校驗整文件 SHA256 後走平台 `upload_prepare → PUT → upload_part_finish → 合併` 流程。prepare 同樣必須提供 `target_type` / `target_id`。
- `get_file`：QQ 開放平台未提供文件下載接口，返回 `retcode=10002`。

## 請求操作（Request DSL，v5 新增）

`GROUP_JOIN_REQUEST`（入群申請）事件轉換為一對一交互的 `request` 事件，支持標準化審批：

```python
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join_request(event):
    if event.get("platform") != "qqbot":
        return
    # 自动审批通过
    result = await event.approve()
    # 或拒绝：await event.reject(comment="不符条件")
    # 或指定账户：await qqbot.Request(event["request_id"]).Using("account2").accept()
```

- `request_id` = 官方 `join_request_id`
- 適配器自動快取申請上下文（群/申請人 openid），執行時路由到 `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`
- 拒絕可附 `reject_reason`；上下文過期返回 `retcode=34001`

也可以直接調用平台方法：

```python
await qqbot.approve_group_join(group_openid, member_openid, join_request_id, approve=True)
await qqbot.approve_group_join(group_openid, member_openid, approve=False, reject_reason="理由")
```

## 平台原生API方法族

適配器暴露完整QQ官方API（第一個參數多為目標ID，`account_id` 可選指定帳戶）：

### 機器人 / 交互
`get_me()`、`reply_interaction(interaction_id, code=0)`

### 頻道（Guild）
`get_guilds()`、`get_guild(guild_id)`、`mute_guild_all(guild_id, mute_seconds)`、
`get_guild_roles` / `create_guild_role` / `update_guild_role` / `delete_guild_role`、
`get_guild_api_permission`、`demand_guild_api_permission(guild_id, channel_id, path, method, desc)`

### 子頻道（Channel）
`get_channels`、`get_channel`、`create_channel(guild_id, name, type=0, ...)`、`update_channel(channel_id, name=..., ...)`、`delete_channel`、
`get_channel_pins`、`pin_message`、`unpin_message`

### 頻道成員
`get_guild_members`、`get_guild_member`、`mute_guild_members`（批量/全頻道）、`mute_guild_member`、
`add_guild_member_role` / `remove_guild_member_role`、`kick_guild_member`

### 權限 / 公告 / 表態
`get_channel_role_permissions`、`update_channel_role_permissions`、`get_channel_member_permissions`（擴展動作 `qqbot.get_channel_member_permissions`）、`update_channel_member_permissions`、`create_announce`（已下線，保留相容）、
`add_reaction`、`delete_reaction`、`get_reaction_users`

### 日程 / 帖子 / 音頻
`get_schedules`、`get_schedule`、`create_schedule`、`update_schedule`、`delete_schedule`、
`get_threads`、`get_thread`、`publish_thread(channel_id, title, content, format=3)`、`delete_thread`、
`control_audio(channel_id, audio_url, text, status)`、`mic_online`、`mic_offline`

### 群管理（v2，**部分接口僅白名單機器人開放**）
```python
await qqbot.get_group_info_raw(group_openid)          # 群信息
await qqbot.get_group_bot_state(group_openid)         # 机器人在群状态（含 admin_permissions）
await qqbot.get_group_announces(group_openid)         # 群公告列表（游標分頁，含入群須知）
await qqbot.get_group_members(group_openid)           # 成员列表（含 next_cursor）
await qqbot.get_group_member(group_openid, member_openid)
await qqbot.batch_remove_group_members(group_openid, [member_openid], add_to_blacklist=False)
await qqbot.get_group_member_blacklist(group_openid)
await qqbot.update_group_member_blacklist(group_openid, "add", [member_openid])
await qqbot.get_group_join_requests(group_openid)     # 入群申请列表
await qqbot.approve_group_join(...)                   # 审批入群
await qqbot.get_group_restrict_setting(group_openid)  # 禁言设置
await qqbot.set_group_restrict(group_openid, [{"op": "add", "member_openid": "...", "mute_expire_at": 123}])
# 入群审批策略
await qqbot.get_join_approval_strategies()
await qqbot.create_join_approval_strategy(strategy_dict)
await qqbot.update_join_approval_strategy(strategy_id, **fields)
await qqbot.delete_join_approval_strategy(strategy_id)
await qqbot.execute_join_approval_strategy(strategy_id)
await qqbot.update_join_approval_strategy_whitelist(strategy_id, "add", [user_ids])
```

### 自定義菜單 / 指令面板（v5 新增）
```python
# 全局自定义菜单（仅 C2C 生效；子菜单最多5项不可嵌套）
menu_items = [
    {"type": "send_message", "content": {"label": "帮助", "content": "/help"}},
    {"type": "link", "content": {"label": "官网", "content": "https://example.com"}},
]
await qqbot.update_custom_menu(menu_items)
result = await qqbot.get_custom_menu()

# 指令面板（scope: c2c/group/channel/dm；每机器人最多20个）
await qqbot.create_command_panel("c2c", [
    {"type": "command", "content": {"label": "查询天气", "content": "/weather"}},
    {"type": "link", "content": {"label": "更多", "content": "https://example.com"}},
], remark="面板备注", target_type="all")
await qqbot.get_command_panels("c2c")
await qqbot.get_command_panel(panel_id)
await qqbot.update_command_panel(panel_id, items)
await qqbot.delete_command_panel(panel_id)
await qqbot.update_command_panel_targets(panel_id, "add", user_openids=[...])
```

## WebSocket 連線

### 連線流程

1. appId + clientSecret 獲取 access_token（`POST https://bots.qq.com/app/getAppAccessToken`）
2. 通過 `GET /gateway/bot` 動態獲取網關地址（配置 `gateway_url` 時直接使用）
3. 收到 OP_HELLO（op=10），獲取心跳間隔
4. 發送 OP_IDENTIFY（op=2）鑑權（intents 支持位運算組合）
5. 收到 READY，獲取 session_id 與 bot_id，發送 connect meta 事件
6. 心跳循環（op=1）與事件分發（op=0）

### 斷線重連

- 最大重連 50 次，指數退避 `min(5 * 2^n, 300)` 秒
- 收到 OP_RECONNECT（op=7）保留會話（Resume）；OP_INVALID_SESSION（op=9）重新 Identify
- 收發正常時自動重置重連計數

### Token 管理

- access_token 有效期 7200 秒，**提前 45 秒自動刷新**（請求時惰性檢查）
- 刷新失敗自動重試 3 次（遞增延遲）
- 請求頭：`Authorization: QQBot {token}` + **`X-Union-Appid: {appid}`**（v5 新增）

## Webhook 接入（v5 新增）

將帳戶 `mode` 設為 `webhook` 即可改用 HTTP 回調接收事件：

```toml
[QQBot_Adapter.accounts.mybot]
appid = "..."
secret = "..."
mode = "webhook"
webhook_path = "/webhook"    # 多 webhook 账户自动追加账户名避免冲突
```

- 適配器通過 ErisPulse router 註冊 HTTP 路由，啟動日誌會輸出完整回調 URL
- **Ed25519 驗籤**：種子 = secret 循環填充至 32 字節；驗證 `X-Signature-Ed25519` 對 `X-Signature-Timestamp + body` 的籤名
- 自動處理 op=13 籤名驗證握手（回調地址配置校驗）與 op=0 事件分發
- 依賴 `cryptography` 庫（已隨適配器安裝）

## 事件訂閱與 openid 體系

1. QQBot 使用 openid 體系而非QQ號，用戶/群標識均為 openid 字符串
2. 群訊息預設僅在用戶@機器人時收到（`GROUP_AT_MESSAGE_CREATE`）
3. **接收全部群訊息**：需在 [QQ開放平台](https://q.qq.com/) 機器人管理後臺開啟相應權限（無API可設置）；開通後非@群訊息以 `GROUP_MESSAGE_CREATE` 推送，適配器已完整支持轉換（標記 `qqbot_is_at_message=false`；若訊息中含@機器人標記則自動識別為@訊息）
4. **@檢測**：QQ 的"被@"由事件名承載，且群訊息 @ 標記為 `<@{群空間openid}>`（與 READY bot_id 不同 id 體系）。適配器自動解析兩種標記風格並注入/歸一化機器人 mention 段，保證 `on_at_message()`/`is_at_message()` 可用；同時自動學習機器人在各群的 openid，使"接收全部群訊息"模式下的 `GROUP_MESSAGE_CREATE` 中@訊息也能被識別（原始 openid 保留在 mention 段 `data.qqbot_openid`）
5. 被動回覆：群/私聊訊息需攜帶 `msg_id` 或 `event_id`，適配器自動快取並附加
6. `event_id` 不能與富媒體混發（官方限制），適配器自動降級處理
7. 發送可能觸發審核，結果通過 `qqbot_audit_pass` / `qqbot_audit_reject` 事件通知
8. 程序退出調用 `shutdown()` 釋放資源

## 使用示例

### 處理群訊息（@檢測）

```python
from ErisPulse.Core.Event import message

@message.on_at_message()
async def handle_at(event):
    if event.get("platform") != "qqbot":
        return
    text = event.get_text()
    if text == "签到":
        await event.reply("已签到")
```

### 處理按鈕交互

```python
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_interaction(event):
    if event.get("detail_type") != "qqbot_interaction":
        return
    button_id = event.get("qqbot_button_id")
    await qqbot.reply_interaction(event.get("qqbot_interaction_id"), code=0)
    if button_id == "confirm":
        await qqbot.Send.To("group", event.get("group_id")).Text("已确认")
```

### 多帳戶啟動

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

兩個帳戶並行啟動：bot_a 走 WebSocket，bot_b 走 Webhook，互不影響。
