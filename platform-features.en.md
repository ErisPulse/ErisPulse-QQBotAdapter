[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# QQBot Platform Features

QQBotAdapter is built on the QQ official bot (QQ OpenAPI) protocol. It integrates group, private and channel scenarios, providing OneBot12 standard events, standard Api actions and request operation interfaces.

---

## Document Info

- Module version: 5.5.1
- Maintainer: ErisPulse
- Last updated: 2026-12-26

## Overview

- Platform: QQ official bot development API, supporting group, private and channel scenarios
- Adapter name: QQBotAdapter
- Connection: **WebSocket long connection** (default) or **Webhook HTTP callback** (per-account config, Ed25519 verification)
- Authentication: appId + clientSecret to obtain access_token (7200s, auto-refreshed 45s early)
- API root: `https://api.bot.qq.com` (official unified domain since v5; sandbox deprecated)
- OneBot12 compatibility: full coverage of message send/receive, events, **standard Api actions** and **request operations**
- Multi-account: supported; any accounts under `accounts` run in parallel (websocket/webhook modes can be mixed)

## v5.5.0 Documentation Sync

- Auto suggestions (`suggest_prompt`): C2C text/Markdown and streaming messages support suggestions (max 3 items, each ≤20 Chinese chars, non-empty): `Send.To("user", uid).Suggest([...]).Text(...)`, `Markdown(..., suggest_prompt=[...])`, `Stream(..., suggest_prompt=[...])`, `stream_message(..., suggest_prompt=[...])`.
- Error handling and retry: failures are detected via `err_code` (legacy `code` compatible); only `50000000~59999999` server errors and `40011027` (refresh token, then retry) are retried automatically — exponential backoff with jitter and a retry cap; other errors are never retried and the raw payload stays in `qqbot_raw`.
- New group events: `GROUP_BOT_PROACTIVE_MSG_CHANGE`, `GROUP_BOT_RECV_SCOPE_CHANGE`, `GROUP_BOT_PERMISSION_CHANGE`, `GROUP_MEMBER_ROLE_CHANGE` (intent 25) → notice detail_types `qqbot_group_proactive_msg_change`, `qqbot_group_recv_scope_change`, `qqbot_group_bot_permission_change`, `qqbot_group_member_role_change`; `GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` are offline and merged into `GROUP_BOT_RECV_SCOPE_CHANGE` (legacy mapping kept); group message `event_id` passive reply supports `GROUP_BOT_RECV_SCOPE_CHANGE`.
- Group announcements: `get_group_announces(group_openid, cursor="", limit=10)` (GET /v2/groups/{group_openid}/announces, cursor pagination, announcements + join notice).
- Group fields: `Api.get_group_info` adds `qqbot_owner_openid` / `qqbot_owner_union_openid`; `get_group_bot_state` passes `admin_permissions` through unchanged.
- Offline: channel announce `create_announce` endpoint is offline (signature kept, warning logged on call).
- Group message private reply: `Send.To("user", sender_openid).Reply(group_msg_id)` forwards the group `msg_id` (friendship required, shares the group reply quota).

## v5.4.0 Documentation Sync

- Event fields: group/C2C messages add `member_nickname`, `avatar`, `union_openid`, `union_group_openid`, `member_role` (mapped to standard `role`).
- Structured cards and quotes: `ark_data` → `qqbot_ark` segment (including `ark_type=picture`); `msg_elements` → `qqbot_quote` segment.
- Rich-media card send: `Send.Card(title, description, url, pic_url)` (`msg_type=8`).
- User info: standard `get_user_info(user_id)` (GET /v2/users/{openid}/info).
- Material management: `Api.media_prepare/complete/list/delete`, `Api.upload_markdown_image()`.
- Share link: `Api.generate_url_link(callback_data)`.
- Send options: Markdown `force_verify_image_resource`; C2C `Send.Wakeup()` (`is_wakeup`).

## Configuration

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 9, 12, 25, 26, 27]"   # Global: subscribed event intents (JSON array, event names supported)

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                 # QQ bot application ID (required)
secret = "YOUR_CLIENT_SECRET"        # QQ bot client secret (required)
mode = "websocket"                   # Event receiving method: websocket / webhook
bot_id = ""                          # Bot ID (leave empty to auto-fetch; can be set manually for Using() targeting)
gateway_url = ""                     # WebSocket gateway address (empty: fetched dynamically via /gateway/bot)
api_base_url = "https://api.bot.qq.com"  # API root address (customizable for proxy)
access_token_url = ""                # Custom token endpoint (empty: use the official endpoint)
webhook_path = "/webhook"            # Webhook callback path (effective when mode=webhook)
enabled = true
```

**v5 breaking changes:**
- The `sandbox` field is deprecated: the official API uses `api.bot.qq.com` uniformly; sandbox in legacy config is auto-migrated and ignored (a warning is printed)
- Legacy flat config (appid/secret written directly under `[QQBot_Adapter]`) is auto-migrated to `accounts.default`
- The framework is a **soft dependency**: installing the adapter does not pull the framework version; runtime detects `ErisPulse>=2.7.1` and prompts

**intents description (bit index or event name supported):**

| Bit | Event name | Description |
|----|--------|------|
| 0 | GUILDS | Guild changes |
| 1 | GUILD_MEMBERS | Guild member changes |
| 9 | GUILD_MESSAGES | Guild messages (private domain requires audit) |
| 10 | GUILD_MESSAGE_REACTIONS | Guild message reactions |
| 12 | DIRECT_MESSAGE | Guild direct messages |
| 24 | GROUP_MEMBER | Group member changes (**new in v5**) |
| 25 | GROUP_AND_C2C_EVENT | Group @ messages and private messages |
| 26 | INTERACTION | Interaction events (buttons, etc.) |
| 27 | MESSAGE_AUDIT | Message audit events |
| 28 | FORUMS_EVENT | Forum events (private domain only) |
| 29 | AUDIO_ACTION | Audio actions |
| 30 | PUBLIC_GUILD_MESSAGES | Guild messages (public domain) |

```toml
# The two forms are equivalent
intents = "[0, 9, 12, 25, 26, 27]"
intents = '["GUILDS", "GUILD_MESSAGES", "DIRECT_MESSAGE", "GROUP_AND_C2C_EVENT", "INTERACTION", "MESSAGE_AUDIT"]'
```

## Standardization alignment

This section describes how the adapter aligns with the ErisPulse standardization specifications. See the SDK documents Request Action Specification (`docs/zh-CN/standards/request-action-spec.md`) and API Response Specification (`docs/zh-CN/standards/api-response.md`) for details.

### Error code normalization (5.3.x)

- **Platform errors unified to 34100**: when the QQ official API returns an error, `retcode=34100` is returned; the original response (including official `code`/`message`) is kept in `qqbot_raw` (media upload failures also use 34100)
- **Unknown codes normalized (intentional)**: error codes with unpublished semantics (e.g. `49001`) are likewise normalized to `retcode=34100` with no local semantic mapping; callers read `qqbot_raw.code` for the concrete platform error
- **Notice codes treated as success**: official notice codes `304023` / `304024` are warnings and return a success response (`retcode=0`); the original response is kept in `qqbot_raw`
- **Timeout 33001**: API call timeouts return `retcode=33001` (the former 32000 is no longer used)
- **Missing recall context 10003**: `delete_message` returns `retcode=10003` (parameter error) when the message ownership context is not found
- **Request family keeps 34001/34003**: a nonexistent or expired request returns `34001`; a request context missing routing parameters returns `34003`

| retcode | Description |
|---------|------|
| 0 | Success |
| 10001 | Missing parameter / empty endpoint |
| 10002 | Unsupported action |
| 10003 | Parameter errors such as undeterminable send target/account or missing recall context |
| 33000 | Network / API call exception |
| 33001 | Request timeout |
| 34001 | Request nonexistent or expired (Request DSL) |
| 34003 | Request context missing routing parameters (Request DSL) |
| 34100 | Platform business error (original response and official code kept in `qqbot_raw`) |

### Error handling and retry strategy (5.5.0)

- Failures are detected via `err_code` (legacy `code` compatible); errors normalize to `retcode=34100` with the raw payload preserved in `qqbot_raw`.
- Auto-retry only: `50000000~59999999` server internal errors (exponential backoff from 1s, capped at 8s, jitter ≤0.5s, max 2 retries via `API_RETRY_TIMES`); `40011027` invalid/expired AccessToken refreshes the token and retries (counts toward the retry cap).
- All other errors are not retried; retries reuse the same request body so `msg_id`+`msg_seq` idempotency is preserved.

### Notice event naming (5.3.x)

Friend add/delete notice events use unified standard naming:

| Official event | Converted detail_type | Description |
|----------|-------------------|------|
| FRIEND_ADD | `friend_increase` | Friend added (former `friend_add` deprecated) |
| FRIEND_DEL | `friend_decrease` | Friend deleted (former `friend_del` deprecated) |

### Request context retention (since 5.3.2)

The group join request event entry maps `request_id` to the request context (group/applicant openid) and caches it (TTL 3600 seconds, cap 512 entries, cleaned after successful handling); approval routes to `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`.

### Extension action routing (5.3.x)

Channel member permission queries are provided via a platform-prefixed extension action:

```python
result = await qqbot.Api.call("qqbot.get_channel_member_permissions", channel_id="...", member_id="...")
```

### Stream sending reads send_context

Streaming messages (`.Stream()`) read `send_context`: within an event chain the current event's originating account is used automatically; an account explicitly set via `Using()` takes precedence.

## Message sending

### Basic sending

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# Send text
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# Group @ message (@ members only render in markdown, so it is sent as msg_type=2 automatically)
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@you")
await qqbot.Send.To("group", group_openid).AtAll().Text("Announcement")

# Channel message (@ automatically uses the <@user_id> format)
await qqbot.Send.To("channel", channel_id).Text("Channel message")

# Guild DM (create the session first)
dms = await qqbot.create_dms(user_id, source_guild_id)
await qqbot.Send.To("dms", dms["data"]["guild_id"]).Text("DM")

# Reply (passive reply, automatically carries msg_id)
await qqbot.Send.To("group", group_openid).Reply(msg_id).Text("Reply content")

# Multi-account (Using/Account specifies account name or bot_id)
await qqbot.Send.Using("account2").To("group", group_openid).Text("From the second bot")
```

