"""Тесты ResultURL-приёмника Robokassa: подпись, зачисление, идемпотентность."""

from __future__ import annotations

import hashlib

import pytest
from aiohttp.test_utils import TestClient, TestServer

from terralogic_bot.quota import QuotaStore
from terralogic_bot.webhook import (
    RESULT_PATH,
    build_webhook_app,
    verify_result_signature,
)

PASSWORD2 = "test-pass-2"


def _signature(out_sum: str, inv_id: str, shp: dict[str, str] | None = None) -> str:
    base = ":".join(
        [out_sum, inv_id, PASSWORD2]
        + [f"{k}={v}" for k, v in sorted((shp or {}).items())]
    )
    return hashlib.md5(base.encode()).hexdigest()


def test_signature_ok() -> None:
    sig = _signature("3000.00", "42", {"Shp_user_id": "111"})
    assert verify_result_signature(
        out_sum="3000.00",
        inv_id="42",
        password2=PASSWORD2,
        signature=sig,
        shp={"Shp_user_id": "111"},
    )


def test_signature_uppercase_hex_accepted() -> None:
    sig = _signature("3000.00", "42").upper()
    assert verify_result_signature(
        out_sum="3000.00",
        inv_id="42",
        password2=PASSWORD2,
        signature=sig,
        shp={},
    )


def test_signature_rejects_tampering() -> None:
    sig = _signature("3000.00", "42", {"Shp_user_id": "111"})
    assert not verify_result_signature(
        out_sum="3000.00",
        inv_id="42",
        password2=PASSWORD2,
        signature=sig,
        shp={"Shp_user_id": "222"},
    )
    assert not verify_result_signature(
        out_sum="3000.01",
        inv_id="42",
        password2=PASSWORD2,
        signature=sig,
        shp={"Shp_user_id": "111"},
    )


@pytest.fixture
def quota() -> QuotaStore:
    store = QuotaStore(":memory:")
    yield store
    store.close()


async def _post(client: TestClient, payload: dict[str, str]) -> tuple[int, str]:
    response = await client.post(RESULT_PATH, data=payload)
    return response.status, await response.text()


def _payload(inv_id: int, user_id: int, out_sum: str = "3000.00") -> dict[str, str]:
    data = {
        "OutSum": out_sum,
        "InvId": str(inv_id),
        "Shp_user_id": str(user_id),
    }
    data["SignatureValue"] = _signature(
        out_sum, str(inv_id), {"Shp_user_id": str(user_id)}
    )
    return data


async def test_result_credits_reports_and_notifies(quota: QuotaStore) -> None:
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )
    notified: list[dict] = []

    async def notify(payment: dict) -> None:
        notified.append(dict(payment))

    app = build_webhook_app(quota=quota, password2=PASSWORD2, notify=notify)
    async with TestClient(TestServer(app)) as client:
        status, body = await _post(client, _payload(inv_id, 111))
    assert status == 200
    assert body == f"OK{inv_id}"
    assert quota.credits(111) == 1
    assert quota.get_payment(inv_id)["status"] == "paid"  # type: ignore[index]
    assert len(notified) == 1
    assert notified[0]["user_id"] == 111
    assert notified[0]["inv_id"] == inv_id


async def test_result_idempotent_second_call_notifies_once(
    quota: QuotaStore,
) -> None:
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )
    calls = 0

    async def notify(payment: dict) -> None:
        nonlocal calls
        calls += 1

    app = build_webhook_app(quota=quota, password2=PASSWORD2, notify=notify)
    async with TestClient(TestServer(app)) as client:
        for _ in range(2):
            status, body = await _post(client, _payload(inv_id, 111))
            assert status == 200
            assert body == f"OK{inv_id}"
    assert quota.credits(111) == 1  # не удвоилось
    assert calls == 1


async def test_result_rejects_bad_signature(quota: QuotaStore) -> None:
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )
    payload = _payload(inv_id, 111)
    payload["SignatureValue"] = "0" * 32
    app = build_webhook_app(quota=quota, password2=PASSWORD2)
    async with TestClient(TestServer(app)) as client:
        status, _ = await _post(client, payload)
    assert status == 400
    assert quota.credits(111) == 0
    assert quota.get_payment(inv_id)["status"] == "pending"  # type: ignore[index]


async def test_result_rejects_unknown_invoice(quota: QuotaStore) -> None:
    app = build_webhook_app(quota=quota, password2=PASSWORD2)
    async with TestClient(TestServer(app)) as client:
        status, _ = await _post(client, _payload(9999, 111))
    assert status == 400


async def test_result_rejects_sum_mismatch(quota: QuotaStore) -> None:
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )
    payload = _payload(inv_id, 111, out_sum="1.00")
    app = build_webhook_app(quota=quota, password2=PASSWORD2)
    async with TestClient(TestServer(app)) as client:
        status, _ = await _post(client, payload)
    assert status == 400
    assert quota.get_payment(inv_id)["status"] == "pending"  # type: ignore[index]


async def test_result_accepts_sum_without_decimals(quota: QuotaStore) -> None:
    """Robokassa шлёт OutSum=3000 вместо 3000.00 — это не mismatch."""
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )
    app = build_webhook_app(quota=quota, password2=PASSWORD2)
    async with TestClient(TestServer(app)) as client:
        status, body = await _post(client, _payload(inv_id, 111, out_sum="3000"))
    assert status == 200
    assert body == f"OK{inv_id}"
    assert quota.credits(111) == 1


