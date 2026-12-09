# 更新日志

所有版本更新遵循 [语义化版本控制](https://semver.org/lang/zh-CN/) 规范。

> **如何阅读本日志**
> 每个版本分为 "新增"/"变更"/"修复"/"移除"/"废弃" 等部分。建议开发者在升级前先阅读对应版本的 Breaking Change 和修复内容。

---

## [5.3.4] - 2026/12/09

### 修复

- 频道消息事件（`AT_MESSAGE_CREATE` / `MESSAGE_CREATE`，`detail_type=channel`）新增独立 `guild_id` 字段，取值来源与 `group_id` 相同；`group_id` 保留为 `guild_id` 别名，`detail_type` 取值不变，既有下游零影响。