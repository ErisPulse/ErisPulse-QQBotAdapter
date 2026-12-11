# 更新日志

所有版本更新遵循 [语义化版本控制](https://semver.org/lang/zh-CN/) 规范。

> **如何阅读本日志**
> 每个版本分为 "新增"/"变更"/"修复"/"移除"/"废弃" 等部分。建议开发者在升级前先阅读对应版本的 Breaking Change 和修复内容。

---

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