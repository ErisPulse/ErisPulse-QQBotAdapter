[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-QQBotAdapter" />

# ErisPulse-QQBotAdapter

**ErisPulse QQ official bot adapter — group / private / channel**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## Overview

QQBotAdapter is a QQ official bot protocol adapter built on the [ErisPulse](https://github.com/ErisPulse/ErisPulse/) architecture. It covers group, private and channel scenarios with unified event handling and message operation interfaces.

**v5.0 main changes:**
- Aligned with the latest official API: unified domain `api.bot.qq.com`, new `X-Union-Appid` header, sandbox deprecated
- **Dual access modes**: WebSocket long connection / Webhook HTTP callback (Ed25519 signature verification)
- **Parallel multi-account**: independent connection and token management per account, flexible switching via `Using()`
- **OneBot12 standard Api actions**: cross-platform unified calls such as `Api.get_group_info()` / `Api.delete_message()`
- **Request actions**: standardized `accept()/reject()` approval for group join requests (GROUP_JOIN_REQUEST)
- **Streaming messages**: private-chat streaming output (stream_messages)
- Full platform API method families: group management, menu panels, schedules, threads, reactions, fragmented upload, etc.

## Platform native event mapping

| Official event name | Adapter event name |
|--------------|----------------|
| C2C_MESSAGE_CREATE | private_message |
| GROUP_AT_MESSAGE_CREATE | group_message |
| GROUP_MESSAGE_CREATE | group_message (non-@ group message; requires the receive-all-messages permission enabled in the console) |
| AT_MESSAGE_CREATE | channel_message |
| MESSAGE_CREATE | channel_message |
| DIRECT_MESSAGE_CREATE | direct_message |
| FRIEND_ADD | friend_add |
| FRIEND_DEL | friend_del |
| GROUP_ADD_ROBOT | group_add |
| GROUP_DEL_ROBOT | group_del |
| GROUP_MSG_REJECT | group_block (offline, merged into GROUP_BOT_RECV_SCOPE_CHANGE) |
| GROUP_MSG_RECEIVE | group_allow (offline, merged into GROUP_BOT_RECV_SCOPE_CHANGE) |
| GROUP_BOT_RECV_SCOPE_CHANGE | qqbot_group_recv_scope_change (new in v5.5.0) |
| GROUP_BOT_PROACTIVE_MSG_CHANGE | qqbot_group_proactive_msg_change (new in v5.5.0) |
| GROUP_BOT_PERMISSION_CHANGE | qqbot_group_bot_permission_change (new in v5.5.0) |
| C2C_MSG_REJECT | private_block |
| C2C_MSG_RECEIVE | private_allow |
| GROUP_MEMBER_ADD | group_member_add (new in v5) |
| GROUP_MEMBER_REMOVE | group_member_remove (new in v5) |
| GROUP_MEMBER_ROLE_CHANGE | qqbot_group_member_role_change (new in v5.5.0) |
| GROUP_JOIN_REQUEST | group_join_request (new in v5, request event) |
| GUILD_MEMBER_ADD | guild_member_add |
| GUILD_MEMBER_UPDATE | guild_member_update |
| GUILD_MEMBER_REMOVE | guild_member_remove |
| INTERACTION_CREATE | interaction |
| MESSAGE_AUDIT_PASS | audit_pass |
| MESSAGE_AUDIT_REJECT | audit_reject |

This only applies when using `sdk.adapter.qqbot.on()`; you can equally use standard OneBot12 events (`sdk.adapter.on`) to receive information.

### OneBot12 standard event types

| Event type | detail_type | Description |
|----------|-------------|------|
| Message event (private) | private | Private message sent by a user |
| Message event (group) | group | In-group message (@ or non-@) |
| Message event (channel) | channel | In-channel message |
| Request event (group join) | group | **type=request**, carries request_id, supports approval |
| Friend add/delete | friend_add / friend_del | User adds/removes the bot as friend |
| Group increase/decrease | group_increase / group_decrease | Group adds/removes the bot |
| Group message block/allow | group_block / group_allow | Group rejects/allows bot messages (offline; see qqbot_group_recv_scope_change) |
| Group bot proactive-message toggle | qqbot_group_proactive_msg_change | Owner/admin toggles proactive messages for the bot (new in v5.5.0) |
| Group bot receive-scope change | qqbot_group_recv_scope_change | Replaces group_block / group_allow (new in v5.5.0) |
| Group bot admin-permission change | qqbot_group_bot_permission_change | Permission items change (new in v5.5.0) |
| Group member role change | qqbot_group_member_role_change | Member promoted/demoted etc. (new in v5.5.0) |
| Private block/allow | private_block / private_allow | User rejects/allows bot private chat |
| Group member increase/decrease | group_member_increase / group_member_decrease | **Group** member changes (new in v5) |
| Channel member increase/update/decrease | guild_member_increase / guild_member_update / guild_member_decrease | **Channel** member changes |
| Guild create/update/delete | guild_create / guild_update / guild_delete | Guild changes |
| Channel create/update/delete | channel_create / channel_update / channel_delete | Sub-channel changes |
| Audio channel enter/exit | qqbot_channel_enter / qqbot_channel_exit | User enters/leaves an audio live sub-channel (new in v5) |
| QQBot interaction event | qqbot_interaction | Interactions such as button clicks |
| QQBot audit pass/reject | qqbot_audit_pass / qqbot_audit_reject | Message audit result |
| QQBot reaction add/remove | qqbot_reaction_add / qqbot_reaction_remove | Message reactions |
| QQBot audio start/finish | qqbot_audio_start / qqbot_audio_finish | Audio playback |
| QQBot message delete | qqbot_message_delete | Message deleted |
| QQBot forum events | qqbot_forum_* | Forum main thread/post/reply/audit (private domain) |

---

## Message sending examples

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# Send a text message
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# Send a message with @ (group @member is sent as a markdown message — QQ renders @ only in markdown)
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@you")
await qqbot.Send.To("group", group_openid).AtAll().Text("Announcement")

# Send a reply (passive reply)
await qqbot.Send.To("group", group_openid).Reply("msg_id").Text("Reply content")

# Send an image (URL / local path / binary; over 5MB auto fragmented upload)
await qqbot.Send.To("group", group_openid).Image("https://example.com/image.png")

# Send Markdown (native / template)
await qqbot.Send.To("group", group_openid).Markdown("# Title\n- List item")
await qqbot.Send.To("user", user_openid).Markdown(template_id=1, kv=[{"key": "title", "value": "Notice"}])

# Send an Ark template message
await qqbot.Send.To("user", user_openid).Ark(template_id=1, kv=[{"key": "title", "value": "Title"}])

# Send an Embed message (channel)
await qqbot.Send.To("channel", channel_id).Embed({"title": "Title", "content": "Content"})

# Send a message with keyboard (automatically set to markdown type with bot_appid)
keyboard = {"content": {"rows": [[{"label": "Confirm", "type": 2, "data": "confirm"}]]}}
await qqbot.Send.To("group", group_openid).Keyboard(keyboard).Text("Please choose")

# Streaming message (private chat)
await qqbot.Send.To("user", user_openid).Stream("Answer content")

# Multi-account
await qqbot.Send.Using("account2").To("group", group_openid).Text("From the second bot")

# Send an OneBot12-format message via Raw_ob12
message = [
    {"type": "text", "data": {"text": "Line one"}},
    {"type": "image", "data": {"file": "https://example.com/img.jpg"}},
]
await qqbot.Send.To("group", group_openid).Raw_ob12(message)
```

---

## Standard Api actions and request operations (new in v5)

```python
# OneBot12 standard Api actions (cross-platform unified calls)
result = await qqbot.Api.get_self_info()                     # Bot info
result = await qqbot.Api.get_group_info(group_openid)        # Group info
result = await qqbot.Api.get_group_member_list(group_openid) # Group member list (auto pagination)
result = await qqbot.Api.get_guild_list()                    # Guild list
result = await qqbot.Api.get_channel_list(guild_id)          # Channel list
await qqbot.Api.delete_message(message_id)                   # Recall a message (auto-routed endpoint)
result = await qqbot.Api.get_status()                        # Run status

# Request operation: group join approval
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join(event):
    if event.get("platform") == "qqbot":
        await event.approve()                     # Approve
        # await event.reject(comment="reason")      # Reject
```

---

### Configuration

Default configuration is generated automatically on first run.

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 25]"                  # Subscribed event intents (default minimal permissions: channel basics + group/private messages; visually selectable in Dashboard)

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                  # QQ bot application ID (required)
secret = "YOUR_CLIENT_SECRET"         # QQ bot client secret (required)
mode = "websocket"                    # websocket / webhook
webhook_path = "/webhook"             # Effective when mode=webhook (shown in Dashboard only for webhook mode)
bot_id = ""                           # Leave empty to auto-fetch (can be set manually for Using() targeting)
enabled = true
```

**Configuration fields:**
- `appid` / `secret`: obtained from the [QQ Open Platform](https://q.qq.com/) (required)
- `mode`: event receiving method, `websocket` (default, long connection) or `webhook` (HTTP callback + Ed25519 verification)
- `intents`: event subscription, default minimal permissions `[0, 25]`. **Only subscribe to permissions the bot has enabled** — subscribing to an unenabled intent is rejected by the gateway (op 9 invalid session; the adapter automatically downgrades to minimal permissions and logs it). Common bits: `0` guilds / `9,30` guild messages (9 is private domain) / `12` guild DMs / `24` group members / `25` group and C2C (requires group capability) / `26` interaction / `27` audit (private domain)
- `gateway_url`: WebSocket gateway address; when empty it is fetched dynamically via `/gateway/bot` (supports proxy/private deployment)
- `api_base_url`: OpenAPI root address, default `https://api.bot.qq.com`
- Multi-account: add multiple accounts under `accounts` for parallel access (websocket/webhook modes can be mixed)

> **v5 breaking change**: the official API now uses `api.bot.qq.com` uniformly; the `sandbox` config is deprecated (auto-migrated and ignored); legacy flat config is auto-migrated to `accounts.default`.

---

## QQBot platform-specific features

See the [QQBot platform features document](platform-features.md) for platform-specific features including the openid system, guild system, group management API, menu panels, streaming messages, message audit, interaction events and Webhook access.

For detailed event conversion mapping see the [conversion mapping document](CoverToOnebot12.md).

## Event listening examples

### Using the Event module (recommended)

```python
from ErisPulse.Core.Event import message, notice, request

# @ message (triggered by @bot in group; the adapter auto-injects the bot mention segment)
@message.on_at_message()
async def handle_at(event):
    if event["platform"] == "qqbot":
        text = event.get_text()
        if text == "check-in":
            await event.reply("Checked in")

@message.on_message()
async def handle_message(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "private":
            pass  # Handle private message
        elif detail_type == "group":
            pass  # Handle group message
        elif detail_type == "channel":
            pass  # Handle channel message

@notice.on_notice()
async def handle_notice(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "qqbot_interaction":
            button_id = event.get("qqbot_button_id", "")

@request.on_request()
async def handle_request(event):
    if event["platform"] == "qqbot":
        await event.approve()  # Auto-approve group join request
```

### Using platform native events

```python
qqbot = sdk.adapter.get("qqbot")

@qqbot.on("C2C_MESSAGE_CREATE")
async def handle_private_message(data):
    pass

@qqbot.on("GROUP_JOIN_REQUEST")
async def handle_join_request(data):
    pass
```

### Using OneBot12 standard events

```python
@sdk.adapter.on("message")
async def handle_message(event):
    if event["platform"] == "qqbot":
        bot_id = event["self"]["user_id"]
        print(f"Message from Bot: {bot_id}")
```

## Notes:

1. Register all handlers before calling `startup()`
2. QQBot uses the openid system rather than QQ numbers; user and group identifiers are openid strings
3. By default group messages are received only when a user @s the bot (`GROUP_AT_MESSAGE_CREATE`); to receive all group messages, enable the permission in the [QQ Open Platform](https://q.qq.com/) bot console (no API); non-@ messages are then pushed as `GROUP_MESSAGE_CREATE`
4. **@ detection supported**: the adapter parses both `<@openid>`/`<qqbot-at-user>` markers and injects/normalizes the bot mention segment, so `on_at_message()`/`event.is_at_message()` work directly; it also learns the bot's openid in each group, so @ messages within `GROUP_MESSAGE_CREATE` are recognized in receive-all mode
5. Sent messages may require audit; results are notified via `qqbot_audit_pass`/`qqbot_audit_reject` events
6. Media files (images, videos, etc.) are uploaded and sent via file_info; URL, local path and binary data are supported; over 5MB auto fragmented upload
7. Call `shutdown()` on exit to ensure resources are released
8. access_token is valid for 7200 seconds; the adapter refreshes it 45 seconds early
9. Some group management APIs (member list, join approval, etc.) are open only to whitelisted bots

---

### Reference links

- [ErisPulse main repository](https://github.com/ErisPulse/ErisPulse/)
- [QQBot official documentation](https://bot.q.qq.com/wiki/)
- [Module development guide](https://www.erisdev.com/#docs/developer-guide/README.md)
