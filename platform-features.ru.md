[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Возможности платформы QQBot

QQBotAdapter построен на протоколе официального бота QQ (QQ OpenAPI). Объединяет групповые, личные и канальные сценарии, предоставляя стандартные события OneBot12, стандартные Api-действия и интерфейсы операций запросов.

---

## Информация о документе

- Версия модуля: 5.5.1
- Сопровождающий: ErisPulse
- Обновлено: 2026-12-26

## Общие сведения

- Платформа: API разработки официального бота QQ, поддержка групповых, личных и канальных сценариев
- Имя адаптера: QQBotAdapter
- Подключение: **постоянное WebSocket-соединение** (по умолчанию) или **HTTP-колбэк Webhook** (настройка по аккаунту, проверка Ed25519)
- Аутентификация: appId + clientSecret для получения access_token (7200 с, автообновление за 45 с)
- Корень API: `https://api.bot.qq.com` (единый официальный домен с v5; sandbox упразднён)
- Совместимость с OneBot12: полное покрытие отправки/получения сообщений, событий, **стандартных Api-действий** и **операций запросов**
- Несколько аккаунтов: поддерживается; любые аккаунты в `accounts` работают параллельно (режимы websocket/webhook можно смешивать)

## Синхронизация с официальной документацией v5.5.0

- Автоподсказки (`suggest_prompt`): текстовые/Markdown сообщения личного чата и потоковые сообщения (не более 3 подсказок, каждая ≤20 китайских символов, не пустая): `Send.To("user", uid).Suggest([...]).Text(...)`, `Markdown(..., suggest_prompt=[...])`, `Stream(..., suggest_prompt=[...])`, `stream_message(..., suggest_prompt=[...])`.
- Обработка ошибок и повторов: ошибка определяется по `err_code` (совместимо со старым `code`); автоматически повторяются только `50000000~59999999` (внутренние ошибки сервера) и `40011027` (обновление токена и повтор), с экспоненциальной задержкой, джиттером и лимитом попыток; остальные ошибки не повторяются, исходный ответ сохраняется в `qqbot_raw`.
- Новые групповые события: `GROUP_BOT_PROACTIVE_MSG_CHANGE`, `GROUP_BOT_RECV_SCOPE_CHANGE`, `GROUP_BOT_PERMISSION_CHANGE`, `GROUP_MEMBER_ROLE_CHANGE` (intent 25) → detail_type `qqbot_group_proactive_msg_change`, `qqbot_group_recv_scope_change`, `qqbot_group_bot_permission_change`, `qqbot_group_member_role_change`; `GROUP_MSG_RECEIVE` / `GROUP_MSG_REJECT` упразднены и объединены в `GROUP_BOT_RECV_SCOPE_CHANGE` (старый маппинг сохранён); пассивный ответ по `event_id` группового сообщения поддерживает `GROUP_BOT_RECV_SCOPE_CHANGE`.
- Список объявлений группы: `get_group_announces(group_openid, cursor="", limit=10)` (GET /v2/groups/{group_openid}/announces, курсорная пагинация, объявления и правила вступления).
- Поля группы: `Api.get_group_info` дополнен `qqbot_owner_openid` / `qqbot_owner_union_openid`; `get_group_bot_state` передаёт `admin_permissions` без изменений.
- Упразднено: эндпоинт `create_announce` для объявлений канала отключён (сигнатура сохранена, при вызове пишется warning).
- Личный ответ на групповое сообщение: `Send.To("user", sender_openid).Reply(group_msg_id)` передаёт групповой `msg_id` (нужна дружба, общий лимит с групповым ответом).

## Синхронизация с официальной документацией v5.4.0

- Поля событий: групповые/C2C-сообщения дополнены `member_nickname`, `avatar`, `union_openid`, `union_group_openid`, `member_role` (маппинг в стандартный `role`).
- Структурированные карточки и цитаты: `ark_data` → сегмент `qqbot_ark` (включая `ark_type=picture`); `msg_elements` → сегмент `qqbot_quote`.
- Отправка rich-media карточек: `Send.Card(title, description, url, pic_url)` (`msg_type=8`).
- Информация о пользователе: стандартный `get_user_info(user_id)` (GET /v2/users/{openid}/info).
- Управление материалами: `Api.media_prepare/complete/list/delete`, `Api.upload_markdown_image()`.
- Ссылка для приглашения: `Api.generate_url_link(callback_data)`.
- Параметры отправки: Markdown `force_verify_image_resource`; C2C `Send.Wakeup()` (`is_wakeup`).

## Конфигурация

```toml
# config.toml
[QQBot_Adapter]
intents = "[0, 9, 12, 25, 26, 27]"   # Глобально: подписанные intents событий (JSON-массив, поддерживаются имена событий)

[QQBot_Adapter.accounts.default]
appid = "YOUR_APPID"                 # ID приложения бота QQ (обязательно)
secret = "YOUR_CLIENT_SECRET"        # Клиентский секрет бота QQ (обязательно)
mode = "websocket"                   # Способ получения событий: websocket / webhook
bot_id = ""                          # ID бота (пусто — автополучение; можно задать вручную для targeting Using())
gateway_url = ""                     # Адрес WebSocket-шлюза (пусто: динамически через /gateway/bot)
api_base_url = "https://api.bot.qq.com"  # Корневой адрес API (настраивается для прокси)
access_token_url = ""                # Пользовательский эндпоинт token (пусто: официальный эндпоинт)
webhook_path = "/webhook"            # Путь колбэка Webhook (действует при mode=webhook)
enabled = true
```

**Критические изменения v5:**
- Поле `sandbox` упразднено: официальный API единообразно использует `api.bot.qq.com`; sandbox в старой конфигурации автоматически мигрирует и игнорируется (выводится предупреждение)
- Старая плоская конфигурация (appid/secret прямо в `[QQBot_Adapter]`) автоматически мигрирует в `accounts.default`
- Фреймворк — **мягкая зависимость**: установка адаптера не тянет версию фреймворка; runtime проверяет `ErisPulse>=2.7.1` и подсказывает

**Описание intents (поддерживается номер бита или имя события):**

| Бит | Имя события | Описание |
|----|--------|------|
| 0 | GUILDS | Изменения гильдии |
| 1 | GUILD_MEMBERS | Изменения участников гильдии |
| 9 | GUILD_MESSAGES | Сообщения гильдии (приватная область требует модерации) |
| 10 | GUILD_MESSAGE_REACTIONS | Реакции на сообщения гильдии |
| 12 | DIRECT_MESSAGE | ЛС гильдии |
| 24 | GROUP_MEMBER | Изменения участников группы (**новое в v5**) |
| 25 | GROUP_AND_C2C_EVENT | Групповые @ сообщения и личные сообщения |
| 26 | INTERACTION | События взаимодействия (кнопки и т.п.) |
| 27 | MESSAGE_AUDIT | События модерации сообщений |
| 28 | FORUMS_EVENT | События форума (только приватная область) |
| 29 | AUDIO_ACTION | Аудио-действия |
| 30 | PUBLIC_GUILD_MESSAGES | Сообщения гильдии (публичная область) |

```toml
# Обе формы записи эквивалентны
intents = "[0, 9, 12, 25, 26, 27]"
intents = '["GUILDS", "GUILD_MESSAGES", "DIRECT_MESSAGE", "GROUP_AND_C2C_EVENT", "INTERACTION", "MESSAGE_AUDIT"]'
```

## Выравнивание по стандарту

Этот раздел описывает соответствие адаптера спецификациям стандартизации ErisPulse. Подробности см. в документах SDK «Спецификация операций запросов» (`docs/zh-CN/standards/request-action-spec.md`) и «Спецификация ответа API» (`docs/zh-CN/standards/api-response.md`).

### Нормализация кодов ошибок (5.3.x)

- **Ошибки платформы унифицированы в 34100**: при ошибке официального API QQ возвращается `retcode=34100`; исходный ответ (включая официальные `code`/`message`) сохраняется в `qqbot_raw` (сбои загрузки медиа также используют 34100)
- **Неизвестные коды нормализуются (намеренно)**: коды ошибок без опубликованной семантики (например, `49001`) также нормализуются в `retcode=34100` без локального семантического сопоставления; вызывающая сторона определяет конкретную ошибку по `qqbot_raw.code`
- **Информационные коды считаются успехом**: официальные коды-уведомления `304023` / `304024` трактуются как предупреждения и возвращают успешный ответ (`retcode=0`); исходный ответ сохраняется в `qqbot_raw`
- **Таймаут 33001**: таймауты вызова API возвращают `retcode=33001` (прежний 32000 больше не используется)
- **Отсутствие контекста отзыва 10003**: `delete_message` возвращает `retcode=10003` (ошибка параметра), если контекст принадлежности сообщения не найден
- **Семейство запросов сохраняет 34001/34003**: несуществующий или истёкший запрос возвращает `34001`; контекст запроса без параметров маршрутизации возвращает `34003`

| retcode | Описание |
|---------|------|
| 0 | Успех |
| 10001 | Отсутствует параметр / пустой эндпоинт |
| 10002 | Неподдерживаемое действие |
| 10003 | Ошибки параметров: неопределимая цель/аккаунт отправки, отсутствие контекста отзыва и т.п. |
| 33000 | Сетевое исключение / исключение вызова API |
| 33001 | Таймаут запроса |
| 34001 | Запрос не существует или истёк (Request DSL) |
| 34003 | В контексте запроса нет параметров маршрутизации (Request DSL) |
| 34100 | Бизнес-ошибка платформы (исходный ответ и официальный code в `qqbot_raw`) |

### Обработка ошибок и стратегия повторов (5.5.0)

- Ошибка определяется по `err_code` (совместимо со старым `code`); ошибки нормализуются в `retcode=34100`, исходный ответ сохраняется в `qqbot_raw`.
- Автоповтор только для `50000000~59999999` (внутренние ошибки сервера: экспоненциальная задержка от 1s, максимум 8s, джиттер ≤0.5s, не более 2 повторов через `API_RETRY_TIMES`) и `40011027` (недействительный/истёкший AccessToken: обновление токена и повтор, засчитывается в лимит).
- Остальные ошибки не повторяются; при повторе используется то же тело запроса, чтобы сохранить идемпотентность `msg_id`+`msg_seq`.

### Именование событий уведомлений (5.3.x)

События уведомлений о добавлении/удалении друга используют единое стандартное именование:

| Официальное событие | detail_type после преобразования | Описание |
|----------|-------------------|------|
| FRIEND_ADD | `friend_increase` | Друг добавлен (прежний `friend_add` упразднён) |
| FRIEND_DEL | `friend_decrease` | Друг удалён (прежний `friend_del` упразднён) |

### Сохранение контекста запроса (с 5.3.2)

Вход события заявки на вступление сопоставляет `request_id` с контекстом заявки (openid группы/заявителя) и кэширует его (TTL 3600 с, лимит 512 записей, очистка после успешной обработки); одобрение маршрутизируется в `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`.

### Маршрутизация расширенных действий (5.3.x)

Запросы прав участников канала предоставляются через расширенное действие с префиксом платформы:

```python
result = await qqbot.Api.call("qqbot.get_channel_member_permissions", channel_id="...", member_id="...")
```

### Отправка Stream читает send_context

Потоковые сообщения (`.Stream()`) читают `send_context`: в цепочке событий автоматически используется аккаунт-источник текущего события; аккаунт, явно заданный через `Using()`, приоритетнее.

## Отправка сообщений

### Базовая отправка

```python
from ErisPulse import sdk
qqbot = sdk.adapter.get("qqbot")

# Отправка текста
await qqbot.Send.To("user", user_openid).Text("Hello World!")

# Групповое @ сообщение (@ отображается только в markdown, поэтому отправляется как msg_type=2)
await qqbot.Send.To("group", group_openid).At("member_openid").Text("@вы")
await qqbot.Send.To("group", group_openid).AtAll().Text("Объявление")

# Сообщение канала (@ автоматически формат <@user_id>)
await qqbot.Send.To("channel", channel_id).Text("Сообщение канала")

# ЛС гильдии (сначала создать сессию)
dms = await qqbot.create_dms(user_id, source_guild_id)
await qqbot.Send.To("dms", dms["data"]["guild_id"]).Text("ЛС")

# Ответ (пассивный ответ, автоматически с msg_id)
await qqbot.Send.To("group", group_openid).Reply(msg_id).Text("Текст ответа")

# Несколько аккаунтов (Using/Account задаёт имя аккаунта или bot_id)
await qqbot.Send.Using("account2").To("group", group_openid).Text("От второго бота")
```

Групповое `@упоминание участника` (`At()`, сегменты `mention`, `event.reply(..., at_sender=True)`): QQ отображает `<qqbot-at-user id="member_openid" />` только в markdown-сообщениях, поэтому групповое текстовое сообщение с сегментом `mention` автоматически отправляется как markdown-сообщение (`msg_type=2`): текст попадает в `markdown.content` и отображается как Markdown. Вместе с нативным `Markdown()` тег `@` добавляется в начало `markdown.content`; в шаблонный Markdown тег `@` внедрить нельзя. Вместе с rich-media сегментом (image/voice/video/file, `msg_type=7`) `@` не отображается — адаптер удаляет тег `@` и выводит warning. `AtAll()` (`<qqbot-at-everyone />`) отображается и в текстовых сообщениях (бот должен быть администратором группы, не более 1 раза в сутки на группу) и не меняет тип сообщения. Сегменты `mention` в каналах гильдий (`<@user_id>`) и личных чатах (`<qqbot-at-user>`) по-прежнему записываются в текстовое поле `content`.

### Медиафайлы

```python
# URL / локальный путь / бинарные данные; свыше 5 МБ авто фрагментированная загрузка
await qqbot.Send.To("group", gid).Image("https://example.com/img.png")
await qqbot.Send.To("user", uid).Image("/path/to/local.png")
await qqbot.Send.To("user", uid).Voice(open("audio.mp3", "rb").read())
await qqbot.Send.To("user", uid).Video("https://example.com/v.mp4")
await qqbot.Send.To("user", uid).File(b"...", filename="doc.pdf")

# Изображения канала — прямая загрузка multipart (file_image)
await qqbot.Send.To("channel", cid).Image(open("img.png", "rb").read())
```

Сопоставление `file_type`: изображение=1, видео=2, голос=3, файл=4 (автоопределение по типу сегмента; сегменты `file` — по расширению).

### Markdown / Ark / Embed / Keyboard

```python
# Нативный Markdown
await qqbot.Send.To("group", gid).Markdown("# Заголовок\n- Элемент списка")

# Шаблонный Markdown
await qqbot.Send.To("user", uid).Markdown(template_id=1, kv=[{"key": "title", "value": "Уведомление"}])
await qqbot.Send.To("user", uid).Markdown(custom_template_id="23456", kv=[...])

# Шаблон Ark
await qqbot.Send.To("user", uid).Ark(23, [{"key": "a", "value": "b"}])

# Embed (только канал / ЛС гильдии)
await qqbot.Send.To("channel", cid).Embed({"title": "Заголовок", "content": "Содержимое"})

# Клавиатура (автоматически тип markdown с bot_appid)
keyboard = {"content": {"rows": [[{"label": "Подтвердить", "type": 2, "data": "ok"}]]}}
await qqbot.Send.To("group", gid).Keyboard(keyboard).Text("Выберите")

# Сводная пересылка (в официальном md нет синтаксиса сворачивания, рендерится как список цитат; нужно право нативного Markdown, при сбое автооткат к обычному тексту)
await qqbot.Send.To("group", gid).MergeForward(nodes)
```

### Потоковые сообщения (новое в v5, личный чат)

```python
# Одноразовая потоковая отправка (input_state=10 сразу завершает)
await qqbot.Send.To("user", openid).Stream("Текст ответа")

# Многораундовое дополняемое потокование
r = await qqbot.stream_message(openid, "Первая часть", input_state=1, msg_id=пассивный_msg_id)
stream_id = r["data"]["id"]
r = await qqbot.stream_message(openid, "Вторая часть", stream_msg_id=stream_id, index=1, input_state=1)
r = await qqbot.stream_message(openid, "Последняя часть", stream_msg_id=stream_id, index=2, input_state=10)
```

### Отзыв сообщений

```python
# Стандартное Api-действие: автомаршрутизация к эндпоинту отзыва по источнику сообщения (группа/личные/канал/ЛС)
await qqbot.Api.delete_message(message_id)
```

Адаптер автоматически регистрирует цель принадлежности отправленных/полученных сообщений; ручной group_id/channel_id не нужен; при отсутствии контекста возвращает `retcode=10003`.

## Стандартные Api-действия OneBot12 (новое в v5)

```python
# Информация о боте
result = await qqbot.Api.get_self_info()

# Управление группой
result = await qqbot.Api.get_group_info(group_openid)          # {group_id, group_name}
result = await qqbot.Api.get_group_member_list(group_openid)   # автоагрегация пагинации
result = await qqbot.Api.get_group_member_info(group_openid, member_openid)

# Гильдия
result = await qqbot.Api.get_guild_list()
result = await qqbot.Api.get_guild_info(guild_id)
result = await qqbot.Api.get_guild_member_list(guild_id)
result = await qqbot.Api.get_channel_list(guild_id)
result = await qqbot.Api.get_channel_info(guild_id, channel_id)
await qqbot.Api.set_channel_name(guild_id, channel_id, "Новое имя")
await qqbot.Api.leave_channel(guild_id, channel_id)            # удалить подканал

# Мета-действия
result = await qqbot.Api.get_status()   # {"good": bool, "bots": [...]}
result = await qqbot.Api.get_version()  # {"impl": "ErisPulse-QQBotAdapter", "onebot_version": "12"}

# Несколько аккаунтов
result = await qqbot.Api.Using("account2").get_self_info()
```

Поддерживаемые стандартные действия: `get_self_info` / `get_user_info` / `get_group_info` / `get_group_member_info` / `get_group_member_list` / `get_guild_info` / `get_guild_list` / `get_guild_member_info` / `get_guild_member_list` / `get_channel_info` / `get_channel_list` / `set_channel_name` / `leave_channel` / `delete_message` / `get_status` / `get_version` / `get_supported_actions` / `upload_file` / `upload_file_fragmented` (включая поэтапные методы). Неподдерживаемые действия возвращают `retcode=10002` (например `get_friend_list`, для которого нет соответствующего официального эндпоинта QQ).

### Стандартные файловые действия

- `upload_file`: загружает rich media через `/v2/{users|groups}/{id}/files` (`url` / `file_data`), возвращая платформенный `file_info` как `file_id` (с TTL, только для той же цели). **Расширение сигнатуры**: обязательны `target_type` (`user`/`group`) и `target_id` для привязки цели сессии (эндпоинт платформы требует контекст цели), отклонение от стандартной сигнатуры OB12.
- `upload_file_fragmented`: три этапа prepare / transfer / finish; адаптер буферизует фрагменты локально, finish проверяет SHA256 всего файла перед платформенным потоком `upload_prepare → PUT → upload_part_finish → слияние`. prepare также требует `target_type` / `target_id`.
- `get_file`: QQ Open Platform не предоставляет эндпоинт скачивания файлов; возвращает `retcode=10002`.

## Операции запросов (Request DSL, новое в v5)

Событие `GROUP_JOIN_REQUEST` (заявка на вступление) преобразуется в интерактивное событие `request` один-на-один с поддержкой стандартизованного одобрения:

```python
from ErisPulse.Core.Event import request as request_event

@request_event.on_request()
async def handle_join_request(event):
    if event.get("platform") != "qqbot":
        return
    # Автоодобрение
    result = await event.approve()
    # Или отклонить: await event.reject(comment="не соответствует условиям")
    # Или указать аккаунт: await qqbot.Request(event["request_id"]).Using("account2").accept()
```

- `request_id` = официальный `join_request_id`
- Адаптер автоматически кэширует контекст заявки (openid группы/заявителя) и при выполнении маршрутизирует в `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}`
- Отклонение может содержать `reject_reason`; истёкший контекст возвращает `retcode=34001`

Можно также вызывать методы платформы напрямую:

```python
await qqbot.approve_group_join(group_openid, member_openid, join_request_id, approve=True)
await qqbot.approve_group_join(group_openid, member_openid, approve=False, reject_reason="причина")
```

## Семейства нативных методов API платформы

Адаптер предоставляет полный официальный API QQ (первый параметр обычно ID цели; `account_id` необязательно задаёт аккаунт):

### Бот / взаимодействие
`get_me()`, `reply_interaction(interaction_id, code=0)`

### Гильдия (Guild)
`get_guilds()`, `get_guild(guild_id)`, `mute_guild_all(guild_id, mute_seconds)`, 
`get_guild_roles` / `create_guild_role` / `update_guild_role` / `delete_guild_role`, 
`get_guild_api_permission`, `demand_guild_api_permission(guild_id, channel_id, path, method, desc)`

### Подканал (Channel)
`get_channels`, `get_channel`, `create_channel(guild_id, name, type=0, ...)`, `update_channel(channel_id, name=..., ...)`, `delete_channel`, 
`get_channel_pins`, `pin_message`, `unpin_message`

### Участники гильдии
`get_guild_members`, `get_guild_member`, `mute_guild_members` (batch / whole guild), `mute_guild_member`, 
`add_guild_member_role` / `remove_guild_member_role`, `kick_guild_member`

### Права / объявления / реакции
`get_channel_role_permissions`, `update_channel_role_permissions`, `get_channel_member_permissions` (extension action `qqbot.get_channel_member_permissions`), `update_channel_member_permissions`, `create_announce` (упразднено, сохранено для совместимости),
`add_reaction`, `delete_reaction`, `get_reaction_users`

### Расписания / треды / аудио
`get_schedules`, `get_schedule`, `create_schedule`, `update_schedule`, `delete_schedule`, 
`get_threads`, `get_thread`, `publish_thread(channel_id, title, content, format=3)`, `delete_thread`, 
`control_audio(channel_id, audio_url, text, status)`, `mic_online`, `mic_offline`

### Управление группой (v2, **некоторые эндпоинты только для ботов из белого списка**)
```python
await qqbot.get_group_info_raw(group_openid)          # Информация о группе
await qqbot.get_group_bot_state(group_openid)         # Состояние бота в группе (вкл. admin_permissions)
await qqbot.get_group_announces(group_openid)         # Объявления группы (курсорная пагинация, вкл. правила вступления)
await qqbot.get_group_members(group_openid)           # Список участников (с next_cursor)
await qqbot.get_group_member(group_openid, member_openid)
await qqbot.batch_remove_group_members(group_openid, [member_openid], add_to_blacklist=False)
await qqbot.get_group_member_blacklist(group_openid)
await qqbot.update_group_member_blacklist(group_openid, "add", [member_openid])
await qqbot.get_group_join_requests(group_openid)     # Список заявок на вступление
await qqbot.approve_group_join(...)                   # Одобрить вступление
await qqbot.get_group_restrict_setting(group_openid)  # Настройки мута
await qqbot.set_group_restrict(group_openid, [{"op": "add", "member_openid": "...", "mute_expire_at": 123}])
# Стратегии одобрения вступления
await qqbot.get_join_approval_strategies()
await qqbot.create_join_approval_strategy(strategy_dict)
await qqbot.update_join_approval_strategy(strategy_id, **fields)
await qqbot.delete_join_approval_strategy(strategy_id)
await qqbot.execute_join_approval_strategy(strategy_id)
await qqbot.update_join_approval_strategy_whitelist(strategy_id, "add", [user_ids])
```

### Пользовательское меню / панель команд (новое в v5)
```python
# Глобальное пользовательское меню (только C2C; подменю до 5 пунктов, без вложенности)
menu_items = [
    {"type": "send_message", "content": {"label": "Помощь", "content": "/help"}},
    {"type": "link", "content": {"label": "Сайт", "content": "https://example.com"}},
]
await qqbot.update_custom_menu(menu_items)
result = await qqbot.get_custom_menu()

# Панель команд (scope: c2c/group/channel/dm; до 20 на бота)
await qqbot.create_command_panel("c2c", [
    {"type": "command", "content": {"label": "Погода", "content": "/weather"}},
    {"type": "link", "content": {"label": "Ещё", "content": "https://example.com"}},
], remark="Примечание панели", target_type="all")
await qqbot.get_command_panels("c2c")
await qqbot.get_command_panel(panel_id)
await qqbot.update_command_panel(panel_id, items)
await qqbot.delete_command_panel(panel_id)
await qqbot.update_command_panel_targets(panel_id, "add", user_openids=[...])
```

## WebSocket-соединение

### Процесс подключения

1. Получить access_token по appId + clientSecret (`POST https://bots.qq.com/app/getAppAccessToken`)
2. Динамически получить адрес шлюза через `GET /gateway/bot` (при заданном `gateway_url` используется напрямую)
3. Получить OP_HELLO (op=10) и интервал сердцебиения
4. Отправить OP_IDENTIFY (op=2) для аутентификации (intents поддерживает побитовую комбинацию)
5. Получить READY, session_id и bot_id, отправить meta-событие connect
6. Цикл сердцебиения (op=1) и диспетчеризация событий (op=0)

### Переподключение

- До 50 переподключений, экспоненциальная задержка `min(5 * 2^n, 300)` секунд
- OP_RECONNECT (op=7) возобновляет сессию (Resume); OP_INVALID_SESSION (op=9) — повторный Identify
- Счётчик переподключений сбрасывается автоматически при нормальной отправке/получении

### Управление token

- access_token действителен 7200 секунд, **автообновление за 45 секунд** (ленивая проверка при запросе)
- Сбои обновления автоматически повторяются 3 раза (растущая задержка)
- Заголовки запроса: `Authorization: QQBot {token}` + **`X-Union-Appid: {appid}`** (новое в v5)

## Доступ Webhook (новое в v5)

Задайте `mode` аккаунта `webhook`, чтобы получать события через HTTP-колбэк:

```toml
[QQBot_Adapter.accounts.mybot]
appid = "..."
secret = "..."
mode = "webhook"
webhook_path = "/webhook"    # Несколько webhook-аккаунтов автоматически добавляют имя аккаунта во избежание конфликтов
```

- Адаптер регистрирует HTTP-маршруты через router ErisPulse; лог запуска выводит полный URL колбэка
- **Проверка Ed25519**: seed = secret, циклически дополненный до 32 байт; проверяется подпись `X-Signature-Ed25519` над `X-Signature-Timestamp + body`
- Автоматически обрабатывает рукопожатие проверки подписи op=13 (валидация URL колбэка) и диспетчеризацию событий op=0
- Зависит от библиотеки `cryptography` (устанавливается с адаптером)

## Подписка на события и система openid

1. QQBot использует систему openid вместо номеров QQ; идентификаторы пользователей/групп — строки openid
2. Групповые сообщения по умолчанию приходят только когда пользователь @ бота (`GROUP_AT_MESSAGE_CREATE`)
3. **Получение всех групповых сообщений**: включите соответствующее право в консоли бота [QQ Open Platform](https://q.qq.com/) (API для настройки нет); после включения не-@ групповые сообщения приходят как `GROUP_MESSAGE_CREATE`, адаптер полностью поддерживает преобразование (помечается `qqbot_is_at_message=false`; если сообщение содержит маркер @бота, оно автоматически распознаётся как @ сообщение)
4. **Обнаружение @**: «быть @» в QQ несётся именем события, а групповой маркер @ — `<@{openid пространства группы}>` (иная система id, чем bot_id из READY). Адаптер разбирает оба стиля маркеров и внедряет/нормализует сегмент mention бота, обеспечивая `on_at_message()`/`is_at_message()`; он также запоминает openid бота в каждой группе, поэтому @ сообщения в `GROUP_MESSAGE_CREATE` в режиме получения всех распознаются (исходный openid сохраняется в сегменте mention `data.qqbot_openid`)
5. Пассивный ответ: групповые/личные сообщения должны нести `msg_id` или `event_id`; адаптер кэширует и прикрепляет их автоматически
6. `event_id` нельзя смешивать с rich media (официальное ограничение); адаптер автоматически понижает режим
7. Отправка может запустить модерацию; результат уведомляется событиями `qqbot_audit_pass` / `qqbot_audit_reject`
8. При выходе вызывайте `shutdown()` для освобождения ресурсов

## Примеры использования

### Обработка групповых сообщений (обнаружение @)

```python
from ErisPulse.Core.Event import message

@message.on_at_message()
async def handle_at(event):
    if event.get("platform") != "qqbot":
        return
    text = event.get_text()
    if text == "отметка":
        await event.reply("Отмечено")
```

### Обработка нажатий кнопок

```python
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_interaction(event):
    if event.get("detail_type") != "qqbot_interaction":
        return
    button_id = event.get("qqbot_button_id")
    await qqbot.reply_interaction(event.get("qqbot_interaction_id"), code=0)
    if button_id == "confirm":
        await qqbot.Send.To("group", event.get("group_id")).Text("Подтверждено")
```

### Запуск нескольких аккаунтов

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

Два аккаунта запускаются параллельно: bot_a через WebSocket, bot_b через Webhook, не влияя друг на друга.
