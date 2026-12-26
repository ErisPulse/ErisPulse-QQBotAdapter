# 更新日志

所有版本更新遵循 [语义化版本控制](https://semver.org/lang/zh-CN/) 规范。

> **如何阅读本日志**
> 每个版本分为 "新增"/"变更"/"修复"/"移除"/"废弃" 等部分。建议开发者在升级前先阅读对应版本的 Breaking Change 和修复内容。

---

## [5.5.1] - 2026-12-26

### 修复

- 群聊 `@成员`（`At()` / `mention` 段 / `event.reply(..., at_sender=True)`）此前作为纯文本（`msg_type=0`）发送，`<qqbot-at-user>` 标签在 QQ 客户端原样显示且不提醒；QQ 官方仅在 markdown 消息中渲染群聊 `@成员`，现含 `mention` 段的群文本消息自动改发 markdown 消息（`msg_type=2`，正文写入 `markdown.content` 并按 Markdown 语法渲染）。
- 群聊 `At()` 与原生 `Markdown()` 同用时 `@` 标签被丢弃，现并入 `markdown.content` 开头（模板 Markdown 无法注入 `@`）。

### 变更

- 群聊 `At()` 与富媒体段（image/voice/video/file，`msg_type=7`）同发时 `@` 标签无法渲染：此前原样写入 `content` 显示为文本，现移除标签并打印 warning。
- platform-features 与各语言 README 同步群聊 `@成员` 的 markdown 发送说明（`AtAll()` 与频道/单聊的 `mention` 段行为不变）。

## [5.5.0] - 2026-12-21

### 新增

- 自动建议：单聊文本/Markdown 与流式消息支持 `suggest_prompt`（`Send.Suggest()`、`Markdown(..., suggest_prompt=...)`、`Stream(..., suggest_prompt=...)`、`stream_message(..., suggest_prompt=...)`），本地校验最多 3 条、每条 ≤20 个汉字且不能为空。
- 群事件：新增 `GROUP_BOT_PROACTIVE_MSG_CHANGE`、`GROUP_BOT_RECV_SCOPE_CHANGE`、`GROUP_BOT_PERMISSION_CHANGE`、`GROUP_MEMBER_ROLE_CHANGE` 转换（notice；detail_type 为 `qqbot_group_proactive_msg_change` / `qqbot_group_recv_scope_change` / `qqbot_group_bot_permission_change` / `qqbot_group_member_role_change`）。
- 群公告：新增 `get_group_announces(group_openid, cursor="", limit=10)`（GET `/v2/groups/{group_openid}/announces`，游标分页，含公告与入群须知）。
- 群字段：`Api.get_group_info` 补充 `qqbot_owner_openid` / `qqbot_owner_union_openid`；`get_group_bot_state` 透传 `admin_permissions`。
- 平台错误：`_normalize_api_result` 兼容 `err_code` 字段（旧 `code` 保持兼容）；新增错误处理与重试策略——仅 `50000000~59999999` 服务端错误与 `40011027`（刷新凭证后）自动重试，指数退避+抖动+次数上限（`API_RETRY_TIMES=2`），重试复用同一请求体，其余错误不重试。

### 变更

- `GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` 已被平台下线并合并至 `GROUP_BOT_RECV_SCOPE_CHANGE`，旧映射保留兼容；发送群消息 `event_id` 可回复事件集合同步调整为 `GROUP_BOT_RECV_SCOPE_CHANGE`。
- `_refresh_token` 重试改为指数退避+抖动（`TOKEN_RETRY_BASE_DELAY` / `TOKEN_RETRY_MAX_DELAY`），末次失败不再等待。
- platform-features 与各语言 README 同步新事件、群公告、重试策略、群消息私聊回复/撤回错误码透传说明与下线标注。

### 废弃

- `create_announce`（频道公告创建）接口已被平台下线：保留方法签名并打印 warning，调用预计由平台返回错误。

### 修复

- 仅含 `err_code` 的失败响应（HTTP 200）此前被误判为成功，现正确归一化为 `retcode=34100` 并保留原始响应在 `qqbot_raw`。

## [5.4.1] - 2026-12-15

### 修复

- 心跳改为在 READY / RESUMED 后启动：此前在 Identify/Resume 发出后立即发送首个心跳，网关尚未鉴权完成不回复 op11 ACK，导致每个心跳周期（约 41s）误判半开、反复重连；`_close_ws` 同步清理 ACK 挂起标记。

## [5.4.0] - 2026-12-14

### 新增

- 事件字段：群/C2C 消息补充 `member_nickname`、`avatar`、`union_openid`、`union_group_openid`、`member_role`（角色映射为 OneBot12 `role`）；群@ `mentions` 补充群昵称/角色/范围。
- 结构化卡片与引用消息接收：`ark_data` → `qqbot_ark` 段（新增 `ark_type=picture`），`msg_elements` → `qqbot_quote` 段。
- 图文卡片发送：新增 `Send.Card(title, description, url, pic_url)`（`msg_type=8`，本地校验 1-50/1-200/https≤1024）。
- 用户信息：新增标准 `get_user_info(user_id)`（GET /v2/users/{openid}/info）与 `Api` 归一化字段。
- 素材管理：`Api.media_prepare/complete/list/delete` 与 `Api.upload_markdown_image()`（生成 `qqbot-media://` Markdown 引用）。
- 分享链接：`Api.generate_url_link(callback_data)`。
- 发送参数：Markdown `force_verify_image_resource`；单聊互动召回 `Send.Wakeup()`（`is_wakeup`，与 msg_id/event_id 互斥）。

### 变更

- `get_group_info` 补充 `qqbot_union_group_openid`。

### 修复

- 群/C2C 消息 `user_nickname` 不再恒为空，优先使用群昵称/用户名；群消息补齐标准 `role`。

## [5.3.12] - 2026-12-14

### 修复

- `_fetch_self_info` 获取机器人信息后调用核心 `update_bot_id()`：写入 bot_id → 账户运行期注册表并持久化账户配置，修复 `Using(<bot_id>)` 无法解析账户、回退首个启用账户的问题（#2）；旧核心无该 API 时回退同步账户快照。

## [5.3.11] - 2026-12-13

### 变更

- 错误码归一化改为类属性声明（`ERROR_CODE_NORMALIZATION = {49001: 34100}`）：契约套件可审计该映射，归一化行为不变。

## [5.3.10] - 2026-12-13

### 文档

- platform-features.md 明确错误码归一化语义（平台扩展）：官方未公开语义的错误码（如 `49001`）有意归一化为 `retcode=34100`，原始 `code`/`message` 保留在 `qqbot_raw`，不做本地语义映射；提示码 `304023`/`304024` 按成功响应处理。新增测试锁定该映射行为。

## [5.3.9] - 2026-12-11

### 新增

- 声明 `min_sdk_version = "2.7.1"`：ErisPulse 低于该版本时加载期报错并跳过本适配器。

## [5.3.8] - 2026/12/11

### 修复

- 清除静默吞异常：连接/监听/清理/配置解析等异常路径按重试、软降级、清理留痕分级记录日志（带账户上下文，不打印原始帧与请求体），非 JSON 网关帧与 Webhook 坏请求体记 warning 后跳过/返回失败响应。

## [5.3.7] - 2026/12/11

### 修复

- WebSocket 心跳校验 op11 ACK：发出心跳后一个间隔内未收到 ACK 判定半开连接并关闭触发重连；重连退避与默认心跳间隔参数集中为类常量（行为不变）。

## [5.3.6] - 2026/12/11

### 新增

- 标准 `upload_file` 经富媒体接口上传并返回平台 `file_info` 作为 `file_id`（需 `target_type`/`target_id` 绑定目标）；分片上传按 prepare/transfer/finish 缓冲后走平台分片合并流程。

## [5.3.5] - 2026/12/09

### 修复

- 频道/服务器类通知事件（频道增删改、成员变动、音视频、消息审核/撤回/表情回应、论坛等）新增独立 `guild_id` 字段，与 `group_id` 同值；`group_id` 别名与既有字段语义不变，私聊通知不产生该字段。

## [5.3.4] - 2026/12/09

### 修复

- 频道消息事件（`AT_MESSAGE_CREATE` / `MESSAGE_CREATE`，`detail_type=channel`）新增独立 `guild_id` 字段，取值来源与 `group_id` 相同；`group_id` 保留为 `guild_id` 别名，`detail_type` 取值不变，既有下游零影响。