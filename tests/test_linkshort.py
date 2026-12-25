"""Тесты shortener'а лендинга: нормализация URL, store, HTTP-API."""

from __future__ import annotations

import time

from aiohttp.test_utils import TestClient, TestServer

from terralogic_bot.linkshort import (
    RESOLVE_PATH,
    SHORTEN_PATH,
    RateLimiter,
    ShortLinkStore,
    add_shortener_routes,
    normalize_listing_url,
)
from terralogic_bot.quota import QuotaStore
from terralogic_bot.webhook import build_webhook_app

LISTING = "https://www.avito.ru/domodedovo/zemelnye_uchastki/uchastok_10_sot._izhs_8110049401"


def test_normalize_keeps_allowed_and_forces_https() -> None:
    assert normalize_listing_url("http://www.avito.ru/x/1") == "https://www.avito.ru/x/1"
    assert normalize_listing_url("https://m.avito.ru/x/1") == "https://m.avito.ru/x/1"
    assert normalize_listing_url("https://www.cian.ru/sale/flat/1") is not None
    assert normalize_listing_url("https://domclick.ru/card/sale__1") is not None
    assert normalize_listing_url("https://realty.yandex.ru/offer/1") is not None
    assert normalize_listing_url("https://ya.ru/realty/1") is not None


def test_normalize_strips_fragment_and_keeps_query() -> None:
    assert (
        normalize_listing_url("https://www.avito.ru/x/1?context=ABC#frag")
        == "https://www.avito.ru/x/1?context=ABC"
    )


def test_normalize_rejects_foreign_and_tricky_urls() -> None:
    assert normalize_listing_url("https://evil.com/x") is None
    assert normalize_listing_url("https://avito.ru.evil.com/x") is None
    assert normalize_listing_url("https://yandex.ru/offer/1") is None
    assert normalize_listing_url("ftp://www.avito.ru/x") is None
    assert normalize_listing_url("javascript:alert(1)") is None
    assert normalize_listing_url("") is None
    assert normalize_listing_url("https://www.avito.ru/" + "x" * 3000) is None
    assert normalize_listing_url("https://user:pw@www.avito.ru/x") is not None


def test_store_idempotent_and_lookup(tmp_path) -> None:
    store = ShortLinkStore(tmp_path / "links.sqlite3")
    try:
        code1 = store.get_or_create(LISTING)
        code2 = store.get_or_create(LISTING)
        assert code1 == code2
        row = store.lookup(code1)
        assert row is not None and row["url"] == LISTING
        assert store.lookup("zzz999") is None
    finally:
        store.close()


def test_store_expired_not_reused_and_purged(tmp_path) -> None:
    store = ShortLinkStore(tmp_path / "links.sqlite3")
    try:
        expired = store.get_or_create(LISTING, ttl_s=-10)
        fresh = store.get_or_create(LISTING, ttl_s=3600)
        assert fresh != expired
        # get_or_create подчищает просроченное при вставке нового кода
        assert store.lookup(expired) is None
    finally:
        store.close()


def test_rate_limiter_window() -> None:
    limiter = RateLimiter(2, window_s=60.0)
    now = time.time()
    assert limiter.allow("1.2.3.4", now=now)
    assert limiter.allow("1.2.3.4", now=now + 1)
    assert not limiter.allow("1.2.3.4", now=now + 2)
    assert limiter.allow("5.6.7.8", now=now + 2)
    assert limiter.allow("1.2.3.4", now=now + 61)


async def _api_client(tmp_path, **kw):
    store = ShortLinkStore(tmp_path / "links.sqlite3")
    app = build_webhook_app(quota=QuotaStore(":memory:"), password2="x")
    add_shortener_routes(
        app,
        store=store,
        bot_username="terra_logic_x_bot",
        **kw,
    )
    client = TestClient(TestServer(app))
    await client.start_server()
    return client, store


