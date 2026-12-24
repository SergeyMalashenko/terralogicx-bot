# Деплой лендинга (Namecheap shared hosting)

Директория `landing/` в моно-репозитории `terralogicx-bot` — статический
сайт terralogicx.com + PHP-эндпоинты shortener'а. Физически деплоится на
Namecheap (cPanel), независимо от бота (бот — Jetson/Docker).

## Что выкладывать на хостинг

Всё содержимое `landing/` в document root сайта (`public_html`), включая:

- `index.html`, `ru/`, `about/`, `news/`, `research/`, `tools/` — сайт;
- `api/shorten.php`, `api/resolve.php` — эндпоинты deep-link;
- `api/data/.htaccess` — закрывает хранилище кодов из веба.

## Требования

- PHP 8.x (стандартно на Namecheap cPanel, mod_php через Apache).
- HTTPS включён (AutoSSL в cPanel).
- Директория `api/data/` — записываемая веб-сервером (0750/0775;
  файл `links.json` создаётся автоматически).

## Проверка после выкладки

```bash
curl -s -X POST https://terralogicx.com/api/shorten.php \
  -H 'Content-Type: application/json' \
  -d '{"url": "https://www.avito.ru/domodedovo/zemelnye_uchastki/x_1"}'
# → {"code":"...","start":"u_...","bot":"https://t.me/terra_logic_x_bot?start=u_..."}

curl -s 'https://terralogicx.com/api/resolve.php?code=<код>'
# → {"url":"https://www.avito.ru/..."}
```

## Поток данных

Форма `ru/land-report/` → JS `buildStartParam`:
- КН/координаты → `https://t.me/terra_logic_x_bot?start=kn_/geo_`;
- ссылка на объявление → `POST /api/shorten.php` → `?start=u_<код>`.

Бот при `/start u_<код>` вызывает `GET /api/resolve.php?code=...`
(настройка `LANDING_RESOLVE_URL` в боте, по умолчанию
`https://terralogicx.com/api/resolve.php`).
