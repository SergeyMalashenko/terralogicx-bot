# Деплой лендинга (GitHub Pages)

Директория `landing/` в моно-репозитории `terralogicx-bot` — синхронная
копия репозитория сайта `alextih76/terralogicx` (git subtree). Сайт —
статика на **GitHub Pages** (терраlogicx.com, CNAME → alextih76.github.io);
PHP там не исполняется.

Источник истины — репозиторий сайта. Синхронизация:

```bash
git subtree pull --prefix=landing \
  https://github.com/alextih76/terralogicx.git main
```

## Deep-link в Telegram-бота (этап 1, работает)

`ru/assets-2v/landing.js` → `landingStartPayload`:

- КН `50:04:0101601:896` → `https://t.me/terra_logic_x_bot?start=kn_50-04-0101601-896`
- Координаты `55.488626, 38.009447` → `?start=geo_55p488626_38p009447`
  (точка → `p`, лимит payload Telegram — 64 символа)

Бот принимает payload и сразу идёт в сценарий проверки участка
(`src/terralogic_bot/landing.py` — парсер; `handlers.py` — поток).
Для ссылок на объявления — ручной сценарий (копирование в чат боту).

## Shortener ссылок объявлений (этап 2, ждёт домен)

Серверная часть живёт в боте (`src/terralogic_bot/linkshort.py`),
эндпоинты на webhook-порту:

- `POST /api/shorten` `{"url": "https://www.avito.ru/..."}`
  → `{"code": "ab12cd", "start": "u_ab12cd",
       "bot": "https://t.me/terra_logic_x_bot?start=u_ab12cd"}`
- `GET /api/resolve?code=ab12cd` → `{"url": "https://www.avito.ru/..."}`

Ограничения: allowlist доменов (avito.ru, cian.ru, domclick.ru,
realty.yandex.ru, ya.ru), rate limit 30/час на IP, TTL кода 7 дней,
CORS — только terralogicx.com. Включается для лендинга после выбора
стабильного публичного домена API (текущий quick tunnel эфемерен).