async def test_shorten_then_resolve_roundtrip(tmp_path) -> None:
    client, store = await _api_client(tmp_path)
    try:
        async with client.post(SHORTEN_PATH, json={"url": LISTING}) as resp:
            assert resp.status == 200
            assert (
                resp.headers["Access-Control-Allow-Origin"]
                == "https://terralogicx.com"
            )
            payload = await resp.json()
        code = payload["code"]
        assert payload["start"] == f"u_{code}"
        assert payload["bot"] == f"https://t.me/terra_logic_x_bot?start=u_{code}"
        # идемпотентность: тот же URL → тот же код
        async with client.post(SHORTEN_PATH, json={"url": LISTING}) as resp:
            assert (await resp.json())["code"] == code
        async with client.get(RESOLVE_PATH, params={"code": code}) as resp:
            assert resp.status == 200
            assert (await resp.json())["url"] == LISTING
    finally:
        await client.close()
        store.close()


async def test_resolve_unknown_and_bad_code(tmp_path) -> None:
    client, store = await _api_client(tmp_path)
    try:
        async with client.get(RESOLVE_PATH, params={"code": "nope00"}) as resp:
            assert resp.status == 404
            assert (await resp.json())["error"] == "not_found"
        async with client.get(RESOLVE_PATH, params={"code": "<script>"}) as resp:
            assert resp.status == 400
            assert (await resp.json())["error"] == "bad_code"
    finally:
        await client.close()
        store.close()


async def test_resolve_expired_returns_410(tmp_path) -> None:
    client, store = await _api_client(tmp_path)
    try:
        code = store.get_or_create(LISTING, ttl_s=-10)
        async with client.get(RESOLVE_PATH, params={"code": code}) as resp:
            assert resp.status == 410
            assert (await resp.json())["error"] == "expired"
    finally:
        await client.close()
        store.close()


async def test_shorten_rejects_bad_input(tmp_path) -> None:
    client, store = await _api_client(tmp_path)
    try:
        async with client.post(
            SHORTEN_PATH,
            data="not-json",
            headers={"Content-Type": "application/json"},
        ) as resp:
            assert resp.status == 400
            assert (await resp.json())["error"] == "bad_json"
        async with client.post(SHORTEN_PATH, json={}) as resp:
            assert (await resp.json())["error"] == "url_required"
        async with client.post(
            SHORTEN_PATH, json={"url": "https://www.avito.ru/" + "x" * 3000}
        ) as resp:
            assert (await resp.json())["error"] == "url_too_long"
        async with client.post(
            SHORTEN_PATH, json={"url": "https://evil.com/x"}
        ) as resp:
            assert (await resp.json())["error"] == "url_not_allowed"
    finally:
        await client.close()
        store.close()


async def test_shorten_rate_limited(tmp_path) -> None:
    client, store = await _api_client(tmp_path, rate_per_hour=2)
    try:
        for attempt in range(2):
            async with client.post(
                SHORTEN_PATH, json={"url": f"https://www.avito.ru/x/{attempt}"}
            ) as resp:
                assert resp.status == 200
        async with client.post(
            SHORTEN_PATH, json={"url": "https://www.avito.ru/x/3"}
        ) as resp:
            assert resp.status == 429
            assert (await resp.json())["error"] == "rate_limited"
    finally:
        await client.close()
        store.close()


async def test_options_preflight(tmp_path) -> None:
    client, store = await _api_client(tmp_path)
    try:
        async with client.options(
            SHORTEN_PATH,
            headers={
                "Origin": "https://terralogicx.com",
                "Access-Control-Request-Method": "POST",
            },
        ) as resp:
            assert resp.status == 204
            assert (
                resp.headers["Access-Control-Allow-Origin"]
                == "https://terralogicx.com"
            )
            assert "POST" in resp.headers["Access-Control-Allow-Methods"]
    finally:
        await client.close()
        store.close()