Group `@member` (`At()`, `mention` segments, `event.reply(..., at_sender=True)`): QQ renders `<qqbot-at-user id="member_openid" />` only in markdown messages, so a group text message containing a `mention` segment is sent automatically as a markdown message (`msg_type=2`): the body goes into `markdown.content` and is rendered as Markdown. Combined with native `Markdown()`, the `@` tag is merged at the start of `markdown.content`; template markdown cannot carry the `@` tag. Combined with a rich-media segment (image/voice/video/file, `msg_type=7`), the `@` is not rendered: the adapter removes the `@` tag and logs a warning. `AtAll()` (`<qqbot-at-everyone />`) renders in plain text messages (the bot must be a group admin, once per group per day) and does not switch the message type. `mention` segments in guild channels (`<@user_id>`) and private chats (`<qqbot-at-user>`) are still written into the text `content`.

### Rich media

```python
# URL / local path / binary supported; over 5MB auto fragmented upload
await qqbot.Send.To("group", gid).Image("https://example.com/img.png")
await qqbot.Send.To("user", uid).Image("/path/to/local.png")
await qqbot.Send.To("user", uid).Voice(open("audio.mp3", "rb").read())
await qqbot.Send.To("user", uid).Video("https://example.com/v.mp4")
await qqbot.Send.To("user", uid).File(b"...", filename="doc.pdf")

# Channel images use multipart direct upload (file_image)
await qqbot.Send.To("channel", cid).Image(open("img.png", "rb").read())
```

