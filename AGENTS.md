# ErisPulse-QQBotAdapter 适配器开发事项

你必须遵守以下规则：

## 协议与兼容
- 1. 事件/动作/消息段遵循 OneBot12 基线；ErisPulse 共享扩展与平台扩展分层标注，规范见 SDK `docs/zh-CN/standards/`（standardization-guide / event-conversion / api-action-spec）
- 2. 入口点 `erispulse.adapter`：`qqbot = QQBotAdapter:QQBotAdapter`；call_api 为路由表实现，未实现标准动作返回 10002，平台真实失败透传原始错误码
- 3. 文件动作走官方接口：upload_file 富媒体 prepare/PUT/finish/merge 分块流程；file_id 为平台 file_info（带 TTL，仅同一目标富媒体发送可用）；QQ 开放平台无下载接口，get_file 显式 10002
- 4. guild_id 独立字段、group_id 别名保留；detail_type/group_id 等既有字段语义变更须走配置开关+迁移说明
- 5. 平台扩展字段随适配器版本发布定义（名称、类型、语义、必填条件、不支持行为），不得让消费者读源码猜测
- 6. 兼容优先：旧方法签名、旧账户参数（account_id/_account_id 双兼容）、失败响应透传不得破坏
- 7. 框架为软依赖：不声明 ErisPulse 硬依赖，运行时版本检测；新代码尽量兼容旧 ErisPulse（用到新 API 时注明最低版本）

## 代码与测试
- 8. 公共方法完整 docstring（:param/:return/:raises）与类型标注；注释只写客观事实，不写设计缘由与历史叙事
- 9. 修 bug 先有红测试；测试离线运行，禁止真实网络请求与读取用户 config；异常路径与正常路径同等对待
- 10. WS 心跳 op11-ACK 半开检测与重连退避参数集中定义，不散落硬编码；token 不落日志

## 文档与发布
- 11. 用户可感知变更更新 CHANGELOG.md 当前条目（净差异，不记过程）；platform-features.md 与实现同步
- 12. 版本号三处一致：pyproject.toml、包内 __version__、CHANGELOG；发布走 GitHub Release 触发 python-publish.yml（PyPI trusted publishing）

## 提交信息
- 13. 一行主题：Conventional Commits 类型前缀 + 中文概述；禁括号副标题、禁过程状态注记；细节归 CHANGELOG；不读改自动生成文档