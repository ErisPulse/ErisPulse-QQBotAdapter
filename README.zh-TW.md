[English](README.md) | [簡體中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-QQBotAdapter" />

# ErisPulse-QQBotAdapter

**ErisPulse QQ 官方機器人適配器 — 群聊 / 私聊 / 頻道**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## 簡介

QQBotAdapter 是基於 [ErisPulse](https://github.com/ErisPulse/ErisPulse/) 架構的QQ官方機器人協議適配器，整合群聊、私聊、頻道等多種場景的功能模塊，提供統一的事件處理和訊息操作接口。

**v5.0 主要變更：**
- 對齊官方最新 API：統一域名 `api.bot.qq.com`、新增 `X-Union-Appid` 頭、sandbox 廢棄
- **雙接入模式**：WebSocket 長連線 / Webhook HTTP 回調（Ed25519 驗籤）
- **多帳戶並行**：每帳戶獨立連線與 token 管理，`Using()` 靈活切換
- **OneBot12 標準Api動作**：`Api.get_group_info()` / `Api.delete_message()` 等跨平台統一調用
- **請求操作**：入群申請（GROUP_JOIN_REQUEST）標準化 `accept()/reject()` 審批
- **流式訊息**：單聊流式輸出（stream_messages）
- 全量平台API方法族：群管理、菜單面板、日程、帖子、表態、分片上傳等

## 平台原生事件映射關係

| 官方事件命名 | Adapter事件命名 |
|--------------|----------------|
| C2C_MESSAGE_CREATE | private_message |
| GROUP_AT_MESSAGE_CREATE | group_message |
| GROUP_MESSAGE_CREATE | group_message（非@群訊息，需後臺開通接收全部訊息權限） |
| AT_MESSAGE_CREATE | channel_message |
| MESSAGE_CREATE | channel_message |
| DIRECT_MESSAGE_CREATE | direct_message |
| FRIEND_ADD | friend_add |
| FRIEND_DEL | friend_del |
| GROUP_ADD_ROBOT | group_add |
| GROUP_DEL_ROBOT | group_del |
| GROUP_MSG_REJECT | group_block（已下線，合併至 GROUP_BOT_RECV_SCOPE_CHANGE） |
| GROUP_MSG_RECEIVE | group_allow（已下線，合併至 GROUP_BOT_RECV_SCOPE_CHANGE） |
| GROUP_BOT_RECV_SCOPE_CHANGE | qqbot_group_recv_scope_change（v5.5.0新增） |
| GROUP_BOT_PROACTIVE_MSG_CHANGE | qqbot_group_proactive_msg_change（v5.5.0新增） |
| GROUP_BOT_PERMISSION_CHANGE | qqbot_group_bot_permission_change（v5.5.0新增） |
| C2C_MSG_REJECT | private_block |
| C2C_MSG_RECEIVE | private_allow |
| GROUP_MEMBER_ADD | group_member_add（v5新增） |
| GROUP_MEMBER_REMOVE | group_member_remove（v5新增） |
| GROUP_MEMBER_ROLE_CHANGE | qqbot_group_member_role_change（v5.5.0新增） |
| GROUP_JOIN_REQUEST | group_join_request（v5新增，request事件） |
| GUILD_MEMBER_ADD | guild_member_add |
| GUILD_MEMBER_UPDATE | guild_member_update |
| GUILD_MEMBER_REMOVE | guild_member_remove |
| INTERACTION_CREATE | interaction |
| MESSAGE_AUDIT_PASS | audit_pass |
| MESSAGE_AUDIT_REJECT | audit_reject |

這僅僅在 `sdk.adapter.qqbot.on()` 的時候生效，你完全可以使用標準OneBot12事件（`sdk.adapter.on`）來獲取訊息。

### OneBot12標準事件類型

| 事件類型 | detail_type | 說明 |
|----------|-------------|------|
| 訊息事件（私聊） | private | 用戶發送的私聊訊息 |
| 訊息事件（群聊） | group | 群內訊息（@或非@） |
| 訊息事件（頻道） | channel | 頻道內訊息 |
| 請求事件（入群申請） | group | **type=request**，含 request_id，支持審批 |
| 好友增加/刪除 | friend_add / friend_del | 用戶添加/刪除機器人好友 |
| 群增加/減少 | group_increase / group_decrease | 群添加/移除機器人 |
| 群訊息屏蔽/允許 | group_block / group_allow | 群拒絕/允許機器人訊息（已下線，見 qqbot_group_recv_scope_change） |
| 群機器人主動訊息開關變更 | qqbot_group_proactive_msg_change | 群主/管理員開關機器人主動訊息（v5.5.0新增） |
| 群機器人接收範圍變更 | qqbot_group_recv_scope_change | 取代 group_block / group_allow（v5.5.0新增） |
| 群機器人管理員權限變更 | qqbot_group_bot_permission_change | 管理員權限項變更（v5.5.0新增） |
| 群成員角色變更 | qqbot_group_member_role_change | 成員被設為/取消管理員等（v5.5.0新增） |
| 私聊屏蔽/允許 | private_block / private_allow | 用戶拒絕/允許機器人私聊 |
| 群成員增加/減少 | group_member_increase / group_member_decrease | **群**成員變更（v5新增） |
| 頻道成員增加/更新/減少 | guild_member_increase / guild_member_update / guild_member_decrease | **頻道**成員變更 |
| 頻道伺服器創建/更新/刪除 | guild_create / guild_update / guild_delete | 頻道伺服器變更 |
| 子頻道創建/更新/刪除 | channel_create / channel_update / channel_delete | 子頻道變更 |
| 音頻子頻道進出 | qqbot_channel_enter / qqbot_channel_exit | 用戶進入/離開音頻直播子頻道（v5新增） |
| QQBot交互事件 | qqbot_interaction | 按鈕點擊等交互 |
| QQBot審核通過/拒絕 | qqbot_audit_pass / qqbot_audit_reject | 訊息審核結果 |
| QQBot表情回應添加/移除 | qqbot_reaction_add / qqbot_reaction_remove | 訊息表情回應 |
| QQBot音頻開始/結束 | qqbot_audio_start / qqbot_audio_finish | 音頻播放 |
| QQBot訊息刪除 | qqbot_message_delete | 訊息被刪除 |
| QQBot論壇事件 | qqbot_forum_* | 論壇主帖/帖子/回覆/審核（私域） |

---

## 訊息發送示例

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# 发送文本消息
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# 发送带@的消息（群聊 @成员 以 markdown 消息发送：平台仅 markdown 消息渲染 @）
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@你")
await qqbot.Send.To("group", group_openid).AtAll().Text("公告通知")

# 发送回复消息（被动回复）
await qqbot.Send.To("group", group_openid).Reply("msg_id").Text("回复内容")

# 发送图片（URL / 本地路径 / 二进制三态；超过5MB自动分片上传）
await qqbot.Send.To("group", group_openid).Image("https://example.com/image.png")

# 发送 Markdown（原生 / 模板）
await qqbot.Send.To("group", group_openid).Markdown("# 标题\n- 列表项")
await qqbot.Send.To("user", user_openid).Markdown(template_id=1, kv=[{"key": "title", "value": "通知"}])

# 发送 Ark 模板消息
await qqbot.Send.To("user", user_openid).Ark(template_id=1, kv=[{"key": "title", "value": "标题"}])

# 发送 Embed 消息（频道）
await qqbot.Send.To("channel", channel_id).Embed({"title": "标题", "content": "内容"})

# 发送带键盘的消息（自动置为 markdown 类型并附带 bot_appid）
keyboard = {"content": {"rows": [[{"label": "确认", "type": 2, "data": "confirm"}]]}}
await qqbot.Send.To("group", group_openid).Keyboard(keyboard).Text("请选择")

# 流式消息（单聊）
await qqbot.Send.To("user", user_openid).Stream("回答内容")

# 多账户
await qqbot.Send.Using("account2").To("group", group_openid).Text("来自第二个机器人")

# 使用 Raw_ob12 发送 OneBot12 格式消息
message = [
    {"type": "text", "data": {"text": "第一行"}},
    {"type": "image", "data": {"file": "https://example.com/img.jpg"}},
]
await qqbot.Send.To("group", group_openid).Raw_ob12(message)
```

---

## 標準Api動作與請求操作（v5 新增）

```python
# OneBot12 标准Api动作（跨平台统一调用）
result = await qqbot.Api.get_self_info()                     # 机器人信息
result = await qqbot.Api.get_group_info(group_openid)        # 群信息
result = await qqbot.Api.get_group_member_list(group_openid) # 群成员列表（自动分页）
result = await qqbot.Api.get_guild_list()                    # 频道列表
result = await qqbot.Api.get_channel_list(guild_id)          # 子频道列表
await qqbot.Api.delete_message(message_id)                   # 撤回消息（自动路由端点）
result = await qqbot.Api.get_status()                        # 运行状态

# 请求操作：入群申请审批
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join(event):
    if event.get("platform") == "qqbot":
        await event.approve()                     # 同意
        # await event.reject(comment="理由")      # 拒绝
```

---

### 配置說明

首次運行會自動生成預設配置。

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 25]"                  # 订阅的事件 intents（默认最小权限：频道基础+群/单聊消息；Dashboard 中可视化勾选）

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                  # QQ机器人应用ID（必填）
secret = "YOUR_CLIENT_SECRET"         # QQ机器人客户端密钥（必填）
mode = "websocket"                    # websocket / webhook
webhook_path = "/webhook"             # mode=webhook 时生效（Dashboard 中仅 webhook 模式显示）
bot_id = ""                           # 留空自动获取（可手动填写用于 Using() 定位）
enabled = true
```

**配置項說明：**
- `appid` / `secret`：從 [QQ開放平台](https://q.qq.com/) 獲取（必填）
- `mode`：事件接收方式，`websocket`（預設，長連線）或 `webhook`（HTTP 回調 + Ed25519 驗籤）
- `intents`：事件訂閱，預設最小權限 `[0, 25]`。**只訂閱機器人已開通的權限**——訂閱未開通的 intent 會被網關拒絕（op 9 會話無效，適配器會自動降級到最小權限並留痕）。常用位：`0` 頻道 / `9,30` 頻道訊息（9 為私域）/ `12` 頻道私信 / `24` 群成員 / `25` 群單聊（需開通群聊能力）/ `26` 交互 / `27` 審核（私域）
- `gateway_url`：WebSocket 網關地址，留空時通過 `/gateway/bot` 動態獲取（支持代理/私有部署）
- `api_base_url`：OpenAPI 根地址，預設 `https://api.bot.qq.com`
- 多帳戶：在 `accounts` 下添加多個帳戶即可並行接入（可混合 websocket/webhook 模式）

> **v5 破壞性變更**：官方已統一使用 `api.bot.qq.com`，`sandbox` 配置廢棄（自動遷移忽略）；舊版扁平配置自動遷移到 `accounts.default`。

---

## QQBot平台特有功能

請參考 [QQBot平台特性文件](platform-features.md) 了解QQBot平台的特有功能，包括openid體系、頻道系統、群管理API、菜單面板、流式訊息、訊息審核、交互事件、Webhook接入等內容。

詳細的事件轉換對照請參考 [轉換對照文件](CoverToOnebot12.md)。

## 事件監聽示例

### 使用 Event 模塊（推薦）

```python
from ErisPulse.Core.Event import message, notice, request

# @消息（群内@机器人触发，适配器自动注入机器人 mention 段）
@message.on_at_message()
async def handle_at(event):
    if event["platform"] == "qqbot":
        text = event.get_text()
        if text == "签到":
            await event.reply("已签到")

@message.on_message()
async def handle_message(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "private":
            pass  # 处理私聊消息
        elif detail_type == "group":
            pass  # 处理群消息
        elif detail_type == "channel":
            pass  # 处理频道消息

@notice.on_notice()
async def handle_notice(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "qqbot_interaction":
            button_id = event.get("qqbot_button_id", "")

@request.on_request()
async def handle_request(event):
    if event["platform"] == "qqbot":
        await event.approve()  # 自动审批入群申请
```

### 使用平台原生事件

```python
qqbot = sdk.adapter.get("qqbot")

@qqbot.on("C2C_MESSAGE_CREATE")
async def handle_private_message(data):
    pass

@qqbot.on("GROUP_JOIN_REQUEST")
async def handle_join_request(data):
    pass
```

### 使用 OneBot12 標準事件

```python
@sdk.adapter.on("message")
async def handle_message(event):
    if event["platform"] == "qqbot":
        bot_id = event["self"]["user_id"]
        print(f"消息来自Bot: {bot_id}")
```

## 注意事項：

1. 確保在調用 `startup()` 前完成所有處理器的註冊
2. QQBot使用 openid 體系而非QQ號，用戶和群的標識均為 openid 字符串
3. 群訊息預設僅在用戶@機器人時才會收到（`GROUP_AT_MESSAGE_CREATE`）；如需接收全部群訊息，請在 [QQ開放平台](https://q.qq.com/) 機器人管理後臺開啟權限（無API），非@訊息將以 `GROUP_MESSAGE_CREATE` 推送
4. **@檢測已支持**：適配器自動解析 `<@openid>`/`<qqbot-at-user>` 兩種標記並注入/歸一化機器人 mention 段，`on_at_message()`/`event.is_at_message()` 可直接使用；同時自動學習機器人在各群的 openid，"接收全部群訊息"模式下 `GROUP_MESSAGE_CREATE` 中的@訊息也能識別
5. 發送的訊息可能需要經過審核，通過 `qqbot_audit_pass`/`qqbot_audit_reject` 事件通知結果
6. 媒體文件（圖片、視頻等）會上傳後通過 file_info 發送，支持URL、本地路徑和二進位資料；超過5MB自動分片上傳
7. 程序退出時請調用 `shutdown()` 確保資源釋放
8. access_token 有效期為7200秒，適配器提前45秒自動刷新
9. 群管理部分API（成員列表、入群審批等）僅對白名單機器人開放

---

### 參考連結

- [ErisPulse 主庫](https://github.com/ErisPulse/ErisPulse/)
- [QQBot 官方文件](https://bot.q.qq.com/wiki/)
- [模塊開發指南](https://www.erisdev.com/#docs/developer-guide/README.md)