`file_type` mapping: image=1, video=2, voice=3, file=4 (auto-determined by segment type; `file` segments inferred by extension).

### Markdown / Ark / Embed / Keyboard

```python
# Native Markdown
await qqbot.Send.To("group", gid).Markdown("# Title\n- List item")

# Template Markdown
await qqbot.Send.To("user", uid).Markdown(template_id=1, kv=[{"key": "title", "value": "Notice"}])
await qqbot.Send.To("user", uid).Markdown(custom_template_id="23456", kv=[...])

# Ark template
await qqbot.Send.To("user", uid).Ark(23, [{"key": "a", "value": "b"}])

# Embed (channel / guild DM only)
await qqbot.Send.To("channel", cid).Embed({"title": "Title", "content": "Content"})

# Keyboard (automatically set to markdown type with bot_appid)
keyboard = {"content": {"rows": [[{"label": "Confirm", "type": 2, "data": "ok"}]]}}
await qqbot.Send.To("group", gid).Keyboard(keyboard).Text("Please choose")

# Merge forward (official md has no collapse syntax, rendered as a quote list; requires native Markdown permission, auto-falls back to plain text on failure)
await qqbot.Send.To("group", gid).MergeForward(nodes)
```

### Streaming messages (new in v5, private chat)

```python
# One-shot streaming send (input_state=10 completes directly)
await qqbot.Send.To("user", openid).Stream("Answer content")

# Multi-round appended streaming
r = await qqbot.stream_message(openid, "First part", input_state=1, msg_id=passive_msg_id)
stream_id = r["data"]["id"]
r = await qqbot.stream_message(openid, "Second part", stream_msg_id=stream_id, index=1, input_state=1)
r = await qqbot.stream_message(openid, "Last part", stream_msg_id=stream_id, index=2, input_state=10)
```