async def test_result_rejects_malformed(quota: QuotaStore) -> None:
    app = build_webhook_app(quota=quota, password2=PASSWORD2)
    async with TestClient(TestServer(app)) as client:
        status, _ = await _post(client, {"OutSum": "3000.00"})
    assert status == 400


async def test_result_notify_failure_still_ok(quota: QuotaStore) -> None:
    inv_id = quota.create_payment(
        111, package_code="report1", reports=1, amount_rub=3000.0
    )

    async def notify(payment: dict) -> None:
        raise RuntimeError("telegram недоступен")

    app = build_webhook_app(quota=quota, password2=PASSWORD2, notify=notify)
    async with TestClient(TestServer(app)) as client:
        status, body = await _post(client, _payload(inv_id, 111))
    assert status == 200
    assert body == f"OK{inv_id}"
    assert quota.credits(111) == 1


ALERT_TOKEN = "alert-secret"


def _alert_app(
    quota: QuotaStore, sent: list[str], *, token: str | None = ALERT_TOKEN
):
    async def alert(text: str) -> None:
        sent.append(text)

    return build_webhook_app(
        quota=quota, password2=PASSWORD2, alert=alert, alert_token=token
    )


async def test_system_alert_relays_text(quota: QuotaStore) -> None:
    sent: list[str] = []
    app = _alert_app(quota, sent)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/system-alert", json={"token": ALERT_TOKEN, "text": "pyrgis DOWN"}
        )
    assert response.status == 200
    assert sent == ["pyrgis DOWN"]


async def test_system_alert_rejects_bad_token(quota: QuotaStore) -> None:
    sent: list[str] = []
    app = _alert_app(quota, sent)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/system-alert", json={"token": "wrong", "text": "pyrgis DOWN"}
        )
    assert response.status == 403
    assert sent == []


async def test_system_alert_disabled_without_token(quota: QuotaStore) -> None:
    sent: list[str] = []
    app = _alert_app(quota, sent, token=None)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/system-alert", json={"token": "any", "text": "pyrgis DOWN"}
        )
    assert response.status == 503
    assert sent == []


async def test_system_alert_truncates_long_text(quota: QuotaStore) -> None:
    sent: list[str] = []
    app = _alert_app(quota, sent)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/system-alert", json={"token": ALERT_TOKEN, "text": "x" * 5000}
        )
    assert response.status == 200
    assert len(sent[0]) <= 3501


PROMO_TOKEN = "alert-secret"


def _draft_app(quota: QuotaStore, drafts: list[dict], *, token: str | None):
    async def draft(payload: dict) -> None:
        drafts.append(payload)

    return build_webhook_app(
        quota=quota,
        password2=PASSWORD2,
        alert_token=token,
        draft=draft,
    )


async def test_promo_draft_relays_to_group(quota: QuotaStore) -> None:
    drafts: list[dict] = []
    app = _draft_app(quota, drafts, token=PROMO_TOKEN)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/promo-draft",
            json={
                "token": PROMO_TOKEN,
                "id": 3,
                "target": "@g",
                "kind": "post",
                "text": "Проверка https://t.me/x?start=promo_g",
            },
        )
    assert response.status == 200
    assert drafts == [
        {"id": 3, "target": "@g", "kind": "post", "text": "Проверка https://t.me/x?start=promo_g"}
    ]


async def test_promo_draft_rejects_bad_token(quota: QuotaStore) -> None:
    drafts: list[dict] = []
    app = _draft_app(quota, drafts, token=PROMO_TOKEN)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/promo-draft",
            json={
                "token": "wrong",
                "id": 3,
                "target": "@g",
                "kind": "post",
                "text": "x",
            },
        )
    assert response.status == 403
    assert drafts == []


async def test_promo_draft_disabled_without_token(quota: QuotaStore) -> None:
    drafts: list[dict] = []
    app = _draft_app(quota, drafts, token=None)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/promo-draft",
            json={"token": "any", "id": 3, "target": "@g", "kind": "post", "text": "x"},
        )
    assert response.status == 503


async def test_promo_draft_validates_payload(quota: QuotaStore) -> None:
    drafts: list[dict] = []
    app = _draft_app(quota, drafts, token=PROMO_TOKEN)
    bad_payloads = [
        {"token": PROMO_TOKEN, "id": "x", "target": "@g", "kind": "post", "text": "x"},
        {"token": PROMO_TOKEN, "id": 1, "target": "", "kind": "post", "text": "x"},
        {"token": PROMO_TOKEN, "id": 1, "target": "@g", "kind": "spam", "text": "x"},
        {"token": PROMO_TOKEN, "id": 1, "target": "@g", "kind": "post", "text": ""},
    ]
    async with TestClient(TestServer(app)) as client:
        for payload in bad_payloads:
            response = await client.post("/promo-draft", json=payload)
            assert response.status == 400, payload
    assert drafts == []


async def test_promo_draft_truncates_long_text(quota: QuotaStore) -> None:
    drafts: list[dict] = []
    app = _draft_app(quota, drafts, token=PROMO_TOKEN)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/promo-draft",
            json={
                "token": PROMO_TOKEN,
                "id": 1,
                "target": "@g",
                "kind": "post",
                "text": "y" * 5000,
            },
        )
    assert response.status == 200
    assert len(drafts[0]["text"]) <= 3501
