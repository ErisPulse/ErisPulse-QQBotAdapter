[English](README.en.md) | 简体中文 | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-QQBotAdapter" />

# ErisPulse-QQBotAdapter

**Адаптер ErisPulse для официального QQ-бота — группы, ЛС и каналы**

<p>
  <a href="https://pypi.org/project/ErisPulse-QQBotAdapter/"><img src="https://img.shields.io/pypi/v/ErisPulse-QQBotAdapter?style=for-the-badge&logo=pypi&logoColor=white" alt="PyPI"></a>
  <a href="https://pypi.org/project/ErisPulse-QQBotAdapter/"><img src="https://img.shields.io/badge/Python-3.10+-FFD43B?style=for-the-badge&logo=python&logoColor=blue" alt="Python"></a>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## Features

- **Dual connection modes** — WebSocket long-connection or Webhook HTTP callback (Ed25519 signature verification)
- **Multi-account** — independent connections and token management per account; `Using()` to switch, `event.reply()` auto-routes
- **Full scene coverage** — groups, DMs (C2C) and channels; rich media, menus, schedules, posts, reactions, chunked uploads
- **OneBot12 standard actions** — `Api.get_group_info()`, `Api.delete_message()` and friends, portable across platforms
- **Request handling** — group join requests (`GROUP_JOIN_REQUEST`) standardized with `accept()/reject()`
- **Streaming replies** — streamed output in DMs (`stream_messages`)
- **v5.0** — aligned with the latest official API: unified `api.bot.qq.com` domain, `X-Union-Appid` header, sandbox deprecated

## Install

```bash
epsdk install QQBotAdapter
```

## Links

- [ErisPulse main repo](https://github.com/ErisPulse/ErisPulse)
- [Module development guide](https://www.erisdev.com/#docs/developer-guide/README.md)

> The full documentation (configuration tables, event mappings, API reference) is in Chinese: switch to **简体中文** above.

## License

MIT