### Recalling messages

```python
# Standard Api action: auto-routes to the recall endpoint by message source (group/private/channel/DM)
await qqbot.Api.delete_message(message_id)
```

The adapter automatically registers the ownership target of sent/received messages; no manual group_id/channel_id is needed; missing context returns `retcode=10003`.

## OneBot12 standard Api actions (new in v5)

```python
# Bot info
result = await qqbot.Api.get_self_info()

# Group management
result = await qqbot.Api.get_group_info(group_openid)          # {group_id, group_name}
result = await qqbot.Api.get_group_member_list(group_openid)   # auto pagination aggregation
result = await qqbot.Api.get_group_member_info(group_openid, member_openid)

# Guild
result = await qqbot.Api.get_guild_list()
result = await qqbot.Api.get_guild_info(guild_id)
result = await qqbot.Api.get_guild_member_list(guild_id)
result = await qqbot.Api.get_channel_list(guild_id)
result = await qqbot.Api.get_channel_info(guild_id, channel_id)
await qqbot.Api.set_channel_name(guild_id, channel_id, "New name")
await qqbot.Api.leave_channel(guild_id, channel_id)            # delete sub-channel

# Meta actions
result = await qqbot.Api.get_status()   # {"good": bool, "bots": [...]}
result = await qqbot.Api.get_version()  # {"impl": "ErisPulse-QQBotAdapter", "onebot_version": "12"}

# Multi-account
result = await qqbot.Api.Using("account2").get_self_info()
```

Supported standard actions: `get_self_info` / `get_user_info` / `get_group_info` / `get_group_member_info` / `get_group_member_list` / `get_guild_info` / `get_guild_list` / `get_guild_member_info` / `get_guild_member_list` / `get_channel_info` / `get_channel_list` / `set_channel_name` / `leave_channel` / `delete_message` / `get_status` / `get_version` / `get_supported_actions` / `upload_file` / `upload_file_fragmented` (including stage methods). Unsupported actions return `retcode=10002` (e.g. `get_friend_list`, which has no corresponding QQ official endpoint).

### Standard file actions

- `upload_file`: uploads rich media via `/v2/{users|groups}/{id}/files` (`url` / `file_data`), returning the platform `file_info` as `file_id` (with TTL, usable only for the same target). **Signature extension**: `target_type` (`user`/`group`) and `target_id` must be provided to bind the session target (the platform endpoint requires target context), deviating from the OB12 standard signature.
- `upload_file_fragmented`: three stages prepare / transfer / finish; the adapter buffers fragments locally, and finish verifies the whole-file SHA256 before the platform `upload_prepare → PUT → upload_part_finish → merge` flow. prepare also requires `target_type` / `target_id`.
- `get_file`: the QQ Open Platform provides no file download endpoint; returns `retcode=10002`.

## Request operations (Request DSL, new in v5)

The `GROUP_JOIN_REQUEST` (group join) event is converted into a one-to-one interactive `request` event supporting standardized approval:

```python
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join_request(event):
    if event.get("platform") != "qqbot":
        return
    # Auto-approve
    result = await event.approve()
    # Or reject: await event.reject(comment="does not meet criteria")
    # Or specify account: await qqbot.Request(event["request_id"]).Using("account2").accept()
```

- `request_id` = official `join_request_id`
- The adapter auto-caches the request context (group/applicant openid) and routes to `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}` on execution
- Rejection can carry `reject_reason`; an expired context returns `retcode=34001`

