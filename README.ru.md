[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-QQBotAdapter" />

# ErisPulse-QQBotAdapter

**Адаптер официального бота QQ ErisPulse — группа / личные / канал**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## Обзор

QQBotAdapter — адаптер протокола официального бота QQ на архитектуре [ErisPulse](https://github.com/ErisPulse/ErisPulse/). Охватывает групповые, личные и канальные сценарии с единой обработкой событий и интерфейсами операций с сообщениями.

**Основные изменения v5.0:**
- Соответствие последнему официальному API: единый домен `api.bot.qq.com`, новый заголовок `X-Union-Appid`, sandbox упразднён
- **Два режима доступа**: постоянное WebSocket-соединение / HTTP-колбэк Webhook (проверка подписи Ed25519)
- **Параллельные аккаунты**: независимое соединение и управление token для каждого аккаунта, гибкое переключение через `Using()`
- **Стандартные Api-действия OneBot12**: кроссплатформенные единые вызовы, например `Api.get_group_info()` / `Api.delete_message()`
- **Операции запросов**: стандартизованное одобрение `accept()/reject()` заявок на вступление в группу (GROUP_JOIN_REQUEST)
- **Потоковые сообщения**: потоковый вывод в личном чате (stream_messages)
- Полные семейства методов API платформы: управление группами, панели меню, расписания, треды, реакции, фрагментированная загрузка и т.д.

## Сопоставление нативных событий платформы

| Официальное имя события | Имя события адаптера |
|--------------|----------------|
| C2C_MESSAGE_CREATE | private_message |
| GROUP_AT_MESSAGE_CREATE | group_message |
| GROUP_MESSAGE_CREATE | group_message (не-@ сообщение группы; требует включённого в консоли права получения всех сообщений) |
| AT_MESSAGE_CREATE | channel_message |
| MESSAGE_CREATE | channel_message |
| DIRECT_MESSAGE_CREATE | direct_message |
| FRIEND_ADD | friend_add |
| FRIEND_DEL | friend_del |
| GROUP_ADD_ROBOT | group_add |
| GROUP_DEL_ROBOT | group_del |
| GROUP_MSG_REJECT | group_block (упразднено, объединено в GROUP_BOT_RECV_SCOPE_CHANGE) |
| GROUP_MSG_RECEIVE | group_allow (упразднено, объединено в GROUP_BOT_RECV_SCOPE_CHANGE) |
| GROUP_BOT_RECV_SCOPE_CHANGE | qqbot_group_recv_scope_change (новое в v5.5.0) |
| GROUP_BOT_PROACTIVE_MSG_CHANGE | qqbot_group_proactive_msg_change (новое в v5.5.0) |
| GROUP_BOT_PERMISSION_CHANGE | qqbot_group_bot_permission_change (новое в v5.5.0) |
| C2C_MSG_REJECT | private_block |
| C2C_MSG_RECEIVE | private_allow |
| GROUP_MEMBER_ADD | group_member_add (новое в v5) |
| GROUP_MEMBER_REMOVE | group_member_remove (новое в v5) |
| GROUP_MEMBER_ROLE_CHANGE | qqbot_group_member_role_change (новое в v5.5.0) |
| GROUP_JOIN_REQUEST | group_join_request (новое в v5, событие request) |
| GUILD_MEMBER_ADD | guild_member_add |
| GUILD_MEMBER_UPDATE | guild_member_update |
| GUILD_MEMBER_REMOVE | guild_member_remove |
| INTERACTION_CREATE | interaction |
| MESSAGE_AUDIT_PASS | audit_pass |
| MESSAGE_AUDIT_REJECT | audit_reject |

Это действует только при использовании `sdk.adapter.qqbot.on()`; можно также получать информацию через стандартные события OneBot12 (`sdk.adapter.on`).

### Стандартные типы событий OneBot12

| Тип события | detail_type | Описание |
|----------|-------------|------|
| Событие сообщения (личное) | private | Личное сообщение от пользователя |
| Событие сообщения (группа) | group | Сообщение в группе (@ или не-@) |
| Событие сообщения (канал) | channel | Сообщение в канале |
| Событие запроса (вступление в группу) | group | **type=request**, содержит request_id, поддерживает одобрение |
| Добавление/удаление друга | friend_add / friend_del | Пользователь добавляет/удаляет бота из друзей |
| Добавление/удаление группы | group_increase / group_decrease | Группа добавляет/удаляет бота |
| Блокировка/разрешение сообщений группы | group_block / group_allow | Группа отклоняет/разрешает сообщения бота (упразднено, см. qqbot_group_recv_scope_change) |
| Переключение активных сообщений бота в группе | qqbot_group_proactive_msg_change | Владелец/администратор переключает активные сообщения (новое в v5.5.0) |
| Изменение области получения сообщений ботом | qqbot_group_recv_scope_change | Заменяет group_block / group_allow (новое в v5.5.0) |
| Изменение прав администратора бота в группе | qqbot_group_bot_permission_change | Изменение пунктов прав (новое в v5.5.0) |
| Изменение роли участника группы | qqbot_group_member_role_change | Назначение/снятие администратора и т.п. (новое в v5.5.0) |
| Блокировка/разрешение личных | private_block / private_allow | Пользователь отклоняет/разрешает личный чат с ботом |
| Добавление/удаление участника группы | group_member_increase / group_member_decrease | Изменения участников **группы** (новое в v5) |
| Добавление/обновление/удаление участника канала | guild_member_increase / guild_member_update / guild_member_decrease | Изменения участников **канала** |
| Создание/обновление/удаление гильдии | guild_create / guild_update / guild_delete | Изменения гильдии |
| Создание/обновление/удаление канала | channel_create / channel_update / channel_delete | Изменения подканалов |
| Вход/выход аудиоканала | qqbot_channel_enter / qqbot_channel_exit | Пользователь входит/выходит из аудио-подканала (новое в v5) |
| Событие взаимодействия QQBot | qqbot_interaction | Взаимодействия, например нажатия кнопок |
| Прохождение/отклонение модерации QQBot | qqbot_audit_pass / qqbot_audit_reject | Результат модерации сообщения |
| Добавление/удаление реакции QQBot | qqbot_reaction_add / qqbot_reaction_remove | Реакции на сообщение |
| Начало/завершение аудио QQBot | qqbot_audio_start / qqbot_audio_finish | Воспроизведение аудио |
| Удаление сообщения QQBot | qqbot_message_delete | Сообщение удалено |
| События форума QQBot | qqbot_forum_* | Главная тема/пост/ответ/модерация форума (приватная область) |

---

## Примеры отправки сообщений

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# Отправка текстового сообщения
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# Отправка сообщения с @ (@ участника в группе отправляется как markdown-сообщение: QQ отображает @ только в markdown)
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@вы")
await qqbot.Send.To("group", group_openid).AtAll().Text("Объявление")

# Отправка ответа (пассивный ответ)
await qqbot.Send.To("group", group_openid).Reply("msg_id").Text("Текст ответа")

# Отправка изображения (URL / локальный путь / бинарные данные; свыше 5 МБ — автоматическая фрагментированная загрузка)
await qqbot.Send.To("group", group_openid).Image("https://example.com/image.png")

# Отправка Markdown (нативный / шаблон)
await qqbot.Send.To("group", group_openid).Markdown("# Заголовок\n- Элемент списка")
await qqbot.Send.To("user", user_openid).Markdown(template_id=1, kv=[{"key": "title", "value": "Уведомление"}])

# Отправка шаблонного сообщения Ark
await qqbot.Send.To("user", user_openid).Ark(template_id=1, kv=[{"key": "title", "value": "Заголовок"}])

# Отправка сообщения Embed (канал)
await qqbot.Send.To("channel", channel_id).Embed({"title": "Заголовок", "content": "Содержимое"})

# Отправка сообщения с клавиатурой (автоматически тип markdown с bot_appid)
keyboard = {"content": {"rows": [[{"label": "Подтвердить", "type": 2, "data": "confirm"}]]}}
await qqbot.Send.To("group", group_openid).Keyboard(keyboard).Text("Выберите")

# Потоковое сообщение (личный чат)
await qqbot.Send.To("user", user_openid).Stream("Текст ответа")

# Несколько аккаунтов
await qqbot.Send.Using("account2").To("group", group_openid).Text("От второго бота")

# Отправка сообщения формата OneBot12 через Raw_ob12
message = [
    {"type": "text", "data": {"text": "Первая строка"}},
    {"type": "image", "data": {"file": "https://example.com/img.jpg"}},
]
await qqbot.Send.To("group", group_openid).Raw_ob12(message)
```

---

## Стандартные Api-действия и операции запросов (новое в v5)

```python
# Стандартные Api-действия OneBot12 (кроссплатформенные единые вызовы)
result = await qqbot.Api.get_self_info()                     # Информация о боте
result = await qqbot.Api.get_group_info(group_openid)        # Информация о группе
result = await qqbot.Api.get_group_member_list(group_openid) # Список участников группы (автопагинация)
result = await qqbot.Api.get_guild_list()                    # Список гильдий
result = await qqbot.Api.get_channel_list(guild_id)          # Список каналов
await qqbot.Api.delete_message(message_id)                   # Отзыв сообщения (автомаршрутизация эндпоинта)
result = await qqbot.Api.get_status()                        # Статус работы

# Операция запроса: одобрение вступления в группу
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join(event):
    if event.get("platform") == "qqbot":
        await event.approve()                     # Одобрить
        # await event.reject(comment="причина")      # Отклонить
```

---

### Конфигурация

При первом запуске конфигурация по умолчанию создаётся автоматически.

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 25]"                  # Подписанные intents событий (минимальные права по умолчанию: базовые каналы + групповые/личные сообщения; визуальный выбор в Dashboard)

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                  # ID приложения бота QQ (обязательно)
secret = "YOUR_CLIENT_SECRET"         # Клиентский секрет бота QQ (обязательно)
mode = "websocket"                    # websocket / webhook
webhook_path = "/webhook"             # Действует при mode=webhook (в Dashboard отображается только для режима webhook)
bot_id = ""                           # Пусто — автоматическое получение (можно задать вручную для targeting Using())
enabled = true
```

**Описание параметров:**
- `appid` / `secret`: получают на [QQ Open Platform](https://q.qq.com/) (обязательно)
- `mode`: способ получения событий, `websocket` (по умолчанию, постоянное соединение) или `webhook` (HTTP-колбэк + проверка Ed25519)
- `intents`: подписка на события, минимальные права по умолчанию `[0, 25]`. **Подписывайтесь только на включённые для бота права** — подписка на невключённый intent отклоняется шлюзом (op 9 недействительная сессия; адаптер автоматически понижает до минимальных прав и логирует). Частые биты: `0` гильдии / `9,30` сообщения гильдии (9 — приватная область) / `12` ЛС гильдии / `24` участники группы / `25` группа и C2C (нужна групповая возможность) / `26` взаимодействие / `27` модерация (приватная область)
- `gateway_url`: адрес WebSocket-шлюза; если пусто, получается динамически через `/gateway/bot` (поддержка прокси/приватного развёртывания)
- `api_base_url`: корневой адрес OpenAPI, по умолчанию `https://api.bot.qq.com`
- Несколько аккаунтов: добавьте несколько аккаунтов в `accounts` для параллельного доступа (режимы websocket/webhook можно смешивать)

> **Критическое изменение v5**: официальный API теперь единообразно использует `api.bot.qq.com`; конфигурация `sandbox` упразднена (автоматически мигрирует и игнорируется); старая плоская конфигурация автоматически мигрирует в `accounts.default`.

---

## Специфичные возможности платформы QQBot

Специфичные возможности платформы (система openid, система гильдий, API управления группами, панели меню, потоковые сообщения, модерация сообщений, события взаимодействия, доступ Webhook) описаны в [документе возможностей платформы QQBot](platform-features.md).

Подробное сопоставление преобразования событий см. в [документе сопоставления](CoverToOnebot12.md).

## Примеры прослушивания событий

### Использование модуля Event (рекомендуется)

```python
from ErisPulse.Core.Event import message, notice, request

# @ сообщение (срабатывает при @боте в группе; адаптер автоматически внедряет сегмент mention бота)
@message.on_at_message()
async def handle_at(event):
    if event["platform"] == "qqbot":
        text = event.get_text()
        if text == "отметка":
            await event.reply("Отмечено")

@message.on_message()
async def handle_message(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "private":
            pass  # Обработка личного сообщения
        elif detail_type == "group":
            pass  # Обработка группового сообщения
        elif detail_type == "channel":
            pass  # Обработка сообщения канала

@notice.on_notice()
async def handle_notice(event):
    if event["platform"] == "qqbot":
        detail_type = event["detail_type"]
        if detail_type == "qqbot_interaction":
            button_id = event.get("qqbot_button_id", "")

@request.on_request()
async def handle_request(event):
    if event["platform"] == "qqbot":
        await event.approve()  # Автоодобрение заявки на вступление
```

### Использование нативных событий платформы

```python
qqbot = sdk.adapter.get("qqbot")

@qqbot.on("C2C_MESSAGE_CREATE")
async def handle_private_message(data):
    pass

@qqbot.on("GROUP_JOIN_REQUEST")
async def handle_join_request(data):
    pass
```

### Использование стандартных событий OneBot12

```python
@sdk.adapter.on("message")
async def handle_message(event):
    if event["platform"] == "qqbot":
        bot_id = event["self"]["user_id"]
        print(f"Сообщение от бота: {bot_id}")
```

## Примечания:

1. Зарегистрируйте все обработчики до вызова `startup()`
2. QQBot использует систему openid вместо номеров QQ; идентификаторы пользователей и групп — строки openid
3. По умолчанию групповые сообщения приходят только когда пользователь @ бота (`GROUP_AT_MESSAGE_CREATE`); для получения всех групповых сообщений включите право в консоли бота [QQ Open Platform](https://q.qq.com/) (без API); не-@ сообщения тогда приходят как `GROUP_MESSAGE_CREATE`
4. **Поддержка обнаружения @**: адаптер разбирает оба маркера `<@openid>`/`<qqbot-at-user>` и внедряет/нормализует сегмент mention бота, поэтому `on_at_message()`/`event.is_at_message()` работают напрямую; он также запоминает openid бота в каждой группе, поэтому @ сообщения в `GROUP_MESSAGE_CREATE` распознаются в режиме получения всех
5. Отправленные сообщения могут требовать модерации; результат уведомляется событиями `qqbot_audit_pass`/`qqbot_audit_reject`
6. Медиафайлы (изображения, видео и т.д.) загружаются и отправляются через file_info; поддерживаются URL, локальный путь и бинарные данные; свыше 5 МБ — автоматическая фрагментированная загрузка
7. При выходе вызывайте `shutdown()` для освобождения ресурсов
8. access_token действителен 7200 секунд; адаптер обновляет его за 45 секунд до истечения
9. Некоторые API управления группами (список участников, одобрение вступления и т.д.) доступны только ботам из белого списка

---

### Ссылки

- [Основной репозиторий ErisPulse](https://github.com/ErisPulse/ErisPulse/)
- [Официальная документация QQBot](https://bot.q.qq.com/wiki/)
- [Руководство разработчика модулей](https://www.erisdev.com/#docs/developer-guide/README.md)
