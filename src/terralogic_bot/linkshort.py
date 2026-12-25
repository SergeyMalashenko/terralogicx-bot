"""Короткие ссылки объявлений для deep-link'ов лендинга (u_<код>).

Лендинг (GitHub Pages, статика) не может хранить соответствие «код →
ссылка», поэтому shortener живёт на сервере бота рядом с webhook'ом
Robokassa (тот же aiohttp, тот же публичный туннель):

  POST /api/shorten {"url": "https://www.avito.ru/..."}
    → {"code": "ab12cd", "start": "u_ab12cd",
       "bot": "https://t.me/<bot>?start=u_ab12cd"}
  GET  /api/resolve?code=ab12cd → {"url": "https://www.avito.ru/..."}

Бот при /start u_<код> резолвит код напрямую через локальный store
(без HTTP-обхода через туннель); HTTP-эндпоинт нужен лендингу и как
внешний контракт.

Защита: allowlist доменов объявлений, лимит длины URL, rate limit
на IP (окно час), TTL кодов, CORS только для origin лендинга.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from aiohttp import web

LOGGER = logging.getLogger("terralogic_bot")

SHORTEN_PATH = "/api/shorten"
RESOLVE_PATH = "/api/resolve"

MAX_URL_LEN = 2048
CODE_LEN = 6
# без визуально неоднозначных символов (0/o, 1/l) — коды иногда передают
# голосом и вручную
_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
_CODE_RE = re.compile(r"^[a-z0-9]{4,16}$")

# суффикс-допуск: avito.ru разрешает m.avito.ru, www.avito.ru и т.п.
_ALLOWED_SUFFIXES = ("avito.ru", "cian.ru", "domclick.ru")
# точные хосты без поддоменов
_ALLOWED_EXACT = frozenset({"realty.yandex.ru", "ya.ru", "www.ya.ru"})

_DEFAULT_TTL_S = 7 * 24 * 3600  # неделя

_SCHEMA = """
CREATE TABLE IF NOT EXISTS short_links (
    code TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_short_links_url ON short_links(url);
"""


def normalize_listing_url(url: str) -> str | None:
    """Ссылка объявления → каноническая форма; None — недопустимый URL.

    Канонизация: только http(s) → https, host в lower, без userinfo и
    фрагмента. Путь и query сохраняются как есть (они case-sensitive) —
    идемпотентность по точному совпадению.
    """
    url = url.strip()
    if not url or len(url) > MAX_URL_LEN:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"}:
        return None
    host = (parts.hostname or "").lower()
    if not host or host in _ALLOWED_EXACT:
        allowed = host in _ALLOWED_EXACT
    else:
        allowed = any(
            host == suffix or host.endswith("." + suffix)
            for suffix in _ALLOWED_SUFFIXES
        )
    if not allowed:
        return None
    if parts.port is not None:
        try:
            port = parts.port
        except ValueError:
            return None
        netloc = f"{host}:{port}" if port else host
    else:
        netloc = host
    return urlunsplit(("https", netloc, parts.path, parts.query, ""))


def _new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(CODE_LEN))


class ShortLinkStore:
    """SQLite-хранилище «код → URL» с TTL и идемпотентностью по URL."""

    def __init__(self, path: str | Path) -> None:
        self._path = str(path)
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def get_or_create(self, url: str, *, ttl_s: float = _DEFAULT_TTL_S) -> str:
        """Код для URL: непросроченный существующий или новый."""
        now = time.time()
        row = self._conn.execute(
            "SELECT code FROM short_links WHERE url = ? AND expires_at > ?"
            " ORDER BY created_at DESC LIMIT 1",
            (url, now),
        ).fetchone()
        if row is not None:
            return str(row[0])
        self.purge_expired(now=now)
        # коллизия кода статистически ничтожна, но PK не даст записать дважды
        for _ in range(5):
            code = _new_code()
            try:
                self._conn.execute(
                    "INSERT INTO short_links (code, url, created_at, expires_at)"
                    " VALUES (?, ?, ?, ?)",
                    (code, url, now, now + ttl_s),
                )
                self._conn.commit()
                return code
            except sqlite3.IntegrityError:
                continue
        raise RuntimeError("не удалось сгенерировать уникальный код ссылки")

    def lookup(self, code: str) -> dict[str, object] | None:
        """Запись по коду (включая просроченные) или None."""
        row = self._conn.execute(
            "SELECT code, url, created_at, expires_at FROM short_links"
            " WHERE code = ?",
            (code,),
        ).fetchone()
        if row is None:
            return None
        return {
            "code": row[0],
            "url": row[1],
            "created_at": row[2],
            "expires_at": row[3],
        }

    def purge_expired(self, *, now: float | None = None) -> int:
        """Удалить просроченные записи; вернуть число удалённых."""
        cursor = self._conn.execute(
            "DELETE FROM short_links WHERE expires_at <= ?",
            (time.time() if now is None else now,),
        )
        self._conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        self._conn.close()


class RateLimiter:
    """Скользящее окно по IP: не более hits_per_window за window_s секунд."""

    def __init__(self, hits_per_window: int, window_s: float = 3600.0) -> None:
        self._limit = hits_per_window
        self._window_s = window_s
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, *, now: float | None = None) -> bool:
        moment = time.time() if now is None else now
        hits = [
            ts for ts in self._hits.get(key, []) if moment - ts < self._window_s
        ]
        if len(hits) >= self._limit:
            self._hits[key] = hits
            return False
        hits.append(moment)
        self._hits[key] = hits
        return True


def _client_ip(request: web.Request) -> str:
    """IP клиента: за Cloudflare-туннелем remote всегда loopback."""
    return (
        request.headers.get("CF-Connecting-IP")
        or (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        or request.remote
        or "unknown"
    )


def add_shortener_routes(
    app: web.Application,
    *,
    store: ShortLinkStore,
    bot_username: str,
    cors_origin: str = "https://terralogicx.com",
    ttl_s: float = _DEFAULT_TTL_S,
    rate_per_hour: int = 30,
) -> None:
    """Зарегистрировать /api/shorten и /api/resolve на aiohttp-приложении.

    CORS: единственный разрешённый origin — лендинг; preflight OPTIONS
    обслуживается на обоих путях. Rate limit действует только на shorten
    (resolve — служебный вызов бота/диагностики).
    """
    limiter = RateLimiter(rate_per_hour)

    def _cors(response: web.StreamResponse) -> web.StreamResponse:
        response.headers["Access-Control-Allow-Origin"] = cors_origin
        response.headers["Vary"] = "Origin"
        return response

    def _json(
        payload: dict[str, object], *, status: int = 200
    ) -> web.Response:
        return _cors(
            web.Response(
                text=json.dumps(payload, ensure_ascii=False),
                status=status,
                content_type="application/json",
            )
        )

    async def shorten(request: web.Request) -> web.Response:
        if not limiter.allow(_client_ip(request)):
            LOGGER.warning("shorten: rate limited: %s", _client_ip(request))
            return _json({"error": "rate_limited"}, status=429)
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            return _json({"error": "bad_json"}, status=400)
        raw_url = payload.get("url") if isinstance(payload, dict) else None
        if not raw_url or not isinstance(raw_url, str):
            return _json({"error": "url_required"}, status=400)
        if len(raw_url.strip()) > MAX_URL_LEN:
            return _json({"error": "url_too_long"}, status=400)
        url = normalize_listing_url(raw_url)
        if url is None:
            LOGGER.info(
                "shorten: rejected url: %s", raw_url[:120].replace("\n", " ")
            )
            return _json({"error": "url_not_allowed"}, status=400)
        code = store.get_or_create(url, ttl_s=ttl_s)
        start = f"u_{code}"
        LOGGER.info("shorten: %s -> %s", code, url[:120])
        return _json(
            {
                "code": code,
                "start": start,
                "bot": f"https://t.me/{bot_username}?start={start}",
            }
        )

    async def resolve(request: web.Request) -> web.Response:
        code = (request.query.get("code") or "").strip()
        if not _CODE_RE.match(code):
            return _json({"error": "bad_code"}, status=400)
        row = store.lookup(code)
        if row is None:
            return _json({"error": "not_found"}, status=404)
        if float(row["expires_at"]) <= time.time():
            return _json({"error": "expired"}, status=410)
        return _json({"url": row["url"]})

    async def shorten_options(request: web.Request) -> web.Response:
        response = _cors(web.Response(status=204))
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Max-Age"] = "86400"
        return response

    async def resolve_options(request: web.Request) -> web.Response:
        response = _cors(web.Response(status=204))
        response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response.headers["Access-Control-Max-Age"] = "86400"
        return response

    app.router.add_post(SHORTEN_PATH, shorten)
    app.router.add_get(RESOLVE_PATH, resolve)
    app.router.add_route("OPTIONS", SHORTEN_PATH, shorten_options)
    app.router.add_route("OPTIONS", RESOLVE_PATH, resolve_options)
