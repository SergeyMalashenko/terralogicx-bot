"""Приём черновиков promo-сервиса и решения из группы поддержки.

Promo (Telethon-userbot) планирует рекламные сообщения и ждёт ручного
подтверждения. Бот публикует черновик в группу поддержки с кнопками
«Опубликовать» / «Пропустить»; нажатие уходит callback'ом в promo
(PROMO_CALLBACK_URL, общий секрет — SYSTEM_ALERT_TOKEN).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

import aiohttp
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

LOGGER = logging.getLogger("terralogic_bot")

PROMO_CALLBACK_PREFIX = "promo"
_PROMO_DECISIONS = {"approve", "skip"}

_KIND_LABELS = {"post": "пост в группу", "comment": "комментарий в канал"}

_PROMO_TAG_RE = re.compile(r"^promo_([a-z0-9_]{1,32})$")


def parse_promo_tag(args: str | None) -> str | None:
    """Deep-link «promo_mos_obl» → 'mos_obl'; не promo-ссылка → None."""
    if not args:
        return None
    match = _PROMO_TAG_RE.match(args.strip())
    return match.group(1) if match else None


def parse_promo_data(data: str) -> tuple[str, int] | None:
    """callback_data «promo:approve:12» → ('approve', 12); мусор → None."""
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != PROMO_CALLBACK_PREFIX:
        return None
    decision, raw_id = parts[1], parts[2]
    if decision not in _PROMO_DECISIONS or not raw_id.isdigit():
        return None
    return decision, int(raw_id)


def promo_draft_keyboard(draft_id: int) -> InlineKeyboardMarkup:
    """Кнопки решения под черновиком в группе поддержки."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Опубликовать",
                    callback_data=f"{PROMO_CALLBACK_PREFIX}:approve:{draft_id}",
                ),
                InlineKeyboardButton(
                    text="⏭ Пропустить",
                    callback_data=f"{PROMO_CALLBACK_PREFIX}:skip:{draft_id}",
                ),
            ]
        ]
    )


def render_promo_draft_text(payload: Mapping[str, Any]) -> str:
    """Текст сообщения с черновиком для группы поддержки."""
    kind = _KIND_LABELS.get(str(payload.get("kind")), str(payload.get("kind")))
    return (
        f"📣 Promo-черновик #{payload.get('id')}\n"
        f"Цель: {payload.get('target')}\n"
        f"Тип: {kind}\n\n"
        f"{payload.get('text')}"
    )


async def submit_promo_decision(
    *, callback_url: str, token: str | None, draft_id: int, decision: str
) -> bool:
    """Передать решение в promo-сервис; False при сетевой ошибке/неприятии."""
    payload = {
        "token": token or "",
        "id": draft_id,
        "decision": decision,
    }
    try:
        async with (
            aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=10)
            ) as session,
            session.post(callback_url, json=payload) as response,
        ):
            if response.status == 200:
                return True
            LOGGER.warning(
                "promo callback: status %s (draft=%s decision=%s)",
                response.status,
                draft_id,
                decision,
            )
            return False
    except (aiohttp.ClientError, TimeoutError) as exc:
        LOGGER.warning("promo callback failed: %s", exc)
        return False
