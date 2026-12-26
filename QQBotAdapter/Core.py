import asyncio
import base64
import hashlib
import json
import os
import random
import re
import time as _time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ErisPulse import sdk
from ErisPulse.Core import client
from .QrConnect import QrConnectSession, BindStatus
from ErisPulse.Core.Bases import BaseConfig, BotAccountConfig
from ErisPulse.Core.Bases.errors import (
    ClientConnectionError,
    ClientError,
    ClientTimeoutError,
)

from .Converter import QQBotConverter
from .WebSocket import QQBotWebSocket


def _forward_node_text(node: Dict) -> str:
    """提取合并转发节点 content 中全部 text 段文本（段间直接连接）"""
    data = node.get("data") or {}
    return "".join(
        str(seg.get("data", {}).get("text") or "")
        for seg in (data.get("content") or [])
        if isinstance(seg, dict) and seg.get("type") == "text"
    )


def _forward_nodes_plain(nodes, separator: str = "\n") -> str:
    """合并转发节点降级纯文本：每条「昵称: 正文」"""
    lines = []
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if nickname and text:
            lines.append(f"{nickname}: {text}")
        elif text:
            lines.append(text)
    return separator.join(lines)


# QQ 官方 md 无折叠语法，用引用块呈现；全角替换避免用户内容破坏 md 排版
_QQ_MD_UNSAFE = str.maketrans(
    {"*": "＊", "_": "＿", "~": "～", "`": "｀", ">": "＞", "\\": "＼", "[": "［", "]": "］"}
)


def _qq_md_safe(text: str) -> str:
    return text.translate(_QQ_MD_UNSAFE)


def _qq_forward_quote_block(nickname: str, text: str) -> str:
    lines = []
    if nickname:
        lines.append(f"> **{_qq_md_safe(nickname)}**")
    for ln in _qq_md_safe(text).split("\n"):
        lines.append("> " + ln if ln else ">")
    return "\n".join(lines)


def _build_forward_qqbot_markdown(
    nodes, title: str = "合并聊天记录", limit: int = 4000
) -> str:
    """渲染合并转发为 QQ 官方 Markdown 引用列表（单条建议 ≤4000 字符）"""
    entries = []
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if text:
            entries.append((nickname, text))
    if not entries:
        return ""
    note = "> …（超出部分已截断）"
    result = f"**{_qq_md_safe(title)}**"
    for nickname, text in entries:
        block = _qq_forward_quote_block(nickname, text)
        if len(result) + 2 + len(block) + 2 + len(note) <= limit:
            result = f"{result}\n\n{block}"
            continue
        # 本块放不下：截断正文后收尾
        keep = len(text)
        block = ""
        while keep > 0:
            candidate = _qq_forward_quote_block(nickname, text[:keep])
            if len(result) + 2 + len(candidate) + 2 + len(note) <= limit:
                block = candidate
                break
            keep = keep * 9 // 10
        result = f"{result}\n\n{block}\n\n{note}" if block else f"{result}\n\n{note}"
        break
    return result

try:
    from ErisPulse.runtime.tasks import spawn_background
except ImportError:  # pragma: no cover
    spawn_background = None

__version__ = "5.5.1"

# 软依赖的框架最低版本（运行时检测，仅提示不强制）
MIN_FRAMEWORK_VERSION = (2, 7, 1)

DEFAULT_API_BASE_URL = "https://api.bot.qq.com"
DEFAULT_ACCESS_TOKEN_URL = "https://bots.qq.com/app/getAppAccessToken"
FALLBACK_GATEWAY_URL = "wss://api.sgroup.qq.com/websocket/"
TOKEN_REFRESH_BUFFER = 45  # 提前45秒刷新 token
TOKEN_RETRY_TIMES = 3
TOKEN_RETRY_BASE_DELAY = 0.5  # 获取 token 失败重试的指数退避基数（秒）
TOKEN_RETRY_MAX_DELAY = 4.0

# 官方错误处理与重试策略（API 调用指南 20261218）：仅以下错误可重试
API_RETRY_TIMES = 2  # 可重试错误的最大重试次数（不含首次请求）
API_RETRY_BASE_DELAY = 1.0  # 指数退避基数（秒）
API_RETRY_MAX_DELAY = 8.0
API_RETRY_JITTER = 0.5  # 随机抖动上限（秒）
TOKEN_INVALID_ERR_CODE = 40011027  # AccessToken 无效或过期，刷新凭证后重试
API_RETRYABLE_ERR_RANGES = ((50000000, 59999999),)  # 服务端内部错误区间

SUGGEST_PROMPT_MAX_ITEMS = 3
SUGGEST_PROMPT_MAX_CHARS = 20

CHUNK_THRESHOLD = 5 * 1024 * 1024  # 超过5MB走分片上传
REGISTRY_MAX = 512
REQUEST_CTX_TTL = 3600  # 请求上下文留存秒数，过期视同未留存

INTENT_BITS = {
    "GUILDS": 0,
    "GUILD_MEMBERS": 1,
    "GUILD_MESSAGES": 9,
    "GUILD_MESSAGE_REACTIONS": 10,
    "DIRECT_MESSAGE": 12,
    "GROUP_MEMBER": 24,
    "GROUP_AND_C2C_EVENT": 25,
    "INTERACTION": 26,
    "MESSAGE_AUDIT": 27,
    "FORUMS_EVENT": 28,
    "AUDIO_ACTION": 29,
    "PUBLIC_GUILD_MESSAGES": 30,
}

# 默认最小权限：GUILDS(0) 所有机器人可用 + GROUP_AND_C2C_EVENT(25) 群/单聊核心事件
# 订阅未开通权限的 intent 会导致网关返回 op 9（Invalid Session）并无限重连
# （WebSocket.MINIMAL_INTENTS_VALUE 为对应掩码，op 9 自动降级用）
DEFAULT_INTENTS = "[0, 25]"

DEFAULT_FILE_NAMES = {1: "image.png", 2: "video.mp4", 3: "audio.silk", 4: "file.bin"}

_EXTENSION_FILE_TYPES = {
    ".png": 1, ".jpg": 1, ".jpeg": 1, ".gif": 1, ".webp": 1, ".bmp": 1,
    ".mp4": 2, ".mov": 2, ".avi": 2, ".mkv": 2, ".flv": 2,
    ".silk": 3, ".mp3": 3, ".wav": 3, ".ogg": 3, ".m4a": 3, ".amr": 3, ".aac": 3,
}

SEGMENT_FILE_TYPES = {
    "image": 1,
    "video": 2,
    "voice": 3,
    "audio": 3,
    "file": 4,
}


def _normalize_qqbot_keyboard(keyboard):
    """
    键盘结构归一化：通用标准 rows 结构 → QQBot 原生键盘

    - 通用标准结构（list of list of {label,type,data}）→ {"content": {"rows": [...]}}
      type: callback→2（点击回传）/ link→0（跳转链接）
    - 原生结构（dict，如 {"id":..} 或 {"content":{..}}）原样透传（向后兼容）
    """
    if not isinstance(keyboard, list):
        return keyboard
    try:
        rows = [
            [
                {
                    "label": b.get("label", ""),
                    "type": 2 if b.get("type") == "callback" else 0,
                    "data": b.get("data", ""),
                }
                for b in row
            ]
            for row in keyboard
        ]
        return {"content": {"rows": rows}}
    except (TypeError, AttributeError):
        return keyboard


def _normalize_suggest_prompt(value: Any) -> Tuple[Optional[List[Dict[str, str]]], Optional[str]]:
    """校验并归一化自动建议（suggest_prompt）

    :param value: 建议列表，元素为字符串或 {"text": "..."}
    :return: (归一化为 [{"text": ...}] 的列表, 错误信息)；无输入时返回 (None, None)
    """
    if value is None:
        return None, None
    if isinstance(value, (str, dict)) or not isinstance(value, (list, tuple)):
        return None, "suggest_prompt 需为列表（每项为字符串或 {\"text\": ...}）"
    if len(value) > SUGGEST_PROMPT_MAX_ITEMS:
        return None, f"suggest_prompt 最多 {SUGGEST_PROMPT_MAX_ITEMS} 条"
    if not value:
        return None, "suggest_prompt 不能为空列表"
    items: List[Dict[str, str]] = []
    for item in value:
        text = item.get("text") if isinstance(item, dict) else item
        if not isinstance(text, str) or not text.strip():
            return None, "suggest_prompt 每条建议不能为空"
        text = text.strip()
        if len(text) > SUGGEST_PROMPT_MAX_CHARS:
            return None, f"suggest_prompt 每条建议最多 {SUGGEST_PROMPT_MAX_CHARS} 个汉字"
        items.append({"text": text})
    return items, None


@dataclass
class QQBotConfig(BotAccountConfig):
    """QQBot 账户配置"""

    appid: str = field(
        default="",
        metadata={
            "description": "QQ机器人应用ID（QQ开放平台获取）",
            "required": True,
            "ui": {"widget": "text", "group": "basic", "order": 1},
        },
    )
    secret: str = field(
        default="",
        metadata={
            "description": "QQ机器人客户端密钥（QQ开放平台获取）",
            "required": True,
            "secret": True,
            "ui": {"widget": "password", "group": "basic", "order": 2},
        },
    )
    mode: str = field(
        default="websocket",
        metadata={
            "description": "事件接收方式：websocket=长连接，webhook=HTTP回调",
            "ui": {
                "widget": "select",
                "group": "connection",
                "order": 3,
                "options": [
                    {"label": "WebSocket 长连接", "value": "websocket"},
                    {"label": "Webhook 回调", "value": "webhook"},
                ],
            },
        },
    )
    webhook_path: str = field(
        default="/webhook",
        metadata={
            "description": "Webhook 模式的回调路径（mode=webhook 时生效）",
            "ui": {
                "widget": "text",
                "group": "connection",
                "order": 7,
                # 满血组件绑定：仅 webhook 模式显示（旧面板未透传时忽略，始终显示）
                "show_if": {"field": "mode", "op": "eq", "value": "webhook"},
            },
        },
    )
    bot_id: str = field(
        default="",
        metadata={
            "description": "机器人ID（留空时连接后自动获取，也可手动填写用于 Using() 定位账户）",
            "ui": {"widget": "text", "group": "basic", "order": 8},
        },
    )


INTENT_OPTIONS = [
    {"label": "0 频道基础（通用）", "value": 0},
    {"label": "1 频道成员（私域）", "value": 1},
    {"label": "9 频道消息（私域）", "value": 9},
    {"label": "10 频道消息表态", "value": 10},
    {"label": "12 频道私信（需申请）", "value": 12},
    {"label": "24 群成员事件", "value": 24},
    {"label": "25 群聊/单聊（需开通）", "value": 25},
    {"label": "26 互动事件（需开通）", "value": 26},
    {"label": "27 消息审核（私域）", "value": 27},
    {"label": "28 论坛事件（私域）", "value": 28},
    {"label": "29 音频事件", "value": 29},
    {"label": "30 公域频道消息", "value": 30},
]


@dataclass
class QQBotAdapterConfig(BaseConfig):
    """QQBot 适配器全局配置"""

    intents: str = field(
        default=DEFAULT_INTENTS,
        metadata={
            "description": (
                "订阅的事件 intents（JSON数组）。注意：订阅未开通权限的 intent 会被网关拒绝"
                "（op 9 会话无效），请只勾选 QQ 开放平台「能力管理」中已开通的权限。"
                "默认最小权限 [0, 25]：频道基础 + 群聊/单聊消息。"
                "也支持事件名（如 \"GROUP_AND_C2C_EVENT\"）。"
            ),
            "ui": {
                "widget": "multiselect",
                "group": "connection",
                "order": 1,
                "options": INTENT_OPTIONS,
            },
        },
    )


class _AccountRuntime:
    """单个账户的运行时状态（token / 连接 / 机器人信息）"""

    __slots__ = (
        "name",
        "config",
        "token",
        "token_expires",
        "bot_id",
        "user_name",
        "ws",
        "webhook",
    )

    def __init__(self, name: str, config: QQBotConfig):
        self.name = name
        self.config = config
        self.token: str = ""
        self.token_expires: float = 0.0
        self.bot_id: str = ""
        self.user_name: str = ""
        self.ws: Optional[QQBotWebSocket] = None
        self.webhook: Any = None

    @property
    def online(self) -> bool:
        if self.ws is not None:
            return self.ws.connected
        if self.webhook is not None:
            return self.webhook.registered
        return False


