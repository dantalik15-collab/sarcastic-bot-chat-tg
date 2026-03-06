# 🤖 Sarcastic Friend Bot

Telegram-бот для групповых чатов, который ведёт себя как саркастичный друг: подкалывает участников каждые 3 сообщения и ломает тишину, если чат молчит больше 5 минут.

Ответы генерируются через **OpenRouter API** (бесплатные LLM-модели), история хранится в **PostgreSQL**.

---

## Как это работает

Бот добавляется в групповой чат и молча слушает текстовые сообщения:

1. **Реакция на сообщения** — каждые 3 текстовых сообщения от людей (боты игнорируются) бот берёт последние 3 сообщения, отправляет их в LLM и публикует саркастичный комментарий на русском языке.

2. **Ломает тишину** — фоновая задача каждые 60 секунд проверяет, не замолчал ли чат. Если с последнего сообщения прошло ≥ 5 минут и бот ещё не реагировал на эту тишину, он генерирует комментарий и отправляет его.

3. **Хранение истории** — все сообщения сохраняются в PostgreSQL. На каждый чат хранится не больше 100 последних сообщений, старые удаляются автоматически.

---

## Требования

- Python 3.11+
- PostgreSQL 14+
- Telegram-бот (создать через [@BotFather](https://t.me/BotFather))
- OpenRouter API ключ ([openrouter.ai](https://openrouter.ai/settings/keys)) — бесплатно, без кредитной карты

---

## Быстрый старт

```bash
# 1. Клонируйте репозиторий
git clone <repo-url> sarcastic-bot
cd sarcastic-bot

# 2. Создайте виртуальное окружение
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

# 3. Установите зависимости
pip install -r requirements.txt

# 4. Создайте базу данных PostgreSQL
# Через pgAdmin: правой кнопкой по Databases → Create → Database → имя: sarcastic_bot
# Или через SQL: CREATE DATABASE sarcastic_bot;

# 5. Настройте переменные окружения
cp .env.example .env
# Заполните BOT_TOKEN, OPENROUTER_API_KEY и данные PostgreSQL

# 6. Запуск
python bot.py
```

### Docker Compose (альтернативный вариант)

Docker Compose поднимет PostgreSQL и бота одной командой. Подходит для деплоя на VPS.

```bash
cp .env.example .env
# Заполните BOT_TOKEN и OPENROUTER_API_KEY
# DATABASE_URL можно не трогать — compose подставит свой

docker compose up -d --build
docker compose logs -f bot
```

---

## Настройка бота в Telegram

1. **Создайте бота** через [@BotFather](https://t.me/BotFather) → `/newbot` → скопируйте токен.

2. **Отключите Privacy Mode** — чтобы бот видел все сообщения группы:
   - @BotFather → `/mybots` → выберите бота → `Bot Settings` → `Group Privacy` → `Turn off`

3. **Добавьте бота в группу** — пригласите его в нужный групповой чат.

> **Важно:** Если Privacy Mode был включён в момент добавления бота в группу, нужно удалить бота из группы и добавить заново после отключения.

---

## Получение OpenRouter API ключа

1. Зарегистрируйтесь на [openrouter.ai](https://openrouter.ai) (можно через Google)
2. Перейдите в [Settings → Keys](https://openrouter.ai/settings/keys)
3. Нажмите **Create Key** → скопируйте ключ (формат: `sk-or-v1-...`)
4. Вставьте в `.env` как `OPENROUTER_API_KEY`

Бесплатный тариф: ~20 запросов в минуту, ~200 в день. Для чат-бота этого достаточно.

---

## Конфигурация

Все параметры задаются через переменные окружения (файл `.env`):

### Обязательные

| Переменная          | Описание                          |
|---------------------|-----------------------------------|
| `BOT_TOKEN`         | Токен Telegram-бота от @BotFather |
| `OPENROUTER_API_KEY`| API-ключ OpenRouter               |

### PostgreSQL

| Переменная | По умолчанию   | Описание          |
|------------|----------------|--------------------|
| `DB_USER`  | `postgres`     | Пользователь БД   |
| `DB_PASS`  | `postgres`     | Пароль             |
| `DB_HOST`  | `localhost`    | Хост               |
| `DB_PORT`  | `5432`         | Порт               |
| `DB_NAME`  | `sarcastic_bot`| Имя базы данных    |

### Поведение бота

| Переменная                | По умолчанию       | Описание                                  |
|---------------------------|---------------------|-------------------------------------------|
| `OPENROUTER_MODEL`        | `openrouter/free`   | Модель (роутер выбирает бесплатную)       |
| `MAX_TOKENS`              | `256`               | Максимальная длина ответа                 |
| `TEMPERATURE`             | `0.9`               | Креативность (0.0–2.0)                    |
| `MESSAGES_BEFORE_REPLY`   | `3`                 | После скольких сообщений бот реагирует    |
| `SILENCE_TIMEOUT_SECONDS` | `300`               | Секунды тишины до реакции бота (5 мин)    |
| `SILENCE_CHECK_INTERVAL`  | `60`                | Как часто проверять тишину (сек)          |
| `MAX_MESSAGES_PER_CHAT`   | `100`               | Лимит хранимых сообщений на чат           |

---

## Архитектура проекта

```
sarcastic-bot/
├── bot.py              # Точка входа: инициализация, lifecycle, polling
├── config.py           # Загрузка и валидация env-переменных
├── db.py               # PostgreSQL: пул соединений, схема, CRUD
├── groq_client.py      # HTTP-клиент для OpenRouter API
├── handlers.py         # Aiogram-хендлер текстовых сообщений
├── scheduler.py        # APScheduler: проверка тишины каждые 60 сек
├── prompts.py          # Шаблоны системных и пользовательских промптов
├── requirements.txt    # Python-зависимости
├── .env.example        # Пример переменных окружения
├── Dockerfile          # Образ для контейнеризации
├── docker-compose.yml  # Compose: бот + PostgreSQL
└── .gitignore
```

### Поток данных

```
Telegram Group
     │
     ▼
 aiogram handler  ──▶  PostgreSQL (save message, bump counter)
     │
     ├── counter >= 3?  ──▶  OpenRouter API  ──▶  reply to chat
     │                                              reset counter
     │
     └── (ничего)

 APScheduler (every 60s)
     │
     ▼
 check silent chats  ──▶  OpenRouter API  ──▶  send message
                                                mark responded
```

---

## Схема базы данных

Таблицы создаются автоматически при первом запуске.

### Таблица `chats`

| Колонка               | Тип           | Описание                              |
|-----------------------|---------------|---------------------------------------|
| `chat_id`             | `BIGINT` PK   | ID чата в Telegram                    |
| `message_count`       | `INTEGER`      | Счётчик сообщений с последнего ответа |
| `last_message_at`     | `TIMESTAMPTZ`  | Время последнего сообщения            |
| `last_bot_response_at`| `TIMESTAMPTZ`  | Время последнего ответа бота          |

### Таблица `messages`

| Колонка      | Тип           | Описание                         |
|--------------|---------------|----------------------------------|
| `id`         | `SERIAL` PK   | Автоинкремент                    |
| `chat_id`    | `BIGINT` FK    | Ссылка на `chats.chat_id`       |
| `user_name`  | `TEXT`         | Имя отправителя                  |
| `text`       | `TEXT`         | Текст сообщения                  |
| `created_at` | `TIMESTAMPTZ`  | Время создания                   |

---

## Защитные механизмы

- **Антизацикливание** — сообщения от ботов (включая самого себя) полностью игнорируются
- **Однократная реакция на тишину** — бот ломает тишину один раз, повторно сработает только после нового сообщения от человека
- **Retry при rate-limit** — при ошибке 429 бот автоматически повторяет запрос до 3 раз с задержками 2, 5 и 10 секунд
- **Обработка ошибок API** — ошибки ловятся, бот не падает; счётчик сбрасывается даже при ошибке
- **Лимит истории** — автоматическая очистка старых сообщений (по умолчанию > 100)
- **Windows-совместимость** — встроенный фикс для asyncio event loop на Windows

---

## Troubleshooting

**Бот не видит сообщения в группе**
→ Убедитесь, что Privacy Mode отключён в @BotFather. После отключения удалите бота из группы и добавьте заново.

**`RuntimeError: Missing required environment variable`**
→ Проверьте, что файл `.env` существует и содержит все обязательные переменные.

**`asyncpg.InvalidCatalogNameError`**
→ База данных не создана. Создайте её через pgAdmin или SQL: `CREATE DATABASE sarcastic_bot;`

**Бот не отвечает, но в логах нет ошибок**
→ Счётчик ещё не набрал 3 сообщения. Напишите ещё.

**OpenRouter 429 (rate-limited)**
→ Бесплатный тариф ограничен. Бот автоматически повторит запрос. Если не поможет — подождите минуту.

**Ответ на неожиданном языке**
→ `openrouter/free` выбирает случайную бесплатную модель. Некоторые хуже понимают русский. Можно задать конкретную модель в `.env`: `OPENROUTER_MODEL=meta-llama/llama-3.3-70b-instruct:free`

**`ConnectionResetError` на Windows**
→ Фикс уже встроен в `bot.py`. Если проблема остаётся — попробуйте Python 3.12 вместо 3.14.

---

## Лицензия

Dantalik