Platform methods can also be called directly:

```python
await qqbot.approve_group_join(group_openid, member_openid, join_request_id, approve=True)
await qqbot.approve_group_join(group_openid, member_openid, approve=False, reject_reason="reason")
```

## Platform native API method families

The adapter exposes the full QQ official API (the first parameter is usually the target ID; `account_id` optionally specifies the account):

### Bot / interaction
`get_me()`, `reply_interaction(interaction_id, code=0)`

### Guild
`get_guilds()`, `get_guild(guild_id)`, `mute_guild_all(guild_id, mute_seconds)`, 
`get_guild_roles` / `create_guild_role` / `update_guild_role` / `delete_guild_role`, 
`get_guild_api_permission`, `demand_guild_api_permission(guild_id, channel_id, path, method, desc)`

### Channel
`get_channels`, `get_channel`, `create_channel(guild_id, name, type=0, ...)`, `update_channel(channel_id, name=..., ...)`, `delete_channel`, 
`get_channel_pins`, `pin_message`, `unpin_message`

### Guild members
`get_guild_members`, `get_guild_member`, `mute_guild_members` (batch / whole guild), `mute_guild_member`, 
`add_guild_member_role` / `remove_guild_member_role`, `kick_guild_member`

### Permissions / announcements / reactions
`get_channel_role_permissions`, `update_channel_role_permissions`, `get_channel_member_permissions` (extension action `qqbot.get_channel_member_permissions`), `update_channel_member_permissions`, `create_announce` (offline, kept for compatibility),
`add_reaction`, `delete_reaction`, `get_reaction_users`

### Schedules / threads / audio
`get_schedules`, `get_schedule`, `create_schedule`, `update_schedule`, `delete_schedule`, 
`get_threads`, `get_thread`, `publish_thread(channel_id, title, content, format=3)`, `delete_thread`, 
`control_audio(channel_id, audio_url, text, status)`, `mic_online`, `mic_offline`

### Group management (v2, **some endpoints open only to whitelisted bots**)
```python
await qqbot.get_group_info_raw(group_openid)          # Group info
await qqbot.get_group_bot_state(group_openid)         # Bot state in group (incl. admin_permissions)
await qqbot.get_group_announces(group_openid)         # Group announcements (cursor paginated, incl. join notice)
await qqbot.get_group_members(group_openid)           # Member list (with next_cursor)
await qqbot.get_group_member(group_openid, member_openid)
await qqbot.batch_remove_group_members(group_openid, [member_openid], add_to_blacklist=False)
await qqbot.get_group_member_blacklist(group_openid)
await qqbot.update_group_member_blacklist(group_openid, "add", [member_openid])
await qqbot.get_group_join_requests(group_openid)     # Group join request list
await qqbot.approve_group_join(...)                   # Approve join
await qqbot.get_group_restrict_setting(group_openid)  # Mute settings
await qqbot.set_group_restrict(group_openid, [{"op": "add", "member_openid": "...", "mute_expire_at": 123}])
# Join approval strategies
await qqbot.get_join_approval_strategies()
await qqbot.create_join_approval_strategy(strategy_dict)
await qqbot.update_join_approval_strategy(strategy_id, **fields)
await qqbot.delete_join_approval_strategy(strategy_id)
await qqbot.execute_join_approval_strategy(strategy_id)
await qqbot.update_join_approval_strategy_whitelist(strategy_id, "add", [user_ids])
```

### Custom menu / command panel (new in v5)
```python
# Global custom menu (C2C only; sub-menu up to 5 items, no nesting)
menu_items = [
    {"type": "send_message", "content": {"label": "Help", "content": "/help"}},
    {"type": "link", "content": {"label": "Website", "content": "https://example.com"}},
]
await qqbot.update_custom_menu(menu_items)
result = await qqbot.get_custom_menu()

# Command panel (scope: c2c/group/channel/dm; up to 20 per bot)
await qqbot.create_command_panel("c2c", [
    {"type": "command", "content": {"label": "Check weather", "content": "/weather"}},
    {"type": "link", "content": {"label": "More", "content": "https://example.com"}},
], remark="Panel remark", target_type="all")
await qqbot.get_command_panels("c2c")
await qqbot.get_command_panel(panel_id)
await qqbot.update_command_panel(panel_id, items)
await qqbot.delete_command_panel(panel_id)
await qqbot.update_command_panel_targets(panel_id, "add", user_openids=[...])
```