class QQBotAdapter(sdk.BaseAdapter):
    """
    QQ官方机器人适配器（v5）

    - 对齐官方 API：api.bot.qq.com + X-Union-Appid
    - 多账户并行（WebSocket / Webhook 混合模式）
    - OneBot12 标准 Api DSL（信息查询 / 撤回 / 元动作）
    - Request DSL（GROUP_JOIN_REQUEST 入群申请审批）
    - 平台原生API方法族（群管理 / 菜单面板 / 流式消息 / 分片上传 / 频道全功能等）
    """

    min_sdk_version = "2.7.1"

    _platform = "qqbot"
    AccountConfigClass = QQBotConfig
    ConfigClass = QQBotAdapterConfig

    # 未知平台错误码归一化映射（契约可审计）；原始 code 保留在 qqbot_raw
    ERROR_CODE_NORMALIZATION: Dict[int, int] = {49001: 34100}

    # ==================== OneBot12 标准动作 → 平台端点路由表 ====================

    _OB12_ROUTES: Dict[str, Tuple[str, str]] = {
        "get_self_info": ("GET", "/users/@me"),
        "get_user_info": ("GET", "/v2/users/{user_id}/info"),
        "get_group_info": ("GET", "/v2/groups/{group_id}/info"),
        "get_group_member_info": ("GET", "/v2/groups/{group_id}/members/{user_id}"),
        "get_group_member_list": ("GET", "/v2/groups/{group_id}/members"),
        "get_guild_info": ("GET", "/guilds/{guild_id}"),
        "get_guild_list": ("GET", "/users/@me/guilds"),
        "get_guild_member_info": ("GET", "/guilds/{guild_id}/members/{user_id}"),
        "get_guild_member_list": ("GET", "/guilds/{guild_id}/members"),
        "get_channel_info": ("GET", "/channels/{channel_id}"),
        "get_channel_list": ("GET", "/guilds/{guild_id}/channels"),
        "set_channel_name": ("PATCH", "/channels/{channel_id}"),
        "leave_channel": ("DELETE", "/channels/{channel_id}"),
        "qqbot.get_channel_member_permissions": ("GET", "/channels/{channel_id}/members/{user_id}/permissions"),
    }

    # ==================== Send DSL ====================

    class Send(sdk.BaseAdapter.Send):

        def __init__(self, adapter, target_type=None, target_id=None, account_id=None, rules=None):
            super().__init__(adapter, target_type, target_id, account_id, rules)
            self._keyboard = None
            self._wakeup = False
            self._suggest_prompt = None

        def Wakeup(self):
            """将下一条单聊消息标记为互动召回消息（is_wakeup，与 msg_id/event_id 互斥）"""
            self._wakeup = True
            return self

        def Suggest(self, prompts):
            """为下一条消息附加自动建议（仅单聊文本/Markdown 与流式消息）

            :param prompts: 建议列表，元素为字符串或 {"text": "..."}；最多 3 条、每条 ≤20 个汉字
            :return: Send 实例，支持链式调用

            :example:
            >>> await qqbot.Send.To("user", uid).Suggest(["今天天气", "讲个笑话"]).Text("你好")
            """
            self._suggest_prompt = prompts
            return self

        def Keyboard(self, keyboard):
            """
            附加键盘按钮（自动将消息置为 markdown 类型并附带 bot_appid）

            :param keyboard: 兼容三种输入：
                - 通用标准结构：[[{"label": "..", "type": "callback|link", "data": ".."}]]
                - 原生内联键盘：{"content": {"rows": [[{...}]]}}
                - 原生模板键盘：{"id": "..."}
            :return: Send 实例，支持链式调用

            :example:
            >>> rows = [[{"label": "确认", "type": "callback", "data": "ok"}]]
            >>> await qqbot.Send.To("group", group_openid).Keyboard(rows).Text("请选择")
            """
            self._keyboard = self._normalize_keyboard(keyboard)
            return self

        @staticmethod
        def _normalize_keyboard(keyboard):
            """通用 rows 结构 → QQBot 原生键盘；原生结构原样透传（向后兼容）"""
            return _normalize_qqbot_keyboard(keyboard)

        def Markdown(
            self,
            content: Optional[str] = None,
            *,
            template_id: Optional[int] = None,
            custom_template_id: Optional[str] = None,
            kv: Optional[list] = None,
            force_verify_image_resource: bool = False,
            suggest_prompt: Optional[list] = None,
            **kwargs,
        ):
            """
            发送 Markdown 消息（原生文本或模板）

            :param content: Markdown 原文（与模板二选一）
            :param template_id: 模板ID（数字）
            :param custom_template_id: 自定义模板ID（字符串）
            :param kv: 模板参数列表
            :param force_verify_image_resource: 校验图片转存结果；转存失败时中断发送
            :param suggest_prompt: 自动建议列表（仅单聊；最多 3 条、每条 ≤20 个汉字）
            :return: asyncio.Task

            :example:
            >>> await qqbot.Send.To("group", gid).Markdown("# 标题\\n- 列表")
            >>> await qqbot.Send.To("user", uid).Markdown(template_id=1, kv=[{"key": "title", "value": "通知"}])
            """
            data: Dict[str, Any] = {}
            if custom_template_id is not None:
                data["custom_template_id"] = custom_template_id
                data["kv"] = kv or []
            elif template_id is not None:
                data["template_id"] = template_id
                data["kv"] = kv or []
            else:
                data["content"] = content or ""
            if force_verify_image_resource:
                data["force_verify_image_resource"] = True
            if suggest_prompt is not None:
                kwargs.setdefault("suggest_prompt", suggest_prompt)
            return self.Raw_ob12([{"type": "markdown", "data": data}], **kwargs)

        def MergeForward(self, nodes, title: str = "合并聊天记录"):
            """发送合并转发消息（QQ 官方 Markdown 引用列表；官方 md 无折叠语法）

            需要原生 Markdown 权限；发送失败时调用方自动回退纯文本。

            :param nodes: go-cqhttp 扩展的 OneBot v11 合并转发节点数组（或单节点 dict）
            :param title: 标题
            :return: asyncio.Task
            """
            if isinstance(nodes, dict):
                nodes = [nodes]
            return asyncio.create_task(
                self._do_send_merge_forward(
                    [n for n in nodes if isinstance(n, dict)], title
                )
            )

        async def _do_send_merge_forward(self, nodes, title: str = "合并聊天记录"):
            content = _build_forward_qqbot_markdown(nodes, title)
            if not content:
                return self._adapter.make_error(
                    retcode=10006, message="MergeForward: 节点无有效文本内容"
                )
            try:
                ctx = self.send_context
                return await self._adapter._send_segments(
                    [{"type": "markdown", "data": {"content": content}}],
                    ctx.get("target_type"),
                    ctx.get("target_id"),
                    account_id=ctx.get("account_id"),
                    keyboard=self._keyboard,
                )
            finally:
                self._reset_modifiers()

        def Ark(self, template_id: int, kv: Optional[list] = None, **kwargs):
            """
            发送 Ark 模板消息

            :param template_id: Ark 模板ID
            :param kv: 模板键值参数
            :return: asyncio.Task

            :example:
            >>> await qqbot.Send.To("user", openid).Ark(1, [{"key": "title", "value": "标题"}])
            """
            return self.Raw_ob12(
                [{"type": "ark", "data": {"template_id": template_id, "kv": kv or []}}], **kwargs
            )

        def Embed(self, embed_data: dict, **kwargs):
            """
            发送 Embed 消息（仅频道/频道私信有效）

            :param embed_data: Embed 结构 {"title": ..., "prompt": ..., "fields": [...]}
            :return: asyncio.Task

            :example:
            >>> await qqbot.Send.To("channel", cid).Embed({"title": "标题", "content": "内容"})
            """
            return self.Raw_ob12([{"type": "embed", "data": embed_data}], **kwargs)

        def Card(self, title: str, description: str, url: str, pic_url: str, **kwargs):
            """
            发送图文卡片（msg_type=8，type=tuwen）

            :param title: 标题（1-50 字符）
            :param description: 描述（1-200 字符）
            :param url: 跳转链接（https，≤1024 字符）
            :param pic_url: 图片链接（https，≤1024 字符）
            :return: asyncio.Task

            :example:
            >>> await qqbot.Send.To("group", gid).Card("标题", "描述", "https://...", "https://...png")
            """
            return self.Raw_ob12(
                [
                    {
                        "type": "qqbot_card",
                        "data": {
                            "type": "tuwen",
                            "content": {
                                "title": title,
                                "description": description,
                                "url": url,
                                "pic_url": pic_url,
                            },
                        },
                    }
                ],
                **kwargs,
            )

        def Stream(
            self,
            content: str,
            *,
            content_type: str = "text",
            msg_id: Optional[str] = None,
            event_id: Optional[str] = None,
            stream_msg_id: Optional[str] = None,
            index: int = 0,
            input_state: int = 10,
            suggest_prompt: Optional[list] = None,
            **kwargs,
        ):
            """
            单聊流式消息（一次性发送完整内容；仅 user 目标支持）

            :param content: 文本内容
            :param content_type: "text" 或 "markdown"
            :param msg_id: 被动回复的消息ID（可选）
            :param event_id: 被动回复的事件ID（可选）
            :param stream_msg_id: 续传流ID（分片追加时传上次响应的 id）
            :param index: 分片序号（从0开始）
            :param input_state: 1=生成中 10=结束（默认一次性完成）
            :param suggest_prompt: 自动建议列表（最多 3 条、每条 ≤20 个汉字）
            :return: asyncio.Task

            :example:
            >>> await qqbot.Send.To("user", openid).Stream("回答内容")
            """
            async def _do():
                target_id = self._target_id
                account_id = self.send_context.get("account_id")
                prompts = suggest_prompt if suggest_prompt is not None else self._suggest_prompt
                self._reset_modifiers()
                return await self._adapter.stream_message(
                    target_id,
                    content,
                    content_type=content_type,
                    msg_id=msg_id,
                    event_id=event_id,
                    stream_msg_id=stream_msg_id,
                    index=index,
                    input_state=input_state,
                    suggest_prompt=prompts,
                    account_id=account_id,
                )

            return asyncio.create_task(_do())

        def _reset_modifiers(self):
            self._at_user_ids.clear()
            self._reply_message_id = None
            self._at_all = False
            self._keyboard = None
            self._wakeup = False
            self._suggest_prompt = None

        def Raw_ob12(self, message, **kwargs):
            """
            发送 OneBot12 消息段（QQ官方协议实现）

            支持段：text / mention(at) / mention_all / reply / face / image / voice / video / file / markdown / ark / embed / qqbot_card

            群聊中含 mention(at) 段的文本消息以 markdown 类型发送（平台仅 markdown 消息渲染 @成员）；
            与富媒体段（image/voice/video/file）同发时 @ 标签不生效，仅保留文字
            """
            if self._wakeup:
                kwargs.setdefault("is_wakeup", True)
            if self._suggest_prompt is not None:
                kwargs.setdefault("suggest_prompt", self._suggest_prompt)
            async def _do():
                try:
                    # node 段解析：纯 node 列表自动路由合并转发；混合列表降级为纯文本
                    # 注意：内层不能对 message 赋值（会遮蔽外层参数成局部变量，
                    # 首次引用即 UnboundLocalError），统一改用 segs 别名
                    segs = message
                    if segs and all(
                        isinstance(seg, dict) and seg.get("type") == "node"
                        for seg in segs
                    ):
                        return await self._do_send_merge_forward(segs)
                    segs = [
                        {"type": "text", "data": {"text": _forward_nodes_plain(seg)}}
                        if isinstance(seg, dict) and seg.get("type") == "node"
                        else seg
                        for seg in segs
                    ]
                    segments = self._apply_modifiers(segs)
                    ctx = self.send_context
                    return await self._adapter._send_segments(
                        segments,
                        ctx.get("target_type"),
                        ctx.get("target_id"),
                        account_id=ctx.get("account_id"),
                        keyboard=self._keyboard,
                        **kwargs,
                    )
                finally:
                    self._reset_modifiers()

            return asyncio.create_task(_do())

    # ==================== Request DSL ====================

    class Request(sdk.BaseAdapter.Request):
        """请求操作（GROUP_JOIN_REQUEST 入群申请的同意/拒绝）"""

        async def _do_accept(self, **kwargs) -> dict:
            return await self._adapter._handle_group_join_request(self._request_id, True, **kwargs)

        async def _do_reject(self, **kwargs) -> dict:
            return await self._adapter._handle_group_join_request(self._request_id, False, **kwargs)

    # ==================== Api DSL ====================

    class Api(sdk.BaseAdapter.Api):
        """OneBot12 标准 API 动作（映射到 QQ官方 API 并标准化 data 字段）"""

        @property
        def _ad(self) -> "QQBotAdapter":
            return self._adapter

        async def get_self_info(self) -> dict:
            r = await self._ad._request("GET", "/users/@me", account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            u = r.get("data") or {}
            r["data"] = {
                "user_id": str(u.get("id", "")),
                "user_name": u.get("username", ""),
                "user_displayname": u.get("nickname") or u.get("username", ""),
            }
            return r

        async def get_user_info(self, user_id: str) -> dict:
            """获取用户基本信息（GET /v2/users/{openid}/info）"""
            r = await self._ad._request(
                "GET", f"/v2/users/{user_id}/info", account_id=self._account_id
            )
            if r.get("status") != "ok":
                return r
            u = r.get("data") or {}
            r["data"] = {
                "user_id": str(user_id),
                "user_name": u.get("username", ""),
                "user_displayname": u.get("username", ""),
                "user_avatar": u.get("avatar", ""),
                "qqbot_union_openid": u.get("union_openid", ""),
                "qqbot_allow_proactive_msg": bool(u.get("allow_proactive_msg", False)),
            }
            return r

        async def generate_url_link(self, callback_data: str = "") -> dict:
            """生成机器人分享链接（POST /v2/generate_url_link）"""
            return await self._ad._request(
                "POST",
                "/v2/generate_url_link",
                json_body={"callback_data": str(callback_data or "")},
                account_id=self._account_id,
            )

        async def media_prepare(self, file_name: str, file_size: int,
                                content_type: str, md5: str, sha1: str) -> dict:
            """申请素材图片上传（POST /v2/media-images/prepare）"""
            return await self._ad._request(
                "POST",
                "/v2/media-images/prepare",
                json_body={
                    "file_name": file_name,
                    "file_size": int(file_size),
                    "content_type": content_type,
                    "md5": md5,
                    "sha1": sha1,
                },
                account_id=self._account_id,
            )

        async def media_complete(self, upload_id: str, md5: str) -> dict:
            """完成素材图片上传（POST /v2/media-images/complete）"""
            return await self._ad._request(
                "POST",
                "/v2/media-images/complete",
                json_body={"upload_id": upload_id, "md5": md5},
                account_id=self._account_id,
            )

        async def media_list(self, cursor: str = "") -> dict:
            """查询有效素材图片（GET /v2/media-images）"""
            params = {"cursor": cursor} if cursor else None
            return await self._ad._request(
                "GET", "/v2/media-images", params=params, account_id=self._account_id
            )

        async def media_delete(self, image_id: str) -> dict:
            """删除素材图片（DELETE /v2/media-images/{image_id}/delete）"""
            return await self._ad._request(
                "DELETE",
                f"/v2/media-images/{image_id}/delete",
                account_id=self._account_id,
            )

        @staticmethod
        def _guess_image_mime(data: bytes) -> str:
            if data.startswith(b"\x89PNG\r\n\x1a\n"):
                return "image/png"
            if data.startswith(b"\xff\xd8"):
                return "image/jpeg"
            if data.startswith(b"GIF8"):
                return "image/gif"
            if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
                return "image/webp"
            return ""

        async def upload_markdown_image(self, file, file_name: Optional[str] = None) -> dict:
            """上传 Markdown 素材图片，返回 qqbot-media:// 引用与预览链接"""
            ad = self._ad
            if isinstance(file, str) and file.startswith(("http://", "https://")):
                data = await ad._download_media_bytes(file)
                if not file_name:
                    file_name = file.rsplit("/", 1)[-1].split("?")[0] or "image"
            else:
                data = ad._read_media_bytes(file)
            if not data:
                return ad.make_error(retcode=10003, message="无法读取图片内容")

            content_type = self._guess_image_mime(data)
            if not content_type:
                return ad.make_error(
                    retcode=10003, message="仅支持 png/jpeg/gif/webp 图片"
                )
            if len(data) > 10 * 1024 * 1024:
                return ad.make_error(retcode=10003, message="图片超过 10MB 上限")
            name = file_name or f"image.{content_type.split('/')[-1]}"
            md5 = hashlib.md5(data).hexdigest()
            sha1 = hashlib.sha1(data).hexdigest()

            prepared = await self.media_prepare(name, len(data), content_type, md5, sha1)
            if prepared.get("status") != "ok":
                return prepared
            pdata = prepared.get("data") or {}
            upload_id = pdata.get("upload_id", "")
            presigned_url = pdata.get("presigned_url", "")
            if not upload_id or not presigned_url:
                return ad.make_error(retcode=34100, message="素材上传申请响应缺少字段", raw=prepared)

            try:
                resp = await client.put(
                    presigned_url,
                    data=data,
                    headers={"Content-Type": content_type},
                    timeout=120,
                )
            except ClientTimeoutError:
                return ad.make_error(retcode=33001, message="素材图片上传超时")
            except ClientError as e:
                return ad.make_error(retcode=33000, message=f"素材图片上传失败: {e}")
            if getattr(resp, "status", 0) >= 400:
                return ad.make_error(
                    retcode=34100, message=f"素材图片上传失败: HTTP {resp.status}"
                )

            completed = await self.media_complete(upload_id, md5)
            if completed.get("status") != "ok":
                return completed
            cdata = completed.get("data") or {}
            result = dict(cdata)
            if cdata.get("url"):
                result["markdown"] = f"![]({cdata['url']})"
            return ad.make_response(data=result, raw=completed)

        async def get_guild_info(self, guild_id: str) -> dict:
            r = await self._ad._request("GET", f"/guilds/{guild_id}", account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            g = r.get("data") or {}
            r["data"] = {"guild_id": str(g.get("id", "")), "guild_name": g.get("name", "")}
            return r

        async def get_guild_list(self) -> dict:
            r = await self._ad._request("GET", "/users/@me/guilds", params={"after": "0"}, account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            r["data"] = [
                {"guild_id": str(g.get("id", "")), "guild_name": g.get("name", "")}
                for g in (r.get("data") or [])
                if isinstance(g, dict)
            ]
            return r

        async def get_guild_member_info(self, guild_id: str, user_id: str) -> dict:
            r = await self._ad._request(
                "GET", f"/guilds/{guild_id}/members/{user_id}", account_id=self._account_id
            )
            if r.get("status") != "ok":
                return r
            m = r.get("data") or {}
            user = m.get("user", {}) or {}
            r["data"] = {
                "user_id": str(user.get("id", "")),
                "user_name": user.get("username", ""),
                "user_displayname": m.get("nick") or user.get("username", ""),
            }
            return r

        async def get_guild_member_list(self, guild_id: str) -> dict:
            members: List[dict] = []
            after = "0"
            raw = None
            for _ in range(50):
                r = await self._ad._request(
                    "GET",
                    f"/guilds/{guild_id}/members",
                    params={"after": after, "limit": "100"},
                    account_id=self._account_id,
                )
                if r.get("status") != "ok":
                    if not members:
                        return r
                    break
                raw = r
                page = r.get("data") or []
                if not isinstance(page, list) or not page:
                    break
                for m in page:
                    user = (m or {}).get("user", {}) or {}
                    members.append({
                        "user_id": str(user.get("id", "")),
                        "user_name": user.get("username", ""),
                        "user_displayname": (m or {}).get("nick") or user.get("username", ""),
                    })
                if len(page) < 100:
                    break
                after = str((page[-1] or {}).get("user", {}).get("id", ""))
                if not after or after == "0":
                    break
            if raw is None:
                return self._ad.make_response(data=members)
            raw["data"] = members
            return raw

        async def get_channel_info(self, guild_id: str, channel_id: str) -> dict:
            r = await self._ad._request("GET", f"/channels/{channel_id}", account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            c = r.get("data") or {}
            r["data"] = {"channel_id": str(c.get("id", "")), "channel_name": c.get("name", "")}
            return r

        async def get_channel_list(self, guild_id: str, *, joined_only: bool = False) -> dict:
            r = await self._ad._request("GET", f"/guilds/{guild_id}/channels", account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            r["data"] = [
                {"channel_id": str(c.get("id", "")), "channel_name": c.get("name", "")}
                for c in (r.get("data") or [])
                if isinstance(c, dict)
            ]
            return r

        async def set_channel_name(self, guild_id: str, channel_id: str, channel_name: str) -> dict:
            return await self._ad._request(
                "PATCH", f"/channels/{channel_id}", json_body={"name": channel_name}, account_id=self._account_id
            )

        async def get_group_info(self, group_id: str) -> dict:
            r = await self._ad._request("GET", f"/v2/groups/{group_id}/info", account_id=self._account_id)
            if r.get("status") != "ok":
                return r
            g = r.get("data") or {}
            r["data"] = {
                "group_id": str(g.get("group_openid", group_id)),
                "group_name": g.get("group_name", ""),
                "qqbot_union_group_openid": g.get("union_group_openid", ""),
                "qqbot_owner_openid": g.get("owner_openid", ""),
                "qqbot_owner_union_openid": g.get("owner_union_openid", ""),
            }
            return r

        async def get_group_member_info(self, group_id: str, user_id: str) -> dict:
            r = await self._ad._request(
                "GET", f"/v2/groups/{group_id}/members/{user_id}", account_id=self._account_id
            )
            if r.get("status") != "ok":
                return r
            m = r.get("data") or {}
            r["data"] = {
                "user_id": str(m.get("member_openid", user_id)),
                "user_name": m.get("nickname") or m.get("username", ""),
                "user_displayname": m.get("nickname") or m.get("username", ""),
            }
            return r

        async def get_group_member_list(self, group_id: str) -> dict:
            members: List[dict] = []
            cursor = ""
            raw = None
            for _ in range(100):
                params = {"cursor": cursor} if cursor else {}
                r = await self._ad._request(
                    "GET", f"/v2/groups/{group_id}/members", params=params or None, account_id=self._account_id
                )
                if r.get("status") != "ok":
                    if not members:
                        return r
                    break
                raw = r
                page = (r.get("data") or {})
                items = page.get("members", []) if isinstance(page, dict) else (page or [])
                for m in items or []:
                    members.append({
                        "user_id": str((m or {}).get("member_openid", "")),
                        "user_name": (m or {}).get("nickname", ""),
                        "user_displayname": (m or {}).get("nickname", ""),
                    })
                next_cursor = page.get("next_cursor", "") if isinstance(page, dict) else ""
                if not items or not next_cursor or next_cursor == cursor:
                    break
                cursor = next_cursor
            if raw is None:
                return self._ad.make_response(data=members)
            raw["data"] = members
            return raw

        async def delete_message(self, message_id: str) -> dict:
            return await self._ad._delete_message_by_id(str(message_id), account_id=self._account_id)

        async def get_status(self) -> dict:
            ad = self._ad
            bots = []
            for name, rt in ad.iter_runtimes():
                bots.append({
                    "self": {"platform": ad.platform, "user_id": rt.bot_id, "account_id": name},
                    "online": rt.online,
                })
            return ad.make_response(data={"good": any(b["online"] for b in bots), "bots": bots})

        async def get_version(self) -> dict:
            from . import __version__

            return self._ad.make_response(
                data={"impl": "ErisPulse-QQBotAdapter", "version": __version__, "onebot_version": "12"}
            )

        async def upload_file(
            self,
            *,
            type: str,
            name: str,
            url: Optional[str] = None,
            path: Optional[str] = None,
            data: Optional[bytes] = None,
            headers: Optional[dict] = None,
            sha256: Optional[str] = None,
            target_type: Optional[str] = None,
            target_id: Optional[str] = None,
        ) -> dict:
            """上传文件到 QQ 富媒体资源

            签名扩展（偏离 OB12 标准）：QQ 富媒体上传绑定会话目标，必须提供
            `target_type`（`user`/`group`）与 `target_id`；返回 `file_id` 为平台
            file_info（带 TTL），仅可用于同一目标的富媒体消息。

            :param type: 来源类型（url/path/data）
            :param name: 文件名
            :param target_type: 上传目标类型（user/group）
            :param target_id: 上传目标 ID（openid/group_openid）
            :return: 标准响应，data.file_id 为平台 file_info
            """
            params: Dict[str, Any] = {
                "type": type,
                "name": name,
                "target_type": target_type,
                "target_id": target_id,
            }
            if url is not None:
                params["url"] = url
            if path is not None:
                params["path"] = path
            if data is not None:
                params["data"] = data
            if headers is not None:
                params["headers"] = headers
            if sha256 is not None:
                params["sha256"] = sha256
            return await self._api_call("upload_file", **self._merge_context(params))

        async def upload_file_fragmented_prepare(
            self,
            name: str,
            total_size: int,
            *,
            target_type: Optional[str] = None,
            target_id: Optional[str] = None,
        ) -> dict:
            """分片上传 · 准备阶段

            签名扩展（偏离 OB12 标准）：必须提供 `target_type` 与 `target_id`。

            :param name: 文件名
            :param total_size: 完整文件大小（字节）
            :param target_type: 上传目标类型（user/group）
            :param target_id: 上传目标 ID
            :return: 标准响应，data.file_id 为分片会话 ID
            """
            params = {
                "stage": "prepare",
                "name": name,
                "total_size": int(total_size),
                "target_type": target_type,
                "target_id": target_id,
            }
            return await self._api_call("upload_file_fragmented", **self._merge_context(params))

        async def upload_file_fragmented_transfer(self, file_id: str, offset: int, data: bytes) -> dict:
            """分片上传 · 传输阶段（逐片写入本地缓冲，finish 时统一上传）"""
            params = {
                "stage": "transfer",
                "file_id": file_id,
                "offset": int(offset),
                "data": data,
            }
            return await self._api_call("upload_file_fragmented", **self._merge_context(params))

        async def upload_file_fragmented_finish(self, file_id: str, sha256: str) -> dict:
            """分片上传 · 完成阶段（校验整文件 SHA256 后调用平台分片合并）"""
            params = {"stage": "finish", "file_id": file_id, "sha256": sha256}
            return await self._api_call("upload_file_fragmented", **self._merge_context(params))

        async def get_supported_actions(self) -> dict:
            actions = set(self._ad._OB12_ROUTES)
            actions.update([
                "delete_message", "get_status", "get_version", "get_supported_actions",
                "get_self_info", "get_guild_info", "get_guild_list", "get_guild_member_info",
                "get_guild_member_list", "get_channel_info", "get_channel_list", "set_channel_name",
                "get_group_info", "get_group_member_info", "get_group_member_list",
                "upload_file", "upload_file_fragmented",
                "upload_file_fragmented_prepare", "upload_file_fragmented_transfer",
                "upload_file_fragmented_finish",
            ])
            return self._ad.make_response(data=sorted(actions))

        async def get_latest_events(self, limit: int = 0, timeout: int = 0) -> dict:
            return self._ad.make_error(retcode=10002, message="QQBot 适配器不缓存事件历史")

    # ==================== 生命周期 ====================

    def _get_config_key(self) -> str:
        return "QQBot_Adapter"

    def __init__(self, sdk_instance=None):
        super().__init__(sdk_instance)
        self.bot_id = ""
        self._bot_name = ""
        self._runtimes: Dict[str, _AccountRuntime] = {}
        self._account_tasks: Dict[str, asyncio.Task] = {}
        self._message_targets: Dict[str, Tuple[str, str]] = {}
        self._pending_msg_ids: Dict[str, str] = {}
        self._pending_requests: Dict[str, dict] = {}
        self._bot_group_openids: Dict[str, str] = {}
        self._fragment_uploads: Dict[str, dict] = {}

        converter = QQBotConverter(
            bot_id_getter=lambda: self.bot_id,
            group_openids=self._bot_group_openids,
            bot_name_getter=lambda: self._bot_name,
        )
        converter._logger = self._get_logger()
        self.convert = converter.convert

        self._check_framework_version()
        self._get_logger().info(f"QQBotAdapter v{__version__} 已加载")

    @staticmethod
    def _parse_version(version_str: str) -> tuple:
        """解析版本号为可比较的三元组（忽略 dev/预发布后缀，如 2.8.0-dev.3 → (2, 8, 0)）"""
        parts = []
        for piece in str(version_str).split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def _check_framework_version(self):
        """软依赖检测：框架版本过低时打警告（不阻断加载）"""
        try:
            from importlib.metadata import version as _pkg_version

            raw = _pkg_version("ErisPulse")
        except Exception as e:
            # 框架版本不可读（源码运行/未安装元数据）时跳过检测
            self._get_logger().debug(f"框架版本检测跳过(无法读取版本): {e}")
            return
        try:
            if self._parse_version(raw) < MIN_FRAMEWORK_VERSION:
                self._get_logger().warning(
                    f"当前 ErisPulse 版本 {raw} 过低：QQBotAdapter v5 需要 >= "
                    f"{'.'.join(map(str, MIN_FRAMEWORK_VERSION))}"
                    "（BaseConverter / Api/Request DSL / spawn_background 等特性），"
                    "部分功能可能不可用，建议升级框架"
                )
        except Exception as e:
            # 版本号解析失败不阻断加载
            self._get_logger().debug(f"框架版本解析失败(跳过比较): {raw!r}: {e}")

        self._migrate_legacy_config()

    def _migrate_legacy_config(self):
        """将 v3 及以前的扁平配置（[QQBot_Adapter] appid=...）迁移到 accounts 结构"""
        try:
            from ErisPulse.Core import config as config_mgr

            key = self._get_config_key()
            data = config_mgr.getConfig(key)
            if not isinstance(data, dict):
                return
            appid = data.get("appid")
            secret = data.get("secret")
            if not appid or not secret:
                return
            accounts = data.get("accounts")
            if isinstance(accounts, dict) and accounts:
                # 已有真实账户配置时不迁移
                has_real = any(
                    isinstance(a, dict) and a.get("appid") not in ("", "YOUR_APPID", None)
                    for a in accounts.values()
                )
                if has_real:
                    return
            new_account = {"appid": appid, "secret": secret, "mode": "websocket", "enabled": True}
            data["accounts"] = {"default": new_account}
            config_mgr.setConfig(key, data)
            self.logger.info("已将旧版扁平配置迁移到 accounts.default")
        except Exception as e:
            self.logger.debug(f"旧配置迁移检查跳过: {e}")

    async def start(self):
        # 扫码接入端点与面板扩展区无条件注册（无可用账户时也要能扫码添加）
        self._setup_qr_access()

        enabled = self.enabled_accounts
        usable = {}
        for name, cfg in enabled.items():
            if not cfg.appid or not cfg.secret:
                self.logger.warning(f"账户 {name} 缺少 appid/secret，已跳过")
                continue
            usable[name] = cfg
        if not usable:
            self.logger.warning("没有找到可用的账户配置（需要在 QQBot_Adapter.accounts 下填写 appid/secret）")
            return

        for name, cfg in usable.items():
            rt = self._runtimes.get(name)
            if rt is None:
                rt = _AccountRuntime(name, cfg)
                self._runtimes[name] = rt
            rt.config = cfg

        for name in usable:
            task = self._spawn(self._run_account(name))
            self._account_tasks[name] = task

        self.logger.info(f"QQBot 适配器已启动，共 {len(usable)} 个账户")

    # ==================== 扫码一键接入 ====================

    def _setup_qr_access(self):
        """注册扫码接入端点与面板扩展区（失败静默，不影响主流程）"""
        try:
            from ErisPulse.Core import router

            self._qr_sessions: Dict[str, dict] = {}

            async def _qr_start(request):
                import secrets as _secrets

                sess = QrConnectSession(source="ErisPulse")
                url = await sess.start()
                # 纯 Python 生成二维码 SVG（qrcode 库矩阵 + 手绘）
                import qrcode as _qrcode

                qr = _qrcode.QRCode(border=2, error_correction=_qrcode.constants.ERROR_CORRECT_M)
                qr.add_data(url)
                qr.make(fit=True)
                m = qr.get_matrix()
                n = len(m)
                parts = []
                for y, row in enumerate(m):
                    for x, on in enumerate(row):
                        if on:
                            parts.append(f'M{x} {y}h1v1h-1z')
                svg = (
                    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" '
                    f'shape-rendering="crispEdges" width="240" height="240">'
                    f'<rect width="{n}" height="{n}" fill="#fff"/>'
                    f'<path d="{"".join(parts)}" fill="#111"/></svg>'
                )
                poll_token = _secrets.token_urlsafe(24)
                self._qr_sessions[sess.task_id] = {"sess": sess, "token": poll_token}
                from fastapi.responses import JSONResponse

                return JSONResponse(
                    {
                        "success": True,
                        "task_id": sess.task_id,
                        "poll_token": poll_token,
                        "url": url,
                        "qr_svg": svg,
                    }
                )

            async def _qr_poll(request):
                from fastapi.responses import JSONResponse

                body = {}
                try:
                    body = await request.json()
                except Exception as e:
                    # 请求体非 JSON 时按空处理，后续鉴权返回 403 失败响应
                    self.logger.debug(f"扫码轮询请求体解析失败(按空处理): {e}")
                task_id = str(body.get("task_id") or "")
                token = str(body.get("poll_token") or "")
                entry = self._qr_sessions.get(task_id)
                if not entry or entry["token"] != token:
                    return JSONResponse({"success": False, "error": "unauthorized"}, status_code=403)
                try:
                    r = await entry["sess"].poll()
                except Exception as e:
                    return JSONResponse({"success": False, "error": str(e)}, status_code=500)
                status = r["status"]
                out = {"success": True, "status": status}
                if status == BindStatus.COMPLETED:
                    # 写入账户配置（qr / qr2 / qr3…取首个可用名）
                    from ErisPulse.Core import config as _cfg

                    key = "QQBot_Adapter.accounts"
                    data = _cfg.getConfig(key) or {}
                    if not isinstance(data, dict):
                        data = {}
                    dft = data.get("default")
                    if isinstance(dft, dict) and not dft.get("appid"):
                        name = "default"
                    else:
                        base = "qr"
                        name = base
                        i = 1
                        while name in data and (data[name].get("appid") != r.get("appid")):
                            i += 1
                            name = f"{base}{i}"
                    data[name] = {
                        "appid": r.get("appid", ""),
                        "secret": r.get("secret", ""),
                        "mode": "websocket",
                        "enabled": True,
                    }
                    _cfg.setConfig(key, data)
                    self._qr_sessions.pop(task_id, None)
                    out["account"] = name
                    self.logger.info(f"扫码接入完成，已写入账户 {name}")
                elif status == BindStatus.EXPIRED:
                    self._qr_sessions.pop(task_id, None)
                return JSONResponse(out)

            router.register_http_route("qqbot", "/qr/start", _qr_start, methods=["POST"])
            router.register_http_route("qqbot", "/qr/poll", _qr_poll, methods=["POST"])
            self.logger.debug("扫码接入端点已注册 (/qqbot/qr/*)")
        except Exception as e:
            self.logger.debug(f"扫码接入端点注册跳过: {e}")

        self._setup_dashboard_section()

    def _setup_dashboard_section(self):
        """向面板注册「账户添加向导」的扫码扩展区（面板可用时）"""

        def _register():
            try:
                dashboard = sdk.Dashboard
            except Exception:
                return False
            try:
                dashboard.register_section(
                    id="qqbot-qr",
                    target="account_wizard",
                    title="扫码一键接入",
                    title_en="Scan QR to connect",
                    icon_svg='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM21 14v.01M14 21v.01M17.5 17.5L21 21"/></svg>',
                    platforms=["qqbot"],
                    html=self._qr_section_html(),
                    order=10,
                )
                self.logger.info("已注册面板扫码接入扩展区")
                return True
            except Exception as e:
                self.logger.debug(f"面板扩展区注册失败: {e}")
                return False

        if _register():
            return

        async def _on_module_load(data):
            if (
                isinstance(data, dict)
                and data.get("module_name") == "Dashboard"
                and data.get("success")
            ):
                _register()
                sdk.lifecycle.unregister("module.load", _on_module_load)

        async def _on_init_complete(data):
            _register()
            sdk.lifecycle.unregister("core.init.complete", _on_init_complete)

        try:
            sdk.lifecycle.register("module.load", _on_module_load)
            sdk.lifecycle.register("core.init.complete", _on_init_complete)
        except Exception as e:
            # 生命周期钩子注册失败时面板扫码扩展区不可用（软降级）
            self.logger.warning(f"扫码接入生命周期钩子注册失败(面板扩展区不可用): {e}")

    @staticmethod
    def _qr_section_html() -> str:
        return '''<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:light dark}
body{margin:0;padding:18px;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:transparent;color:inherit;display:flex;flex-direction:column;align-items:center;gap:12px}
#qr{border-radius:12px;overflow:hidden;box-shadow:0 0 0 1px rgba(128,128,128,.25)}
.st{font-size:13px;opacity:.75;text-align:center}
.ok{color:#16a34a;font-weight:600}
button{padding:8px 18px;border-radius:10px;border:1px solid rgba(128,128,128,.4);background:transparent;cursor:pointer;font-size:13px}
</style></head><body>
<div id="qr"></div>
<div class="st" id="st">正在获取二维码…</div>
<button id="re" style="display:none" onclick="location.reload()">重新获取</button>
<script>
(async function(){
  try{
    var r = await fetch("/qqbot/qr/start", {method:"POST"});
    var d = await r.json();
    if(!d.success) throw new Error(d.error || "start failed");
    document.getElementById("qr").innerHTML = d.qr_svg;
    document.getElementById("st").textContent = "请使用手机 QQ 扫码，选择要接入的机器人";
    var taskId = d.task_id, token = d.poll_token;
    var n = 0;
    var timer = setInterval(async function(){
      n++;
      if(n > 90){ clearInterval(timer); document.getElementById("st").textContent="二维码已过期"; document.getElementById("re").style.display=""; return; }
      try{
        var pr = await fetch("/qqbot/qr/poll", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({task_id:taskId, poll_token:token})});
        var pd = await pr.json();
        if(pd.success && pd.status === 2){
          clearInterval(timer);
          document.getElementById("st").className = "st ok";
          document.getElementById("st").textContent = "已接入账户 " + (pd.account || "");
          setTimeout(function(){ parent.postMessage({type:"ep_section_done", success:true}, "*"); }, 900);
        } else if(pd.success && pd.status === 3){
          clearInterval(timer);
          document.getElementById("st").textContent = "二维码已过期";
          document.getElementById("re").style.display="";
        }
      }catch(e){}
    }, 2000);
  }catch(e){
    document.getElementById("st").textContent = "获取二维码失败: " + e.message;
    document.getElementById("re").style.display="";
  }
})();
</script></body></html>'''

    async def shutdown(self):
        try:
            from ErisPulse.Core import router as _router

            _router.unregister_http_route("qqbot", "/qr/start")
            _router.unregister_http_route("qqbot", "/qr/poll")
        except Exception as e:
            # 关闭期路由注销属 best-effort 清理，失败不阻塞后续清理
            self.logger.debug(f"关闭时注销扫码路由失败(忽略): {e}")
        try:
            sdk.Dashboard.unregister_section("qqbot-qr")
        except Exception as e:
            # 关闭期面板扩展区注销属 best-effort 清理
            self.logger.debug(f"关闭时注销面板扫码扩展区失败(忽略): {e}")
        for rt in list(self._runtimes.values()):
            if rt.bot_id:
                try:
                    await self.emit_meta("disconnect", rt.bot_id)
                except Exception as e:
                    # 关闭期 disconnect meta 事件发送失败不阻塞清理
                    self.logger.debug(f"账户 {rt.name} 关闭时发送 disconnect meta 失败(忽略): {e}")

        for task in self._account_tasks.values():
            task.cancel()
        if self._account_tasks:
            await asyncio.gather(*self._account_tasks.values(), return_exceptions=True)
        self._account_tasks.clear()

        for rt in self._runtimes.values():
            if rt.ws is not None:
                try:
                    await rt.ws.close()
                except Exception as e:
                    # 关闭期连接释放属 best-effort 清理，引用随后置空
                    self.logger.debug(f"账户 {rt.name} 关闭 WebSocket 失败(忽略): {e}")
                rt.ws = None
            if rt.webhook is not None:
                try:
                    rt.webhook.stop()
                except Exception as e:
                    # 关闭期 Webhook 停止属 best-effort 清理，引用随后置空
                    self.logger.debug(f"账户 {rt.name} 停止 Webhook 失败(忽略): {e}")
                rt.webhook = None

        self.logger.info("QQBot 适配器已关闭")

    def _spawn(self, coro) -> asyncio.Task:
        if spawn_background is not None:
            return spawn_background(coro)
        return asyncio.create_task(coro)

    async def _run_account(self, name: str):
        rt = self._runtimes[name]
        cfg = rt.config
        try:
            await self._fetch_self_info(rt)
        except Exception as e:
            self.logger.warning(f"账户 {name} 获取机器人信息失败: {e}")

        if cfg.mode == "webhook":
            await self._run_webhook_account(name, rt)
        else:
            await self._run_ws_account(name, rt)

    async def _fetch_self_info(self, rt: _AccountRuntime):
        r = await self._request("GET", "/users/@me", account_id=rt.name)
        if r.get("status") == "ok" and isinstance(r.get("data"), dict):
            u = r["data"]
            rt.bot_id = str(u.get("id", ""))
            rt.user_name = u.get("username", "")
            if not self.bot_id:
                self.bot_id = rt.bot_id
            if not self._bot_name:
                self._bot_name = rt.user_name
            if hasattr(self, "update_bot_id"):
                try:
                    # 写入运行期注册表并持久化 accounts.<name>.bot_id，供 Using(bot_id) 解析
                    self.update_bot_id(rt.name, rt.bot_id)
                except Exception as e:
                    self.logger.debug(f"账户 {rt.name} update_bot_id 失败(忽略): {e}")
            else:
                # 旧核心无 update_bot_id：同步账户快照，供 cfg.bot_id 解析链命中
                account = (self._accounts_data or {}).get(rt.name)
                if account is not None and hasattr(account, "bot_id"):
                    try:
                        account.bot_id = rt.bot_id
                    except Exception as e:
                        self.logger.debug(f"账户 {rt.name} 快照 bot_id 同步失败(忽略): {e}")
                if hasattr(rt.config, "bot_id"):
                    try:
                        rt.config.bot_id = rt.bot_id
                    except Exception as e:
                        # 配置对象只读时跳过 bot_id 写回（软降级，不影响运行态）
                        self.logger.debug(f"账户 {rt.name} bot_id 写回配置失败(忽略): {e}")
            self.logger.info(f"账户 {rt.name} 机器人信息: {rt.bot_id} ({rt.user_name})")

    async def _run_ws_account(self, name: str, rt: _AccountRuntime):
        ws = QQBotWebSocket(self, name, rt)
        rt.ws = ws
        try:
            await ws.run()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.logger.error(f"账户 {name} WebSocket 异常退出: {e}")
        finally:
            rt.ws = None

    async def _run_webhook_account(self, name: str, rt: _AccountRuntime):
        from .Webhook import QQBotWebhook

        hook = QQBotWebhook(self, name, rt)
        rt.webhook = hook
        try:
            await hook.start()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.logger.error(f"账户 {name} Webhook 异常退出: {e}")
        finally:
            rt.webhook = None

    async def _on_account_ready(self, rt: _AccountRuntime):
        """READY 后：注册 Bot 状态 + 开始 meta 心跳"""
        if not rt.bot_id:
            return
        if not self.bot_id:
            self.bot_id = rt.bot_id
        try:
            await self.emit_meta("connect", rt.bot_id, user_name=rt.user_name)
        except Exception as e:
            self.logger.debug(f"发送 connect meta 失败: {e}")

    def iter_runtimes(self):
        return self._runtimes.items()

    # ==================== Token 管理 ====================

    def _get_runtime(self, name: str, cfg) -> _AccountRuntime:
        rt = self._runtimes.get(name)
        if rt is None:
            rt = _AccountRuntime(name, cfg)
            self._runtimes[name] = rt
        return rt

    async def _ensure_token(self, rt: _AccountRuntime) -> str:
        if rt.token and _time.time() < rt.token_expires - TOKEN_REFRESH_BUFFER:
            return rt.token
        await self._refresh_token(rt)
        return rt.token

    async def _refresh_token(self, rt: _AccountRuntime):
        cfg = rt.config
        url = DEFAULT_ACCESS_TOKEN_URL
        last_exc: Optional[Exception] = None
        for attempt in range(TOKEN_RETRY_TIMES):
            try:
                resp = await client.post(
                    url,
                    json={"appId": cfg.appid, "clientSecret": cfg.secret},
                    headers={"Content-Type": "application/json", "User-Agent": "QQBot/1.0"},
                    timeout=10,
                )
                data = await resp.json()
                token = (data or {}).get("access_token", "")
                if not token:
                    raise ValueError(f"响应缺少 access_token: {(data or {}).get('message', data)}")
                rt.token = token
                rt.token_expires = _time.time() + int((data or {}).get("expires_in", 7200))
                self.logger.debug(f"账户 {rt.name} Access Token 已获取/刷新")
                return
            except Exception as e:
                last_exc = e
                if attempt < TOKEN_RETRY_TIMES - 1:
                    delay = min(TOKEN_RETRY_BASE_DELAY * (2 ** attempt), TOKEN_RETRY_MAX_DELAY)
                    delay += random.uniform(0, API_RETRY_JITTER)
                    await asyncio.sleep(delay)
        self.logger.error(f"账户 {rt.name} 获取 Access Token 失败: {last_exc}")
        raise last_exc  # type: ignore[misc]

    # ==================== HTTP 核心 ====================

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: Optional[dict] = None,
        account_id: Optional[str] = None,
    ) -> dict:
        try:
            name, cfg = self._resolve_account(account_id)
        except ValueError as e:
            return self.make_error(retcode=10003, message=str(e))
        rt = self._get_runtime(name, cfg)
        return await self._http(
            method,
            f"{DEFAULT_API_BASE_URL}{path}",
            json_body=json_body,
            params=params,
            rt=rt,
            cfg=cfg,
        )

    async def _http(
        self,
        method: str,
        url: str,
        *,
        json_body: Any = None,
        params: Optional[dict] = None,
        data: Any = None,
        files: Optional[dict] = None,
        rt: Optional[_AccountRuntime] = None,
        cfg: Any = None,
    ) -> dict:
        if rt is None or cfg is None:
            name, cfg = self._resolve_account(None)
            rt = self._get_runtime(name, cfg)

        result: Optional[dict] = None
        for attempt in range(API_RETRY_TIMES + 1):
            try:
                token = await self._ensure_token(rt)
            except Exception as e:
                return self.make_error(retcode=33000, message=f"获取 Access Token 失败: {e}")

            headers = {
                "Authorization": f"QQBot {token}",
                "X-Union-Appid": cfg.appid,
                "Content-Type": "application/json",
            }
            try:
                resp = await client.request(
                    method.upper(),
                    url,
                    params={k: str(v) for k, v in (params or {}).items()},
                    json=json_body,
                    data=data,
                    files=files,
                    headers=headers,
                    timeout=30,
                )
                try:
                    raw = await resp.json()
                except Exception:
                    raw = None
                result = self._normalize_api_result(raw, resp.status)
            except ClientTimeoutError:
                self.logger.error(f"QQBot API 请求超时: {method} {url}")
                return self.make_error(retcode=33001, message="请求超时")
            except ClientConnectionError as e:
                self.logger.error(f"QQBot API 网络连接失败: {e}")
                return self.make_error(retcode=33000, message=f"网络连接失败: {e}")
            except ClientError as e:
                self.logger.error(f"QQBot API 调用失败: {e}")
                return self.make_error(retcode=33000, message=f"API调用失败: {e}")
            except Exception as e:
                self.logger.error(f"QQBot API 调用异常: {e}")
                return self.make_error(retcode=33000, message=f"API调用异常: {e}")

            if result.get("status") == "ok":
                return result
            err_code = self._extract_error_code(result.get("qqbot_raw"))
            if err_code == TOKEN_INVALID_ERR_CODE:
                if attempt >= API_RETRY_TIMES:
                    return result
                rt.token = ""
                rt.token_expires = 0.0
                self.logger.warning(
                    f"账户 {rt.name} AccessToken 无效或过期({TOKEN_INVALID_ERR_CODE})，刷新凭证后重试"
                )
                continue
            if self._is_retryable_err_code(err_code) and attempt < API_RETRY_TIMES:
                delay = min(API_RETRY_BASE_DELAY * (2 ** attempt), API_RETRY_MAX_DELAY)
                delay += random.uniform(0, API_RETRY_JITTER)
                self.logger.warning(
                    f"账户 {rt.name} API 服务端错误({err_code})，{delay:.1f}s 后重试({attempt + 1}/{API_RETRY_TIMES})"
                )
                await asyncio.sleep(delay)
                continue
            return result
        return result or self.make_error(retcode=34100, message="QQBot API 调用失败")

    @staticmethod
    def _extract_error_code(raw: Any) -> int:
        """提取平台错误码：优先 err_code，兼容旧 code 字段；成功/缺失返回 0"""
        if not isinstance(raw, dict):
            return 0
        code = raw.get("err_code")
        if code is None:
            code = raw.get("code", 0)
        try:
            return int(code or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _is_retryable_err_code(code: int) -> bool:
        return any(lo <= code <= hi for lo, hi in API_RETRYABLE_ERR_RANGES)

    def _normalize_api_result(self, raw: Any, status_code: int = 0) -> dict:
        if raw is None:
            if status_code and 200 <= status_code < 300:
                return self.make_response(data=None)
            return self.make_error(
                retcode=34100,
                message=f"HTTP {status_code or '响应解析失败'}",
                raw={"status_code": status_code} if status_code else None,
            )

        if not isinstance(raw, dict):
            return self.make_response(data=raw, raw=raw)

        code = self._extract_error_code(raw)
        if 200 <= (status_code or 200) < 300 and code in (0, None):
            msg_id = raw.get("id", "")
            return self.make_response(
                data=raw.get("data", raw),
                message_id=str(msg_id) if msg_id else "",
                raw=raw,
            )
        # 官方将部分提示码视为警告（如 304023/304024）
        if code in (304023, 304024):
            return self.make_response(data=raw.get("data", raw), raw=raw)
        return self.make_error(
            retcode=34100,
            message=raw.get("message", "Unknown QQBot API error"),
            raw=raw,
        )

    async def call_api(self, endpoint: str, **params) -> dict:
        """
        调用 QQ API

        - endpoint 以 "/" 开头：直接作为平台 REST 路径调用（默认 POST）
        - endpoint 为 OneBot12 标准动作名：按路由表映射到平台端点
        - kwargs 中的 account_id 用于多账户选择（Send/Request/Api DSL 自动注入）
        - kwargs 中的 _method 可覆盖 HTTP 方法
        """
        account_id = params.pop("account_id", None) or params.pop("_account_id", None)
        method = str(params.pop("_method", "POST") or "POST").upper()

        if not isinstance(endpoint, str) or not endpoint:
            return self.make_error(retcode=10001, message="endpoint 不能为空")

        if endpoint in self._FILE_STANDARD_ACTIONS:
            return await self._handle_file_action(endpoint, account_id, params)

        if not endpoint.startswith("/"):
            route = self._OB12_ROUTES.get(endpoint)
            if route is None:
                return self.make_error(retcode=10002, message=f"不支持的动作: {endpoint}")
            method, template = route
            path_keys = set(re.findall(r"\{(\w+)\}", template))
            path_params = {k: params.pop(k) for k in list(params) if k in path_keys}
            missing = path_keys - path_params.keys()
            if missing:
                return self.make_error(retcode=10001, message=f"缺少路径参数: {', '.join(sorted(missing))}")
            endpoint = template.format(**path_params)

        if method == "GET":
            return await self._request("GET", endpoint, params=params or None, account_id=account_id)
        return await self._request(method, endpoint, json_body=params or None, account_id=account_id)

    # ==================== 标准文件动作 ====================

    # QQ 富媒体接口绑定会话目标：upload_file / 分片上传需要 target_type + target_id
    _FILE_STANDARD_ACTIONS = frozenset(
        {
            "upload_file",
            "upload_file_fragmented",
            "upload_file_fragmented_prepare",
            "upload_file_fragmented_transfer",
            "upload_file_fragmented_finish",
            "get_file",
            "get_file_fragmented",
            "get_file_fragmented_prepare",
            "get_file_fragmented_transfer",
        }
    )

    _FRAGMENT_STAGE_BY_ACTION = {
        "upload_file_fragmented": "",
        "upload_file_fragmented_prepare": "prepare",
        "upload_file_fragmented_transfer": "transfer",
        "upload_file_fragmented_finish": "finish",
    }

    @staticmethod
    def _resolve_upload_target(
        params: Dict[str, Any],
    ) -> Tuple[Optional[str], Optional[str]]:
        """解析富媒体上传目标：target_type/target_id 优先，兼容 group_id/user_id"""
        target_type = params.get("target_type")
        target_id = params.get("target_id")
        if not target_type and not target_id:
            if params.get("group_id"):
                return "group", str(params["group_id"])
            if params.get("user_id"):
                return "user", str(params["user_id"])
        if target_type in ("group", "user") and target_id:
            return str(target_type), str(target_id)
        return None, None

    async def _handle_file_action(
        self, endpoint: str, account_id: Optional[str], params: Dict
    ) -> dict:
        """标准文件动作路由

        `upload_file` 绑定 target_type/target_id 后经富媒体接口返回 file_info
        （平台 TTL 资源标识）；分片上传按 prepare/transfer/finish 三阶段缓冲后
        走 `_upload_media_chunked`；QQ 开放平台无文件下载接口，`get_file` 与
        分片下载返回 10002。

        :param endpoint: 标准动作名
        :param account_id: 账户名
        :param params: 动作参数
        :return: 标准响应
        """
        if endpoint == "get_file" or endpoint.startswith("get_file_fragmented"):
            return self.make_error(
                retcode=10002,
                message="QQ 开放平台未提供文件下载接口",
            )
        if endpoint == "upload_file":
            return await self._handle_upload_file(account_id, params)
        return await self._handle_fragmented_upload(endpoint, account_id, params)

    async def _handle_upload_file(
        self, account_id: Optional[str], params: Dict
    ) -> dict:
        """标准 upload_file：经 /v2/{users|groups}/{id}/files 上传富媒体

        平台扩展参数 target_type（user/group）与 target_id 绑定上传目标；
        返回的 file_id 为平台 file_info（带 TTL），可直接用于发送同一目标的
        富媒体消息。

        :param account_id: 账户名
        :param params: 动作参数（type/name/url/path/data/target_type/target_id）
        :return: 标准响应，成功时 data.file_id 为平台 file_info
        """
        name = str(params.get("name") or "")
        source_type = str(params.get("type") or "")
        target_type, target_id = self._resolve_upload_target(params)
        if not target_type or not target_id:
            return self.make_error(
                retcode=10003,
                message="QQ 富媒体上传需 target_type（user/group）与 target_id",
            )
        ref = {
            "url": params.get("url"),
            "path": params.get("path"),
            "data": params.get("data"),
        }.get(source_type)
        if source_type not in ("url", "path", "data") or not ref:
            return self.make_error(
                retcode=10003,
                message=f"upload_file 参数错误: type={source_type!r} 缺少对应来源",
            )

        result = await self._upload_media(
            ref,
            target_type,
            target_id,
            file_name=name or None,
            account_id=account_id,
            return_result=True,
        )
        if not isinstance(result, dict):
            return self.make_error(retcode=34100, message="上传富媒体失败")
        if result.get("status") != "ok":
            return result
        file_info = (result.get("data") or {}).get("file_info", "")
        if not file_info:
            return self.make_error(
                retcode=34100,
                message="上传响应缺少 file_info",
                raw=result.get("qqbot_raw"),
            )
        response = self.make_response(
            status="ok",
            retcode=0,
            data={"file_id": file_info, "name": name, "target_type": target_type, "target_id": target_id},
            message_id="",
            message="",
            raw=result.get("qqbot_raw"),
        )
        response["qqbot_raw"] = result.get("qqbot_raw")
        return response

    async def _handle_fragmented_upload(
        self, endpoint: str, account_id: Optional[str], params: Dict
    ) -> dict:
        """标准分片上传：prepare 建会话 → transfer 逐片缓冲 → finish 走分片合并

        QQ 的 upload_prepare 需要整文件哈希，prepare 阶段无法取得；适配器按
        OB12 阶段在本地缓冲分片，finish 时调用既有 `_upload_media_chunked`
        （upload_prepare → PUT → upload_part_finish → 合并）。

        :param endpoint: 分片动作名
        :param account_id: 账户名
        :param params: 动作参数（stage/name/total_size/file_id/offset/data/sha256）
        :return: 标准响应
        """
        stage = str(
            params.get("stage") or self._FRAGMENT_STAGE_BY_ACTION.get(endpoint, "")
        )
        if stage == "prepare":
            target_type, target_id = self._resolve_upload_target(params)
            if not target_type or not target_id:
                return self.make_error(
                    retcode=10003,
                    message="QQ 分片上传需 target_type（user/group）与 target_id",
                )
            name = str(params.get("name") or "file.bin")
            total_size = int(params.get("total_size") or 0)
            if total_size <= 0:
                return self.make_error(retcode=10003, message="分片上传需 total_size")
            file_id = f"frag:{uuid.uuid4().hex}"
            self._fragment_uploads[file_id] = {
                "name": name,
                "total_size": total_size,
                "target_type": target_type,
                "target_id": target_id,
                "file_type": int(
                    params.get("file_type") or self._infer_file_type(name)
                ),
                "account_id": account_id,
                "buffer": bytearray(),
            }
            return self.make_response(
                data={"file_id": file_id, "name": name, "total_size": total_size}
            )

        file_id = str(params.get("file_id") or "")
        state = self._fragment_uploads.get(file_id)
        if state is None:
            return self.make_error(retcode=10003, message=f"未知的分片上传会话: {file_id}")

        if stage == "transfer":
            offset = int(params.get("offset") or 0)
            chunk = params.get("data")
            if isinstance(chunk, str):
                import base64 as _b64

                try:
                    chunk = _b64.b64decode(chunk)
                except Exception:
                    return self.make_error(retcode=10003, message="分片数据不是有效 Base64")
            if not isinstance(chunk, (bytes, bytearray)):
                return self.make_error(retcode=10003, message="分片数据必须是字节")
            if offset != len(state["buffer"]):
                return self.make_error(
                    retcode=10003,
                    message=f"分片偏移不连续: 期望 {len(state['buffer'])}，收到 {offset}",
                )
            if len(state["buffer"]) + len(chunk) > state["total_size"]:
                return self.make_error(retcode=10003, message="分片数据超过 total_size")
            state["buffer"].extend(chunk)
            return self.make_response(data={"received": len(state["buffer"])})

        if stage == "finish":
            data = bytes(state["buffer"])
            if len(data) != state["total_size"]:
                return self.make_error(
                    retcode=10003,
                    message=f"分片未收齐: {len(data)}/{state['total_size']}",
                )
            expected = str(params.get("sha256") or "").lower()
            actual = hashlib.sha256(data).hexdigest()
            if expected and expected != actual:
                return self.make_error(retcode=10003, message="整文件 SHA256 校验失败")
            result = await self._upload_media_chunked(
                data,
                state["target_type"],
                state["target_id"],
                state["file_type"],
                account_id=state["account_id"],
                file_name=state["name"],
                return_result=True,
            )
            if not isinstance(result, dict):
                return self.make_error(retcode=34100, message="分片上传失败")
            if result.get("status") != "ok":
                return result
            file_info = (result.get("data") or {}).get("file_info", "")
            if not file_info:
                return self.make_error(
                    retcode=34100,
                    message="分片上传响应缺少 file_info",
                    raw=result.get("qqbot_raw"),
                )
            self._fragment_uploads.pop(file_id, None)
            response = self.make_response(
                status="ok",
                retcode=0,
                data={"file_id": file_info, "name": state["name"]},
                message_id="",
                message="",
                raw=result.get("qqbot_raw"),
            )
            response["qqbot_raw"] = result.get("qqbot_raw")
            return response

        return self.make_error(retcode=10003, message=f"不支持的分片阶段: {stage!r}")

    # ==================== 消息发送核心 ====================

    @staticmethod
    def _build_tuwen_card(data: dict) -> Tuple[Optional[dict], Optional[str]]:
        """校验并构建图文卡片（msg_type=8，type=tuwen）"""
        content = data.get("content") if isinstance(data.get("content"), dict) else data
        card_type = str(data.get("type") or "tuwen")
        if card_type != "tuwen":
            return None, f"不支持的卡片类型: {card_type}"
        title = str(content.get("title") or "")
        description = str(content.get("description") or "")
        url = str(content.get("url") or "")
        pic_url = str(content.get("pic_url") or "")
        if not 1 <= len(title) <= 50:
            return None, "图文卡片 title 需为 1-50 字符"
        if not 1 <= len(description) <= 200:
            return None, "图文卡片 description 需为 1-200 字符"
        for name, value in (("url", url), ("pic_url", pic_url)):
            if not value.startswith("https://") or len(value) > 1024:
                return None, f"图文卡片 {name} 必须为 https 链接且不超过 1024 字符"
        return {
            "type": "tuwen",
            "content": {
                "title": title,
                "description": description,
                "url": url,
                "pic_url": pic_url,
            },
        }, None

    async def _send_segments(
        self,
        segments: List[dict],
        target_type: Optional[str],
        target_id: Optional[str],
        *,
        account_id: Optional[str] = None,
        keyboard: Optional[dict] = None,
        **kwargs,
    ) -> dict:
        if not target_type or not target_id:
            return self.make_error(retcode=10003, message="无法确定发送目标")

        try:
            name, cfg = self._resolve_account(account_id)
        except ValueError as e:
            return self.make_error(retcode=10003, message=str(e))

        is_v2 = target_type in ("user", "group")
        is_channel = target_type in ("channel", "dms")

        text_parts: List[str] = []
        at_user_tags: List[str] = []
        media_ref: Any = None
        media_seg_type = ""
        file_name: Optional[str] = kwargs.get("file_name")
        markdown_data: Optional[dict] = None
        ark_data: Optional[dict] = None
        embed_data: Optional[dict] = None
        card_data: Optional[dict] = None
        is_wakeup = bool(kwargs.get("is_wakeup"))
        msg_id = str(kwargs.get("msg_id") or "")
        event_id = str(kwargs.get("event_id") or "")
        has_reply = False

        for seg in segments:
            if not isinstance(seg, dict):
                continue
            seg_type = seg.get("type")
            data = seg.get("data", {}) or {}

            if seg_type == "text":
                text_parts.append(str(data.get("text", "")))
            elif seg_type in ("mention", "at"):
                uid = str(data.get("user_id", ""))
                if uid:
                    if is_channel:
                        text_parts.append(f"<@{uid}>")
                    else:
                        tag = f'<qqbot-at-user id="{uid}" />'
                        text_parts.append(tag)
                        at_user_tags.append(tag)
            elif seg_type == "mention_all":
                text_parts.append("@everyone" if is_channel else "<qqbot-at-everyone />")
            elif seg_type == "face":
                if is_channel:
                    text_parts.append(f"<emoji:{data.get('id', '')}>")
            elif seg_type == "reply":
                has_reply = True
                if data.get("event_id"):
                    event_id = str(data["event_id"])
                elif data.get("message_id"):
                    msg_id = str(data["message_id"])
            elif seg_type in SEGMENT_FILE_TYPES:
                if media_ref:
                    self.logger.warning("QQBot 单条消息仅支持一个媒体段，多余媒体已忽略")
                    continue
                media_seg_type = seg_type
                media_ref = data.get("file") or data.get("url") or ""
                file_name = data.get("filename") or file_name
            elif seg_type == "markdown":
                markdown_data = data
            elif seg_type == "keyboard":
                # 标准 keyboard 段（跨平台通用）→ 平台原生键盘
                keyboard = self._normalize_keyboard(data.get("rows", data))
            elif seg_type == "ark":
                ark_data = data
            elif seg_type in ("qqbot_card", "card"):
                card_data = data
            elif seg_type == "embed":
                embed_data = data
            else:
                self.logger.warning(f"忽略不支持的消息段: {seg_type}")

        # 被动回复兜底：使用最近一次收到的消息（互动召回消息不参与）
        if not is_wakeup and not msg_id and not event_id and target_id:
            msg_id = self._pending_msg_ids.get(f"{target_type}:{target_id}", "")

        content = "".join(text_parts).strip()

        # 群聊 @成员仅 markdown 消息可渲染（id 为 member_openid）
        at_prefix = "".join(at_user_tags) if target_type == "group" else ""

        if target_type == "user":
            endpoint = f"/v2/users/{target_id}/messages"
        elif target_type == "group":
            endpoint = f"/v2/groups/{target_id}/messages"
        elif target_type == "channel":
            endpoint = f"/channels/{target_id}/messages"
        elif target_type == "dms":
            endpoint = f"/dms/{target_id}/messages"
        else:
            return self.make_error(retcode=10003, message=f"不支持的目标类型: {target_type}")

        # msg_type 判定
        msg_type = 0
        if markdown_data is not None or keyboard is not None or at_prefix:
            msg_type = 2
        if ark_data is not None:
            msg_type = 3
        if embed_data is not None and is_channel:
            msg_type = 4
        if media_ref and is_v2:
            msg_type = 7
        if card_data is not None:
            if not is_v2:
                return self.make_error(retcode=10003, message="图文卡片仅支持用户/群聊场景")
            if text_parts or markdown_data is not None or media_ref or ark_data is not None:
                return self.make_error(
                    retcode=10003, message="图文卡片不能与其他消息内容混发"
                )
            card, card_error = self._build_tuwen_card(card_data)
            if card_error:
                return self.make_error(retcode=10003, message=card_error)
            msg_type = 8

        # 富媒体消息的 content 不解析 @ 标签
        if at_prefix and msg_type == 7:
            self.logger.warning("群聊 @成员仅 markdown 消息可渲染，富媒体消息中的 @ 标签已移除")
            content = "".join(p for p in text_parts if p not in at_user_tags).strip()

        params: Dict[str, Any] = {"msg_type": msg_type}

        suggest_prompt: Optional[List[Dict[str, str]]] = None
        suggest_prompt_raw = kwargs.get("suggest_prompt")
        if suggest_prompt_raw is not None:
            if target_type != "user":
                return self.make_error(retcode=10003, message="suggest_prompt 仅支持单聊")
            if msg_type not in (0, 2):
                return self.make_error(
                    retcode=10003, message="suggest_prompt 仅支持文本或 Markdown 消息"
                )
            suggest_prompt, suggest_error = _normalize_suggest_prompt(suggest_prompt_raw)
            if suggest_error:
                return self.make_error(retcode=10003, message=suggest_error)

        if is_wakeup:
            if target_type != "user":
                return self.make_error(retcode=10003, message="is_wakeup 仅支持单聊")
            if msg_id or event_id:
                return self.make_error(
                    retcode=10003, message="is_wakeup 与 msg_id/event_id 互斥"
                )
            params["is_wakeup"] = True
        if msg_type == 8:
            params["card"] = card

        if msg_type in (0, 7):
            params["content"] = content or " "
        elif msg_type == 2:
            if markdown_data is not None and (
                markdown_data.get("template_id") is not None or markdown_data.get("custom_template_id") is not None
            ):
                md: Dict[str, Any] = {"kv": markdown_data.get("kv", [])}
                if markdown_data.get("custom_template_id") is not None:
                    md["custom_template_id"] = markdown_data["custom_template_id"]
                else:
                    md["template_id"] = markdown_data["template_id"]
                if markdown_data.get("force_verify_image_resource"):
                    md["force_verify_image_resource"] = True
                params["markdown"] = md
            else:
                own_md_content = (markdown_data or {}).get("content", "") or ""
                md_content = own_md_content or content
                if own_md_content and at_prefix:
                    md_content = at_prefix + own_md_content
                md = {"content": md_content or " "}
                if (markdown_data or {}).get("force_verify_image_resource"):
                    md["force_verify_image_resource"] = True
                params["markdown"] = md
        elif msg_type == 3:
            params["ark"] = {
                "template_id": (ark_data or {}).get("template_id", 0),
                "kv": (ark_data or {}).get("kv", []),
            }
        elif msg_type == 4:
            params["embed"] = embed_data

        # 媒体：群/私聊走 v2 富媒体上传；频道走 multipart
        if media_ref:
            if event_id:
                # 官方限制：event_id 不能与富媒体混发
                self.logger.debug("富媒体消息不支持 event_id 被动回复，已忽略 event_id")
                event_id = ""
            if is_v2:
                file_type = SEGMENT_FILE_TYPES.get(media_seg_type, 1)
                file_info = await self._upload_media(
                    media_ref,
                    target_type,
                    target_id,
                    file_type,
                    account_id=name,
                    file_name=file_name,
                )
                if not file_info:
                    return self.make_error(retcode=34100, message="媒体上传失败")
                params["media"] = {"file_info": file_info}
            elif is_channel:
                if media_seg_type != "image":
                    return self.make_error(retcode=10003, message="频道消息仅支持图片媒体（file_image）")
                msg_seq = int(kwargs.get("msg_seq") or random.randint(1, 999999))
                form: Dict[str, Any] = {"content": content}
                if msg_id:
                    form["msg_id"] = msg_id
                    form["msg_seq"] = str(msg_seq)
                files = None
                if isinstance(media_ref, str) and media_ref.startswith(("http://", "https://")):
                    form["image"] = media_ref
                else:
                    image_bytes = self._read_media_bytes(media_ref)
                    if image_bytes is None:
                        return self.make_error(retcode=32100, message=f"无法读取图片: {media_ref!r}")
                    fname = file_name or "image.png"
                    files = {"file_image": (fname, image_bytes, "application/octet-stream")}
                base = DEFAULT_API_BASE_URL
                resp_result = await self._http(
                    "POST",
                    f"{base}{endpoint}",
                    data=form,
                    files=files,
                    rt=self._get_runtime(name, cfg),
                    cfg=cfg,
                )
                self._register_outbound_message(resp_result, target_type, target_id)
                return resp_result

        # 被动回复参数
        if msg_id:
            params["msg_id"] = msg_id
            params.setdefault("msg_seq", int(kwargs.get("msg_seq") or random.randint(1, 999999)))
            if has_reply and is_channel:
                params["message_reference"] = {"message_id": msg_id}
        if event_id:
            params["event_id"] = event_id
            params.setdefault("msg_seq", int(kwargs.get("msg_seq") or random.randint(1, 999999)))

        if keyboard is not None:
            params["keyboard"] = keyboard
            params["bot_appid"] = cfg.appid

        if suggest_prompt:
            params["suggest_prompt"] = suggest_prompt

        result = await self._request("POST", endpoint, json_body=params, account_id=name)
        self._register_outbound_message(result, target_type, target_id)
        return result

    def _read_media_bytes(self, ref: Any) -> Optional[bytes]:
        if isinstance(ref, (bytes, bytearray)):
            return bytes(ref)
        if not isinstance(ref, str):
            return None
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        elif ref.startswith("file:"):
            ref = ref[len("file:"):]
        if os.path.isfile(ref):
            try:
                with open(ref, "rb") as f:
                    return f.read()
            except Exception as e:
                self.logger.error(f"读取本地文件失败: {e}")
            return None
        if ref.startswith("data:"):
            header, _, payload = ref.partition(",")
            try:
                if "base64" in header:
                    return base64.b64decode(payload)
                return urllib.parse.unquote(payload).encode("utf-8")
            except Exception as e:
                self.logger.error(f"解码 data: URI 失败: {e}")
                return None
        if ref and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", ref) and len(ref) % 4 == 0:
            try:
                return base64.b64decode(ref, validate=True)
            except Exception:
                return None
        return None

    def _register_outbound_message(self, result: dict, target_type: str, target_id: str):
        if result.get("status") == "ok" and result.get("message_id"):
            self._message_targets[result["message_id"]] = (target_type, target_id)
            self._trim_dict(self._message_targets)

    async def _delete_message_by_id(self, message_id: str, account_id: Optional[str] = None) -> dict:
        target = self._message_targets.get(message_id)
        if not target:
            return self.make_error(retcode=10003, message=f"未找到消息 {message_id} 的目标上下文，无法撤回")
        target_type, target_id = target
        if target_type == "channel":
            return await self._request(
                "DELETE", f"/channels/{target_id}/messages/{message_id}",
                params={"hidetip": "false"}, account_id=account_id,
            )
        if target_type == "dms":
            return await self._request(
                "DELETE", f"/dms/{target_id}/messages/{message_id}",
                params={"hidetip": "false"}, account_id=account_id,
            )
        if target_type == "group":
            return await self._request(
                "DELETE", f"/v2/groups/{target_id}/messages/{message_id}", account_id=account_id
            )
        return await self._request(
            "DELETE", f"/v2/users/{target_id}/messages/{message_id}", account_id=account_id
        )

    # ==================== 流式消息 ====================

    async def stream_message(
        self,
        user_id: str,
        content: str,
        *,
        content_type: str = "text",
        msg_id: Optional[str] = None,
        event_id: Optional[str] = None,
        stream_msg_id: Optional[str] = None,
        index: int = 0,
        input_state: int = 10,
        msg_seq: Optional[int] = None,
        is_wakeup: bool = False,
        suggest_prompt: Optional[list] = None,
        account_id: Optional[str] = None,
    ) -> dict:
        """
        单聊流式消息（/v2/users/{id}/stream_messages）

        多轮追加：首次调用不传 stream_msg_id，从响应 data.id 取得流ID；
        后续调用传 stream_msg_id=流ID、index 递增；结束时 input_state=10。

        :param suggest_prompt: 自动建议列表（最多 3 条、每条 ≤20 个汉字）
        """
        normalized_prompts: Optional[List[Dict[str, str]]] = None
        if suggest_prompt is not None:
            normalized_prompts, suggest_error = _normalize_suggest_prompt(suggest_prompt)
            if suggest_error:
                return self.make_error(retcode=10003, message=suggest_error)
        if not msg_id and not event_id and user_id:
            msg_id = self._pending_msg_ids.get(f"user:{user_id}", "")
        payload: Dict[str, Any] = {
            "content": content,
            "content_type": content_type,
            "index": index,
            "input_state": input_state,
            "msg_seq": msg_seq or random.randint(1, 999999),
            "is_wakeup": is_wakeup,
        }
        if stream_msg_id:
            payload["stream_msg_id"] = stream_msg_id
        if msg_id:
            payload["msg_id"] = msg_id
        if event_id:
            payload["event_id"] = event_id
        if normalized_prompts:
            payload["suggest_prompt"] = normalized_prompts
        return await self._request("POST", f"/v2/users/{user_id}/stream_messages", json_body=payload, account_id=account_id)

    # ==================== 富媒体上传 ====================

    @staticmethod
    def _infer_file_type(ref: Any) -> int:
        ext = ""
        if isinstance(ref, str):
            path_part = ref.split("?")[0] if ref.startswith(("http://", "https://")) else ref
            ext = os.path.splitext(path_part)[1].lower()
        return _EXTENSION_FILE_TYPES.get(ext, 4)

    @staticmethod
    def _url_basename(url: str) -> str:
        """取 URL 路径的 basename（剥离 query 与 fragment）"""
        path = url.split("?", 1)[0].split("#", 1)[0]
        return os.path.basename(path)

    async def _download_media_bytes(self, url: str) -> Optional[bytes]:
        """下载 URL 指向的媒体内容，返回 bytes"""
        try:
            resp = await client.get(url)
            return await resp.read()
        except Exception as e:
            self.logger.error(f"下载媒体文件失败: {url}: {e}")
            return None

    async def _upload_media(
        self,
        file: Any,
        target_type: str,
        target_id: str,
        file_type: Optional[int] = None,
        *,
        account_id: Optional[str] = None,
        file_name: Optional[str] = None,
        return_result: bool = False,
    ) -> Optional[str] | dict:
        """上传富媒体，返回 file_info；支持 URL / 本地路径 / 二进制，大文件自动分片

        :param return_result: True 时返回最终标准响应（含 qqbot_raw），失败不再返回 None
        """
        ft = file_type or self._infer_file_type(file_name or file)
        payload: Dict[str, Any] = {"file_type": ft, "srv_send_msg": False}
        is_url = isinstance(file, str) and file.startswith(("http://", "https://"))

        if is_url:
            payload["url"] = file
            payload["file_name"] = file_name or self._url_basename(file) or DEFAULT_FILE_NAMES[ft]
        else:
            data = self._read_media_bytes(file)
            if data is None:
                self.logger.error(f"无法读取媒体文件: {file!r}")
                return None
            fname = file_name or (os.path.basename(str(file)) if isinstance(file, str) else DEFAULT_FILE_NAMES[ft])
            if len(data) > CHUNK_THRESHOLD:
                return await self._upload_media_chunked(
                    data,
                    target_type,
                    target_id,
                    ft,
                    account_id=account_id,
                    file_name=fname,
                    return_result=return_result,
                )
            payload["file_data"] = base64.b64encode(data).decode("utf-8")
            payload["file_name"] = fname

        if target_type == "user":
            endpoint = f"/v2/users/{target_id}/files"
        elif target_type == "group":
            endpoint = f"/v2/groups/{target_id}/files"
        else:
            self.logger.error(f"媒体上传仅支持 user/group 目标，收到: {target_type}")
            return None

        result = await self._request("POST", endpoint, json_body=payload, account_id=account_id)

        # retcode 34100：平台不接受 URL 直传，回退为下载后走 file_data 上传
        if is_url and result.get("status") == "failed" and result.get("retcode") == 34100:
            data = await self._download_media_bytes(file)
            if data is None:
                return None
            fname = file_name or self._url_basename(file) or DEFAULT_FILE_NAMES[ft]
            if len(data) > CHUNK_THRESHOLD:
                return await self._upload_media_chunked(
                    data,
                    target_type,
                    target_id,
                    ft,
                    account_id=account_id,
                    file_name=fname,
                    return_result=return_result,
                )
            retry_payload: Dict[str, Any] = {
                "file_type": ft,
                "srv_send_msg": False,
                "file_data": base64.b64encode(data).decode("utf-8"),
                "file_name": fname,
            }
            result = await self._request("POST", endpoint, json_body=retry_payload, account_id=account_id)

        if result.get("status") != "ok":
            self.logger.error(f"上传媒体失败: {result.get('message')}")
            return result if return_result else None
        file_info = (result.get("data") or {}).get("file_info", "")
        if not file_info:
            self.logger.error("上传媒体响应缺少 file_info")
            return result if return_result else None
        return result if return_result else file_info

    async def _upload_media_chunked(
        self,
        data: bytes,
        target_type: str,
        target_id: str,
        file_type: int,
        *,
        account_id: Optional[str] = None,
        file_name: Optional[str] = None,
        return_result: bool = False,
    ) -> Optional[str] | dict:
        """大文件分片上传：upload_prepare → PUT 预签名分片 → upload_part_finish → 合并

        :param return_result: True 时返回最终标准响应（含 qqbot_raw），失败不再返回 None
        """
        seg = "users" if target_type == "user" else "groups"
        fname = file_name or DEFAULT_FILE_NAMES[file_type]
        prepare_body = {
            "file_type": file_type,
            "file_size": len(data),
            "file_name": fname,
            "md5": hashlib.md5(data).hexdigest(),
            "sha1": hashlib.sha1(data).hexdigest(),
            "md5_10m": hashlib.md5(data[: 10 * 1024 * 1024]).hexdigest(),
        }
        result = await self._request(
            "POST", f"/v2/{seg}/{target_id}/upload_prepare", json_body=prepare_body, account_id=account_id
        )
        if result.get("status") != "ok":
            self.logger.error(f"分片上传 prepare 失败: {result.get('message')}")
            return result if return_result else None
        prep = result.get("data") or {}
        upload_id = prep.get("upload_id", "")
        parts = prep.get("parts", []) or []
        if not upload_id or not parts:
            self.logger.error("分片上传 prepare 响应缺少 upload_id/parts")
            return result if return_result else None

        for part in parts:
            index = int(part.get("index", 0))
            presigned = part.get("presigned_url", "")
            block_size = int(part.get("block_size", 0)) or (len(data) // len(parts))
            chunk = data[index * block_size: (index + 1) * block_size] if block_size else data
            try:
                await client.put(
                    presigned,
                    data=chunk,
                    headers={"Content-Type": "application/octet-stream"},
                    timeout=120,
                )
            except (ClientError, Exception) as e:
                self.logger.error(f"分片 PUT 失败 (index={index}): {e}")
                return result if return_result else None
            finish_result = await self._request(
                "POST",
                f"/v2/{seg}/{target_id}/upload_part_finish",
                json_body={
                    "upload_id": upload_id,
                    "part_index": index,
                    "block_size": len(chunk),
                    "md5": hashlib.md5(chunk).hexdigest(),
                },
                account_id=account_id,
            )
            if finish_result.get("status") != "ok":
                self.logger.error(f"分片 finish 失败 (index={index}): {finish_result.get('message')}")
                return finish_result if return_result else None

        merge_result = await self._request(
            "POST",
            f"/v2/{seg}/{target_id}/files",
            json_body={"file_type": file_type, "srv_send_msg": False, "file_name": fname, "upload_id": upload_id},
            account_id=account_id,
        )
        if merge_result.get("status") != "ok":
            self.logger.error(f"分片合并失败: {merge_result.get('message')}")
            return merge_result if return_result else None
        file_info = (merge_result.get("data") or {}).get("file_info", "")
        if return_result:
            return merge_result
        return file_info or None

    # ==================== 请求操作（入群申请） ====================

    def _register_request(self, event: dict, account_name: str):
        request_id = str(event.get("request_id", ""))
        if not request_id:
            return
        now = _time.time()
        for k, c in list(self._pending_requests.items()):
            if now - c.get("ts", 0) > REQUEST_CTX_TTL:
                self._pending_requests.pop(k, None)
        self._pending_requests[request_id] = {
            "group_openid": event.get("qqbot_group_openid") or event.get("group_id", ""),
            "member_openid": event.get("qqbot_member_openid") or event.get("user_id", ""),
            "account_name": account_name,
            "ts": now,
        }
        self._trim_dict(self._pending_requests)

    async def _handle_group_join_request(
        self,
        request_id: Optional[str],
        approve: bool,
        *,
        comment: str = "",
        reject_reason: str = "",
        account_id: Optional[str] = None,
        **kwargs,
    ) -> dict:
        if not request_id:
            return self.make_error(retcode=34001, message="缺少 request_id")
        ctx = self._pending_requests.get(request_id)
        if not ctx:
            return self.make_error(retcode=34001, message=f"请求 {request_id} 不存在或已过期")
        if _time.time() - ctx.get("ts", 0) > REQUEST_CTX_TTL:
            self._pending_requests.pop(request_id, None)
            self.logger.warning(f"请求 {request_id} 上下文已过期，视同未留存")
            return self.make_error(retcode=34001, message=f"请求 {request_id} 不存在或已过期")
        group_openid = ctx.get("group_openid", "")
        member_openid = ctx.get("member_openid", "")
        if not group_openid or not member_openid:
            return self.make_error(retcode=34003, message="请求上下文缺少 group_openid/member_openid")
        body: Dict[str, Any] = {"op": "approve" if approve else "decline", "join_request_id": request_id}
        reason = reject_reason or comment or kwargs.get("comment", "")
        if not approve and reason:
            body["reject_reason"] = reason
        if kwargs.get("add_to_member_blacklist"):
            body["add_to_member_blacklist"] = True
        result = await self._request(
            "POST",
            f"/v2/groups/{group_openid}/approval_join_request/{member_openid}",
            json_body=body,
            account_id=account_id or ctx.get("account_name"),
        )
        if result.get("status") == "ok":
            self._pending_requests.pop(request_id, None)
        return result

    # ==================== 事件分发 ====================

    _NICKNAME_TTL = 12 * 3600
    _NICKNAME_NEG_TTL = 600

    def _ensure_nickname_cache(self):
        if not hasattr(self, "_nickname_cache"):
            self._nickname_cache: Dict[Tuple[str, str, str], Tuple[str, float, bool]] = {}
        return self._nickname_cache

    async def _fill_group_nickname(self, event: dict, payload: dict, account_name: str):
        """群消息发送者昵称补全（GET /v2/groups/{gid}/members/{mid}）"""
        group_id = str(payload.get("group_openid") or "")
        author = payload.get("author") or {}
        member_id = str(
            author.get("member_openid")
            or author.get("id")
            or event.get("user_id")
            or ""
        )
        if not group_id or not member_id:
            return
        cache = self._ensure_nickname_cache()
        key = (account_name, group_id, member_id)
        now = _time.time()
        hit = cache.get(key)
        if hit is not None:
            name, ts, ok = hit
            if now - ts < (self._NICKNAME_TTL if ok else self._NICKNAME_NEG_TTL):
                if ok and name:
                    event["user_nickname"] = name
                return
        result = await self._request(
            "GET",
            f"/v2/groups/{group_id}/members/{member_id}",
            account_id=account_name or None,
        )
        name = ""
        if isinstance(result, dict) and result.get("status") == "ok":
            data = result.get("data") or {}
            if isinstance(data, dict):
                name = str(data.get("username") or data.get("nick") or "")
        cache[key] = (name, now, bool(name))
        if name:
            event["user_nickname"] = name
            self._trim_dict(cache)
            self.logger.debug(f"群成员昵称已缓存: {member_id} -> {name}")

    async def _dispatch_event(self, payload: dict, raw_type: str, account_name: str = "") -> Optional[dict]:
        event = self.convert(payload, raw_type)
        if not event:
            return None
        self_info = event.setdefault("self", {})
        if account_name and "account_id" not in self_info:
            self_info["account_id"] = account_name

        event_type = event.get("type")
        if event_type == "message":
            # 群消息昵称补全：v2 群聊事件的 author 不携带昵称（官方隐私设计），
            # 经群成员资料接口惰性查询（缓存 12h / 失败负缓存 10min 防频控）
            if event.get("detail_type") == "group" and not event.get("user_nickname"):
                try:
                    await self._fill_group_nickname(event, payload, account_name)
                except Exception as e:
                    # 昵称补全失败不阻塞事件分发，事件按无昵称继续
                    self.logger.debug(f"账户 {account_name} 群昵称补全失败(软降级): {e}")
            self._store_event_msg_id(event)
            if event.get("detail_type") == "group":
                self._get_logger().debug(
                    f"[at检测] 群消息事件: raw_type={event.get('qqbot_raw_type')}, "
                    f"is_at={event.get('qqbot_is_at_message')}, "
                    f"self.user_id={self_info.get('user_id')!r}, "
                    f"mentions={[s.get('data', {}).get('user_id') for s in event.get('message', []) if s.get('type') == 'mention']}"
                )
        elif event_type == "request":
            self._register_request(event, account_name)
        if event_type == "unknown":
            self.logger.debug(f"收到未支持的事件: {event.get('qqbot_raw_type')}")

        await self.sdk.adapter.emit(event)
        return event

    def _store_event_msg_id(self, event: dict):
        detail_type = event.get("detail_type", "")
        msg_id = event.get("message_id", "")
        if not msg_id:
            return
        if detail_type == "group" and event.get("group_id"):
            self._pending_msg_ids[f"group:{event['group_id']}"] = msg_id
            self._message_targets[msg_id] = ("group", event["group_id"])
        elif detail_type == "private" and event.get("user_id"):
            self._pending_msg_ids[f"user:{event['user_id']}"] = msg_id
            if event.get("qqbot_raw_type") == "DIRECT_MESSAGE_CREATE" and event.get("qqbot_guild_id"):
                self._message_targets[msg_id] = ("dms", event["qqbot_guild_id"])
            else:
                self._message_targets[msg_id] = ("user", event["user_id"])
        elif detail_type == "channel" and event.get("channel_id"):
            self._pending_msg_ids[f"channel:{event['channel_id']}"] = msg_id
            self._message_targets[msg_id] = ("channel", event["channel_id"])
        self._trim_dict(self._pending_msg_ids)
        self._trim_dict(self._message_targets)

    @staticmethod
    def _trim_dict(d: dict, max_size: int = REGISTRY_MAX):
        while len(d) > max_size:
            try:
                d.pop(next(iter(d)))
            except StopIteration:
                break

    # ==================== 配置解析 ====================

    def _get_intents_value(self) -> int:
        raw = DEFAULT_INTENTS
        try:
            raw = self.cfg.intents
        except Exception as e:
            # 配置不可读时使用默认 intents
            self.logger.debug(f"读取 intents 配置失败(使用默认值): {e}")
        try:
            items = json.loads(raw) if isinstance(raw, str) else list(raw or [])
        except Exception as e:
            # intents 配置格式非法时回落默认值
            self.logger.warning(f"intents 配置解析失败(回落默认值): {e}")
            items = json.loads(DEFAULT_INTENTS)

        value = 0
        for item in items:
            if isinstance(item, str):
                name = item.strip().upper()
                if name in INTENT_BITS:
                    value |= 1 << INTENT_BITS[name]
                elif name.isdigit():
                    value |= 1 << int(name)
            elif isinstance(item, int) and 0 <= item <= 40:
                value |= 1 << item
        return value

    # ==================== 平台原生 API 方法族 ====================
    # ---------- 机器人 ----------

    async def get_me(self, account_id: Optional[str] = None) -> dict:
        """获取机器人信息（GET /users/@me）"""
        return await self._request("GET", "/users/@me", account_id=account_id)

    async def reply_interaction(self, interaction_id: str, code: int = 0, account_id: Optional[str] = None) -> dict:
        """回应按钮点击交互（PUT /interactions/{id}，code 0-5 为回执类型）"""
        return await self._request("PUT", f"/interactions/{interaction_id}", json_body={"code": code}, account_id=account_id)

    # ---------- 频道（Guild） ----------

    async def get_guilds(self, after: str = "", account_id: Optional[str] = None) -> dict:
        """获取自身加入的频道列表（单页，最多100）"""
        return await self._request("GET", "/users/@me/guilds", params={"after": after or "0"}, account_id=account_id)

    async def get_guild(self, guild_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/guilds/{guild_id}", account_id=account_id)

    async def mute_guild_all(self, guild_id: str, mute_seconds: str = "0", mute_end_timestamp: str = "", account_id: Optional[str] = None) -> dict:
        """全频道禁言/解除（mute_seconds="0" 解除）"""
        body = {"mute_seconds": str(mute_seconds)}
        if mute_end_timestamp:
            body["mute_end_timestamp"] = str(mute_end_timestamp)
        return await self._request("PUT", f"/guilds/{guild_id}/mute", json_body=body, account_id=account_id)

    async def get_guild_roles(self, guild_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/guilds/{guild_id}/roles", account_id=account_id)

    async def create_guild_role(self, guild_id: str, name: str = "", color: int = 0, hoist: int = 0, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "POST", f"/guilds/{guild_id}/roles", json_body={"name": name, "color": color, "hoist": hoist},
            account_id=account_id,
        )

    async def update_guild_role(self, guild_id: str, role_id: str, name: str = "", color: int = 0, hoist: int = 0, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "PATCH", f"/guilds/{guild_id}/roles/{role_id}",
            json_body={"name": name, "color": color, "hoist": hoist}, account_id=account_id,
        )

    async def delete_guild_role(self, guild_id: str, role_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/guilds/{guild_id}/roles/{role_id}", account_id=account_id)

    async def get_guild_api_permission(self, guild_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/guilds/{guild_id}/api_permission", account_id=account_id)

    async def demand_guild_api_permission(
        self, guild_id: str, channel_id: str, api_path: str, api_method: str, desc: str = "", account_id: Optional[str] = None
    ) -> dict:
        """申请接口调用权限"""
        body = {
            "channel_id": channel_id,
            "api_identify": {"path": api_path, "method": api_method},
            "desc": desc,
        }
        return await self._request("POST", f"/guilds/{guild_id}/api_permission/demand", json_body=body, account_id=account_id)

    # ---------- 子频道（Channel） ----------

    async def get_channels(self, guild_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/guilds/{guild_id}/channels", account_id=account_id)

    async def get_channel(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}", account_id=account_id)

    async def create_channel(
        self, guild_id: str, name: str, channel_type: int = 0, subtype: int = 0,
        position: Optional[int] = None, private_type: Optional[int] = None,
        private_user_ids: Optional[List[str]] = None, speak_permission: Optional[int] = None,
        account_id: Optional[str] = None,
    ) -> dict:
        body: Dict[str, Any] = {"name": name, "type": channel_type, "subtype": subtype}
        if position is not None:
            body["position"] = position
        if private_type is not None:
            body["private_type"] = private_type
        if private_user_ids:
            body["private_user_ids"] = private_user_ids
        if speak_permission is not None:
            body["speak_permission"] = speak_permission
        return await self._request("POST", f"/guilds/{guild_id}/channels", json_body=body, account_id=account_id)

    async def update_channel(self, channel_id: str, account_id: Optional[str] = None, **fields) -> dict:
        """修改子频道：支持 name / position / parent_id / private_type / speak_permission"""
        allowed = {k: v for k, v in fields.items() if k in ("name", "position", "parent_id", "private_type", "speak_permission")}
        return await self._request("PATCH", f"/channels/{channel_id}", json_body=allowed, account_id=account_id)

    async def delete_channel(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/channels/{channel_id}", account_id=account_id)

    async def get_channel_pins(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/pins", account_id=account_id)

    async def pin_message(self, channel_id: str, message_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("POST", f"/channels/{channel_id}/pins/{message_id}", account_id=account_id)

    async def unpin_message(self, channel_id: str, message_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/channels/{channel_id}/pins/{message_id}", account_id=account_id)

    # ---------- 频道成员 ----------

    async def get_guild_members(self, guild_id: str, after: str = "", limit: int = 100, account_id: Optional[str] = None) -> dict:
        """获取频道成员列表（单页）"""
        return await self._request(
            "GET", f"/guilds/{guild_id}/members",
            params={"after": after or "0", "limit": str(limit)}, account_id=account_id,
        )

    async def get_guild_member(self, guild_id: str, member_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/guilds/{guild_id}/members/{member_id}", account_id=account_id)

    async def mute_guild_members(
        self, guild_id: str, mute_seconds: str, user_ids: Optional[List[str]] = None,
        mute_end_timestamp: str = "", account_id: Optional[str] = None,
    ) -> dict:
        """频道批量禁言（user_ids 为空时全频道禁言）"""
        body: Dict[str, Any] = {"mute_seconds": str(mute_seconds)}
        if mute_end_timestamp:
            body["mute_end_timestamp"] = str(mute_end_timestamp)
        if user_ids:
            body["user_ids"] = user_ids
        return await self._request("PUT", f"/guilds/{guild_id}/mute", json_body=body, account_id=account_id)

    async def mute_guild_member(self, guild_id: str, member_id: str, mute_seconds: str, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "PUT", f"/guilds/{guild_id}/members/{member_id}/mute",
            json_body={"mute_seconds": str(mute_seconds)}, account_id=account_id,
        )

    async def add_guild_member_role(self, guild_id: str, member_id: str, role_id: str, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "PUT", f"/guilds/{guild_id}/members/{member_id}/roles/{role_id}",
            json_body={"id": channel_id}, account_id=account_id,
        )

    async def remove_guild_member_role(self, guild_id: str, member_id: str, role_id: str, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "DELETE", f"/guilds/{guild_id}/members/{member_id}/roles/{role_id}",
            json_body={"id": channel_id}, account_id=account_id,
        )

    async def kick_guild_member(
        self, guild_id: str, member_id: str, add_blacklist: bool = False, delete_message_days: int = -1,
        account_id: Optional[str] = None,
    ) -> dict:
        body = {"add_blacklist": add_blacklist, "delete_message_days": delete_message_days}
        return await self._request(
            "DELETE", f"/guilds/{guild_id}/members/{member_id}", json_body=body, account_id=account_id
        )

    # ---------- 权限 / 公告 ----------

    async def get_channel_role_permissions(self, channel_id: str, role_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/roles/{role_id}/permissions", account_id=account_id)

    async def update_channel_role_permissions(
        self, channel_id: str, role_id: str, add: str = "", remove: str = "", account_id: Optional[str] = None
    ) -> dict:
        body: Dict[str, str] = {}
        if add:
            body["add"] = add
        if remove:
            body["remove"] = remove
        return await self._request(
            "PUT", f"/channels/{channel_id}/roles/{role_id}/permissions", json_body=body, account_id=account_id
        )

    async def get_channel_member_permissions(self, channel_id: str, member_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/members/{member_id}/permissions", account_id=account_id)

    async def update_channel_member_permissions(
        self, channel_id: str, member_id: str, add: str = "", remove: str = "", account_id: Optional[str] = None
    ) -> dict:
        body: Dict[str, str] = {}
        if add:
            body["add"] = add
        if remove:
            body["remove"] = remove
        return await self._request(
            "PUT", f"/channels/{channel_id}/members/{member_id}/permissions", json_body=body, account_id=account_id
        )

    async def create_announce(self, guild_id: str, channel_id: str, message_id: str = "", account_id: Optional[str] = None) -> dict:
        """【已下线】创建频道公告（平台已下线该接口，调用预计由平台返回错误；保留签名兼容）"""
        self.logger.warning("create_announce: 频道公告创建接口已下线，调用预计失败")
        body = {"channel_id": channel_id}
        if message_id:
            body["message_id"] = message_id
        return await self._request("POST", f"/guilds/{guild_id}/announces", json_body=body, account_id=account_id)

    # ---------- 表态 ----------

    async def add_reaction(self, channel_id: str, message_id: str, emoji_type: int, emoji_id: str, account_id: Optional[str] = None) -> dict:
        """对消息表态（emoji_type: 1=系统表情 2=emoji）"""
        return await self._request(
            "PUT", f"/channels/{channel_id}/messages/{message_id}/reactions/{emoji_type}/{emoji_id}",
            account_id=account_id,
        )

    async def delete_reaction(self, channel_id: str, message_id: str, emoji_type: int, emoji_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "DELETE", f"/channels/{channel_id}/messages/{message_id}/reactions/{emoji_type}/{emoji_id}",
            account_id=account_id,
        )

    async def get_reaction_users(
        self, channel_id: str, message_id: str, emoji_type: int, emoji_id: str,
        cookie: str = "", limit: int = 20, account_id: Optional[str] = None,
    ) -> dict:
        params = {"limit": str(limit)}
        if cookie:
            params["cookie"] = cookie
        return await self._request(
            "GET", f"/channels/{channel_id}/messages/{message_id}/reactions/{emoji_type}/{emoji_id}",
            params=params, account_id=account_id,
        )

    # ---------- 日程 ----------

    async def get_schedules(self, channel_id: str, since: str = "", account_id: Optional[str] = None) -> dict:
        return await self._request(
            "GET", f"/channels/{channel_id}/schedules", params={"since": since} if since else None,
            account_id=account_id,
        )

    async def get_schedule(self, channel_id: str, schedule_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/schedules/{schedule_id}", account_id=account_id)

    async def create_schedule(self, channel_id: str, schedule: dict, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "POST", f"/channels/{channel_id}/schedules", json_body={"schedule": schedule}, account_id=account_id
        )

    async def update_schedule(self, channel_id: str, schedule_id: str, schedule: dict, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "PATCH", f"/channels/{channel_id}/schedules/{schedule_id}",
            json_body={"schedule": schedule}, account_id=account_id,
        )

    async def delete_schedule(self, channel_id: str, schedule_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/channels/{channel_id}/schedules/{schedule_id}", account_id=account_id)

    # ---------- 帖子（论坛，私域） ----------

    async def get_threads(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/threads", account_id=account_id)

    async def get_thread(self, channel_id: str, thread_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/threads/{thread_id}", account_id=account_id)

    async def publish_thread(self, channel_id: str, title: str, content: str, thread_format: int = 3, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "POST", f"/channels/{channel_id}/threads",
            json_body={"title": title, "content": content, "format": thread_format}, account_id=account_id,
        )

    async def delete_thread(self, channel_id: str, thread_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/channels/{channel_id}/threads/{thread_id}", account_id=account_id)

    # ---------- 音频 ----------

    async def control_audio(self, channel_id: str, audio_url: str = "", text: str = "", status: int = 2, account_id: Optional[str] = None) -> dict:
        """音频控制（status: 0=开始 1=暂停 2=停止 3=上麦）"""
        body: Dict[str, Any] = {"status": status}
        if audio_url:
            body["audio_url"] = audio_url
        if text:
            body["text"] = text
        return await self._request("POST", f"/channels/{channel_id}/audio", json_body=body, account_id=account_id)

    async def mic_online(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("PUT", f"/channels/{channel_id}/mic", account_id=account_id)

    async def mic_offline(self, channel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/channels/{channel_id}/mic", account_id=account_id)

    # ---------- 频道私信 ----------

    async def create_dms(self, recipient_id: str, source_guild_id: str, account_id: Optional[str] = None) -> dict:
        """创建频道私信会话，返回 {guild_id, channel_id}（guild_id 用于 Send.To("dms", guild_id)）"""
        body = {"recipient_id": recipient_id, "source_guild_id": source_guild_id}
        return await self._request("POST", "/users/@me/dms", json_body=body, account_id=account_id)

    async def get_channel_message(self, channel_id: str, message_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/channels/{channel_id}/messages/{message_id}", account_id=account_id)

    # ---------- 群管理（v2，部分接口仅白名单机器人开放） ----------

    async def get_group_info_raw(self, group_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/v2/groups/{group_id}/info", account_id=account_id)

    async def get_group_bot_state(self, group_id: str, account_id: Optional[str] = None) -> dict:
        """获取机器人在群内的状态（是否管理员/消息接收设置等，含 admin_permissions 权限快照）"""
        return await self._request("GET", f"/v2/groups/{group_id}/bot_state", account_id=account_id)

    async def get_group_announces(
        self, group_id: str, cursor: str = "", limit: int = 10, account_id: Optional[str] = None
    ) -> dict:
        """查询群公告列表（GET /v2/groups/{group_openid}/announces，游标分页）

        :param group_id: 群 openid
        :param cursor: 分页游标，首页传空
        :param limit: 单页数量（默认 10，最大 50）
        :return: 标准响应，data 含 announces（公告与入群须知合并列表）与 next_cursor
        """
        params: Dict[str, str] = {}
        if cursor:
            params["cursor"] = cursor
        if limit:
            params["limit"] = str(limit)
        return await self._request(
            "GET", f"/v2/groups/{group_id}/announces",
            params=params or None, account_id=account_id,
        )

    async def get_group_members(self, group_id: str, cursor: str = "", account_id: Optional[str] = None) -> dict:
        """获取群成员列表（单页，响应含 next_cursor）"""
        return await self._request(
            "GET", f"/v2/groups/{group_id}/members", params={"cursor": cursor} if cursor else None,
            account_id=account_id,
        )

    async def get_group_member(self, group_id: str, member_openid: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/v2/groups/{group_id}/members/{member_openid}", account_id=account_id)

    async def batch_remove_group_members(
        self, group_id: str, member_openids: List[str], add_to_blacklist: bool = False,
        account_id: Optional[str] = None,
    ) -> dict:
        """批量移出群成员"""
        body = {"member_openids": member_openids, "add_to_member_blacklist": add_to_blacklist}
        return await self._request("POST", f"/v2/groups/{group_id}/batch_remove_members", json_body=body, account_id=account_id)

    async def get_group_member_blacklist(self, group_id: str, cursor: str = "", limit: int = 20, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "GET", f"/v2/groups/{group_id}/member_blacklist",
            params={k: str(v) for k, v in {"cursor": cursor, "limit": limit}.items() if v},
            account_id=account_id,
        )

    async def update_group_member_blacklist(self, group_id: str, op: str, member_openids: List[str], account_id: Optional[str] = None) -> dict:
        """更新群黑名单（op: "add" / "del"）"""
        body = {"op": op, "member_openids": member_openids}
        return await self._request("POST", f"/v2/groups/{group_id}/member_blacklist", json_body=body, account_id=account_id)

    async def get_group_join_requests(self, group_id: str, cursor: str = "", limit: int = 20, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "GET", f"/v2/groups/{group_id}/join_request_list",
            params={k: str(v) for k, v in {"cursor": cursor, "limit": limit}.items() if v},
            account_id=account_id,
        )

    async def approve_group_join(
        self, group_id: str, member_openid: str, join_request_id: str = "",
        approve: bool = True, reject_reason: str = "", add_to_blacklist: bool = False,
        account_id: Optional[str] = None,
    ) -> dict:
        """审批入群申请（同意/拒绝，可附带拒绝理由）"""
        body: Dict[str, Any] = {"op": "approve" if approve else "decline"}
        if join_request_id:
            body["join_request_id"] = join_request_id
        if not approve and reject_reason:
            body["reject_reason"] = reject_reason
        if add_to_blacklist:
            body["add_to_member_blacklist"] = True
        return await self._request(
            "POST", f"/v2/groups/{group_id}/approval_join_request/{member_openid}",
            json_body=body, account_id=account_id,
        )

    async def get_group_restrict_setting(self, group_id: str, account_id: Optional[str] = None) -> dict:
        """获取群禁言设置（全局规则+成员状态）"""
        return await self._request("GET", f"/v2/groups/{group_id}/restrict_chat_setting", account_id=account_id)

    async def set_group_restrict(
        self, group_id: str, members: List[dict], account_id: Optional[str] = None
    ) -> dict:
        """设置群成员禁言

        :param members: [{"op": "add"/"update"/"del", "member_openid": "...", "mute_expire_at": 秒级时间戳(可选)}]
        """
        return await self._request(
            "POST", f"/v2/groups/{group_id}/restrict_chat_setting", json_body={"members": members},
            account_id=account_id,
        )

    async def get_join_approval_strategies(self, cursor: str = "", limit: int = 20, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "GET", "/v2/groups/join_approval_strategy",
            params={k: str(v) for k, v in {"cursor": cursor, "limit": limit}.items() if v},
            account_id=account_id,
        )

    async def create_join_approval_strategy(self, strategy: dict, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "POST", "/v2/groups/join_approval_strategy", json_body=strategy, account_id=account_id
        )

    async def update_join_approval_strategy(self, strategy_id: str, account_id: Optional[str] = None, **fields) -> dict:
        return await self._request(
            "PATCH", f"/v2/groups/join_approval_strategy/{strategy_id}", json_body=fields, account_id=account_id
        )

    async def delete_join_approval_strategy(self, strategy_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/v2/groups/join_approval_strategy/{strategy_id}", account_id=account_id)

    async def execute_join_approval_strategy(self, strategy_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request(
            "POST", f"/v2/groups/join_approval_strategy/{strategy_id}/execute", account_id=account_id
        )

    async def update_join_approval_strategy_whitelist(
        self, strategy_id: str, op: str, whitelist_users: List[str], account_id: Optional[str] = None
    ) -> dict:
        body = {"op": op, "whitelist_users": whitelist_users}
        return await self._request(
            "POST", f"/v2/groups/join_approval_strategy/{strategy_id}/whitelist_users",
            json_body=body, account_id=account_id,
        )

    # ---------- 自定义菜单与指令面板 ----------

    async def get_custom_menu(self, account_id: Optional[str] = None) -> dict:
        """查询全局自定义菜单（仅 C2C 单聊生效）"""
        return await self._request("GET", "/v2/menu", account_id=account_id)

    async def update_custom_menu(self, items: List[dict], account_id: Optional[str] = None) -> dict:
        """覆盖式修改全局自定义菜单

        :param items: 菜单项列表，类型 switch / send_message / link / menu（子菜单最多5项不可嵌套）
        """
        return await self._request("PUT", "/v2/menu", json_body={"menu": {"items": items}}, account_id=account_id)

    async def get_command_panels(self, scope: str, cursor: str = "", limit: int = 20, account_id: Optional[str] = None) -> dict:
        """查询指令面板列表（scope: "c2c" / "group" / "channel" / "dm"）"""
        params: Dict[str, str] = {"scope": scope, "limit": str(limit)}
        if cursor:
            params["cursor"] = cursor
        return await self._request("GET", "/v2/panels", params=params, account_id=account_id)

    async def create_command_panel(
        self, scope: str, items: List[dict], remark: str = "", target_type: str = "all",
        user_openids: Optional[List[str]] = None, group_openids: Optional[List[str]] = None,
        account_id: Optional[str] = None,
    ) -> dict:
        """创建指令面板（每机器人最多20个；channel/dm 仅支持 target_type="all"）

        :param items: 面板项列表（command / link，链接必须 https:// 开头）
        """
        panel: Dict[str, Any] = {"items": items}
        if remark:
            panel["remark"] = remark
        body: Dict[str, Any] = {"scope": scope, "panel": panel, "target_type": target_type}
        if user_openids:
            body["user_openids"] = user_openids
        if group_openids:
            body["group_openids"] = group_openids
        return await self._request("POST", "/v2/panels", json_body=body, account_id=account_id)

    async def get_command_panel(self, panel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("GET", f"/v2/panels/{panel_id}", account_id=account_id)

    async def update_command_panel(self, panel_id: str, items: List[dict], remark: str = "", account_id: Optional[str] = None) -> dict:
        panel: Dict[str, Any] = {"items": items}
        if remark:
            panel["remark"] = remark
        return await self._request("PUT", f"/v2/panels/{panel_id}", json_body={"panel": panel}, account_id=account_id)

    async def delete_command_panel(self, panel_id: str, account_id: Optional[str] = None) -> dict:
        return await self._request("DELETE", f"/v2/panels/{panel_id}", account_id=account_id)

    async def update_command_panel_targets(
        self, panel_id: str, op: str, user_openids: Optional[List[str]] = None,
        group_openids: Optional[List[str]] = None, account_id: Optional[str] = None,
    ) -> dict:
        """增删面板关联对象（仅 c2c/group 且 target_type="specific" 的面板）"""
        body: Dict[str, Any] = {"op": op}
        if user_openids:
            body["user_openids"] = user_openids
        if group_openids:
            body["group_openids"] = group_openids
        return await self._request("PUT", f"/v2/panels/{panel_id}/target", json_body=body, account_id=account_id)
