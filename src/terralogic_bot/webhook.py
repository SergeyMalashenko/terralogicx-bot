"""Приём ResultURL-уведомлений Robokassa об оплате счетов.

Robokassa отправляет POST с OutSum, InvId, SignatureValue и возвращёнными
Shp_*-параметрами. Подпись считается как
MD5(OutSum:InvId:Пароль#2:Shp_* по алфавиту) — пароль №2 из того же блока
настроек (тестового или боевого), с которым выставлялся счёт. Успешный
ответ — «OK{InvId}»: без него Robokassa считает уведомление недоставленным.

Опрос OpStateExt остаётся запасным каналом: в тестовом режиме он платежей
не видит, поэтому webhook — единственный способ авто-подтверждения в тесте.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from aiohttp import web

from .quota import QuotaStore

LOGGER = logging.getLogger("terralogic_bot")

RESULT_PATH = "/robokassa/result"
ALERT_PATH = "/system-alert"
PROMO_DRAFT_PATH = "/promo-draft"

# notify(payment) — оплаченный счёт целиком: пользователь, сумма, предмет
# заказа. Вызывается один раз на счёт (первое успешное зачисление).
NotifyFn = Callable[[Mapping[str, Any]], Awaitable[None]]

# alert(text) — публикация алерта системного монитора в группу поддержки.
AlertFn = Callable[[str], Awaitable[None]]

# draft(payload) — черновик promo-сервиса в группу поддержки с кнопками
# решения. payload: {"id", "target", "kind", "text"}.
DraftFn = Callable[[Mapping[str, Any]], Awaitable[None]]

_MAX_ALERT_LEN = 3500  # лимит Telegram 4096, оставляем запас
_MAX_DRAFT_LEN = 3500


def verify_result_signature(
    *,
    out_sum: str,
    inv_id: str,
    password2: str,
    signature: str,
    shp: dict[str, str],
) -> bool:
    """Сверка подписи ResultURL (регистр hex-подписи не важен)."""
    base = ":".join(
        [out_sum, inv_id, password2]
        + [f"{key}={value}" for key, value in sorted(shp.items())]
    )
    expected = hashlib.md5(base.encode()).hexdigest()
    return expected.lower() == signature.strip().lower()


def build_webhook_app(
    *,
    quota: QuotaStore,
    password2: str,
    notify: NotifyFn | None = None,
    alert: AlertFn | None = None,
    alert_token: str | None = None,
    draft: DraftFn | None = None,
) -> web.Application:
    """aiohttp-приложение: ResultURL Robokassa + приём системных алертов.

    /system-alert — входная точка для watchdog'а инфраструктуры (монитор
    docker-стека на рабочей станции): принимает {"token", "text"} и
    ретранслирует текст в группу поддержки. Без настроенного
    alert_token endpoint отвечает 503 — фича выключена.

    /promo-draft — приём черновиков promo-сервиса тем же токеном: бот
    публикует их в группу поддержки с кнопками «Опубликовать» /
    «Пропустить», решение уходит обратно в promo callback'ом.
    """

    async def result(request: web.Request) -> web.Response:
        data = await request.post()
        out_sum = (data.get("OutSum") or "").strip()
        inv_id_raw = (data.get("InvId") or "").strip()
        signature = (data.get("SignatureValue") or "").strip()
        shp = {
            key: value for key, value in data.items() if key.lower().startswith("shp_")
        }
        if not out_sum or not inv_id_raw.isdigit() or not signature:
            LOGGER.warning("robokassa result: malformed request: %s", dict(data))
            return web.Response(status=400, text="bad request")
        if not verify_result_signature(
            out_sum=out_sum,
            inv_id=inv_id_raw,
            password2=password2,
            signature=signature,
            shp=shp,
        ):
            LOGGER.warning("robokassa result: bad signature: inv=%s", inv_id_raw)
            return web.Response(status=400, text="bad signature")
        inv_id = int(inv_id_raw)
        payment = quota.get_payment(inv_id)
        if payment is None:
            LOGGER.warning("robokassa result: unknown invoice: inv=%s", inv_id)
            return web.Response(status=400, text="unknown invoice")
        try:
            received_sum = float(out_sum)
        except ValueError:
            LOGGER.warning(
                "robokassa result: bad sum format: inv=%s sum=%r", inv_id, out_sum
            )
            return web.Response(status=400, text="bad sum")
        expected_sum = float(payment["amount_rub"])
        # Robokassa может прислать «3000» вместо «3000.00» — сравниваем числа
        if abs(received_sum - expected_sum) > 0.005:
            LOGGER.warning(
                "robokassa result: sum mismatch: inv=%s got=%s expected=%s",
                inv_id,
                out_sum,
                expected_sum,
            )
            return web.Response(status=400, text="sum mismatch")
        paid = quota.mark_payment_paid(inv_id)
        if paid is None:
            LOGGER.info("robokassa result: already credited: inv=%s", inv_id)
        else:
            LOGGER.info(
                "robokassa result: paid: inv=%s user=%s reports=%s",
                inv_id,
                paid["user_id"],
                paid["reports"],
            )
            if notify is not None:
                try:
                    await notify(paid)
                except Exception:  # уведомление не должно ломать ответ Robokassa
                    LOGGER.exception("robokassa result: notify failed: inv=%s", inv_id)
        return web.Response(text=f"OK{inv_id}")

    async def system_alert(request: web.Request) -> web.Response:
        if alert is None or not alert_token:
            return web.Response(status=503, text="system alert disabled")
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            LOGGER.warning("system-alert: malformed json")
            return web.Response(status=400, text="bad json")
        if str(payload.get("token") or "") != alert_token:
            LOGGER.warning("system-alert: bad token from %s", request.remote)
            return web.Response(status=403, text="bad token")
        text = str(payload.get("text") or "").strip()
        if not text:
            return web.Response(status=400, text="empty text")
        if len(text) > _MAX_ALERT_LEN:
            text = text[:_MAX_ALERT_LEN] + "…"
        try:
            await alert(text)
        except Exception:
            LOGGER.exception("system-alert: deliver failed")
            return web.Response(status=502, text="deliver failed")
        LOGGER.info("system-alert: relayed to support group")
        return web.Response(text="OK")

    async def promo_draft(request: web.Request) -> web.Response:
        if draft is None or not alert_token:
            return web.Response(status=503, text="promo draft disabled")
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            LOGGER.warning("promo-draft: malformed json")
            return web.Response(status=400, text="bad json")
        if str(payload.get("token") or "") != alert_token:
            LOGGER.warning("promo-draft: bad token from %s", request.remote)
            return web.Response(status=403, text="bad token")
        draft_id_raw = payload.get("id")
        try:
            draft_id = int(draft_id_raw)
        except (TypeError, ValueError):
            return web.Response(status=400, text="bad id")
        target = str(payload.get("target") or "").strip()
        kind = str(payload.get("kind") or "").strip()
        text = str(payload.get("text") or "").strip()
        if not target or kind not in {"post", "comment"} or not text:
            return web.Response(status=400, text="bad draft payload")
        if len(text) > _MAX_DRAFT_LEN:
            text = text[:_MAX_DRAFT_LEN] + "…"
        try:
            await draft(
                {"id": draft_id, "target": target, "kind": kind, "text": text}
            )
        except Exception:
            LOGGER.exception("promo-draft: deliver failed: id=%s", draft_id)
            return web.Response(status=502, text="deliver failed")
        LOGGER.info(
            "promo-draft: relayed to support group: id=%s kind=%s target=%s",
            draft_id,
            kind,
            target,
        )
        return web.Response(text="OK")

    app = web.Application()
    app.router.add_post(RESULT_PATH, result)
    app.router.add_post(ALERT_PATH, system_alert)
    app.router.add_post(PROMO_DRAFT_PATH, promo_draft)
    return app


async def start_webhook(app: web.Application, *, host: str, port: int) -> web.AppRunner:
    """Поднять HTTP-сервер; вернуть runner для последующего cleanup()."""
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, host=host, port=port).start()
    LOGGER.info("robokassa webhook listening: http://%s:%s%s", host, port, RESULT_PATH)
    return runner