## WebSocket connection

### Connection flow

1. Obtain access_token with appId + clientSecret (`POST https://bots.qq.com/app/getAppAccessToken`)
2. Dynamically obtain the gateway address via `GET /gateway/bot` (used directly when `gateway_url` is configured)
3. Receive OP_HELLO (op=10) and obtain the heartbeat interval
4. Send OP_IDENTIFY (op=2) to authenticate (intents supports bitwise combination)
5. Receive READY, obtain session_id and bot_id, emit the connect meta event
6. Heartbeat loop (op=1) and event dispatch (op=0)

### Reconnection

- Up to 50 reconnects, exponential backoff `min(5 * 2^n, 300)` seconds
- OP_RECONNECT (op=7) resumes the session (Resume); OP_INVALID_SESSION (op=9) re-Identifies
- The reconnect counter resets automatically when send/receive is normal

### Token management

- access_token is valid for 7200 seconds, **auto-refreshed 45 seconds early** (lazy check on request)
- Refresh failures auto-retry 3 times (increasing delay)
- Request headers: `Authorization: QQBot {token}` + **`X-Union-Appid: {appid}`** (new in v5)

## Webhook access (new in v5)

Set the account `mode` to `webhook` to receive events via HTTP callback:

```toml
[QQBot_Adapter.accounts.mybot]
appid = "..."
secret = "..."
mode = "webhook"
webhook_path = "/webhook"    # Multiple webhook accounts auto-append the account name to avoid conflicts
```

- The adapter registers HTTP routes via the ErisPulse router; the startup log prints the full callback URL
- **Ed25519 verification**: seed = secret cyclically padded to 32 bytes; verifies the `X-Signature-Ed25519` signature over `X-Signature-Timestamp + body`
- Automatically handles the op=13 signature verification handshake (callback URL config validation) and op=0 event dispatch
- Depends on the `cryptography` library (installed with the adapter)

## Event subscription and the openid system

1. QQBot uses the openid system rather than QQ numbers; user/group identifiers are openid strings
2. Group messages are received by default only when a user @s the bot (`GROUP_AT_MESSAGE_CREATE`)
3. **Receive all group messages**: enable the corresponding permission in the [QQ Open Platform](https://q.qq.com/) bot console (no API to set it); once enabled, non-@ group messages are pushed as `GROUP_MESSAGE_CREATE`, fully supported by the adapter (marked `qqbot_is_at_message=false`; if the message contains an @bot marker it is automatically recognized as an @ message)
4. **@ detection**: QQ's "being @ed" is carried by the event name, and the group @ marker is `<@{group-space openid}>` (a different id system from the READY bot_id). The adapter parses both marker styles and injects/normalizes the bot mention segment so `on_at_message()`/`is_at_message()` work; it also learns the bot's openid per group so @ messages within `GROUP_MESSAGE_CREATE` in receive-all mode are recognized (the original openid is kept in the mention segment `data.qqbot_openid`)
5. Passive reply: group/private messages must carry `msg_id` or `event_id`; the adapter caches and attaches them automatically
6. `event_id` cannot be mixed with rich media (official limitation); the adapter downgrades automatically
7. Sending may trigger audit; results are notified via `qqbot_audit_pass` / `qqbot_audit_reject` events
8. Call `shutdown()` on exit to release resources

## Usage examples

### Handling group messages (@ detection)

```python
from ErisPulse.Core.Event import message

@message.on_at_message()
async def handle_at(event):
    if event.get("platform") != "qqbot":
        return
    text = event.get_text()
    if text == "check-in":
        await event.reply("Checked in")
```

### Handling button interactions

```python
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_interaction(event):
    if event.get("detail_type") != "qqbot_interaction":
        return
    button_id = event.get("qqbot_button_id")
    await qqbot.reply_interaction(event.get("qqbot_interaction_id"), code=0)
    if button_id == "confirm":
        await qqbot.Send.To("group", event.get("group_id")).Text("Confirmed")
```

### Multi-account startup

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

The two accounts start in parallel: bot_a uses WebSocket, bot_b uses Webhook, without affecting each other.
