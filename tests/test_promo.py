"""Тесты promo-интеграции: парсинг решений, deep-link меток, callback в promo."""

from __future__ import annotations

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from terralogic_bot.promo import (
    parse_promo_data,
    parse_promo_tag,
    promo_draft_keyboard,
    render_promo_draft_text,
    submit_promo_decision,
)
from terralogic_bot.quota import QuotaStore


def test_parse_promo_data():
    assert parse_promo_data("promo:approve:12") == ("approve", 12)
    assert parse_promo_data("promo:skip:3") == ("skip", 3)
    assert parse_promo_data("promo:boom:1") is None
    assert parse_promo_data("promo:approve:x") is None
    assert parse_promo_data("fb:up:50:21:0030210:123") is None
    assert parse_promo_data("") is None


def test_parse_promo_tag():
    assert parse_promo_tag("promo_mos_obl") == "mos_obl"
    assert parse_promo_tag("promo_g") == "g"
    assert parse_promo_tag("promo_") is None
    assert parse_promo_tag("promo_TOO_LONG_TAG_" + "x" * 40) is None
    assert parse_promo_tag("something_else") is None
    assert parse_promo_tag(None) is None


def test_render_and_keyboard():
    text = render_promo_draft_text(
        {"id": 7, "target": "@g", "kind": "post", "text": "Проверка {link}"}
    )
    assert "Promo-черновик #7" in text
    assert "Цель: @g" in text
    assert "пост в группу" in text
    keyboard = promo_draft_keyboard(7)
    callbacks = [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
    ]
    assert callbacks == ["promo:approve:7", "promo:skip:7"]


async def _server(status: int = 200) -> TestClient:
    seen: dict = {}

    async def action(request: web.Request) -> web.Response:
        seen["payload"] = await request.json()
        return web.Response(status=status, text="ok")

    app = web.Application()
    app.router.add_post("/action", action)
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    client.seen = seen  # type: ignore[attr-defined]
    return client


async def test_submit_decision_ok():
    client = await _server(200)
    try:
        ok = await submit_promo_decision(
            callback_url=str(client.make_url("/action")),
            token="secret",
            draft_id=9,
            decision="approve",
        )
        assert ok
        assert client.seen["payload"] == {  # type: ignore[attr-defined]
            "token": "secret",
            "id": 9,
            "decision": "approve",
        }
    finally:
        await client.close()


async def test_submit_decision_conflict_is_false():
    client = await _server(409)
    try:
        ok = await submit_promo_decision(
            callback_url=str(client.make_url("/action")),
            token="secret",
            draft_id=9,
            decision="approve",
        )
        assert not ok
    finally:
        await client.close()


async def test_submit_decision_network_error_is_false():
    # порт 1 — гарантированно закрыт: соединение откажется сразу
    ok = await submit_promo_decision(
        callback_url="http://127.0.0.1:1/action",
        token="secret",
        draft_id=9,
        decision="approve",
    )
    assert not ok


def test_promo_start_recording():
    store = QuotaStore(":memory:")
    try:
        store.record_promo_start(42, "mos_obl")
        store.record_promo_start(42, "mos_obl")  # повтор не дублируется
        store.record_promo_start(43, "mos_obl")
        store.record_promo_start(44, "other_group")
        counts = store.promo_start_counts()
        by_tag = {row["tag"]: row["users"] for row in counts}
        assert by_tag == {"mos_obl": 2, "other_group": 1}
    finally:
        store.close()


def test_record_promo_start_independent_of_users_registry():
    """Метка записывается и для пользователя без записи в users."""
    store = QuotaStore(":memory:")
    try:
        store.record_promo_start(999, "x")
        assert store.promo_start_counts()[0]["users"] == 1
    finally:
        store.close()
