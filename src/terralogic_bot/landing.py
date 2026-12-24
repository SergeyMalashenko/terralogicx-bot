"""Deep-link payload с лендинга terralogicx.com (?start=kn_/geo_/u_<код>).

Контракт start-параметра Telegram ограничен [A-Za-z0-9_-], поэтому:
  kn_<КН с дефисами>  — «kn_50-04-0101601-896» → «50:04:0101601:896»;
  geo_<lat>_<lon>     — точка как «p»: «geo_55p488626_38p009447»
                        → «55.488626, 38.009447»;
  u_<код>             — ссылка на объявление через shortener лендинга
                        (не влезает в лимит payload 64 символа).
"""

from __future__ import annotations

import logging
import re

import aiohttp

LOGGER = logging.getLogger("terralogic_bot")

_PAYLOAD_KN_RE = re.compile(r"^kn_(\d{2})-(\d{2})-(\d{6,7})-(\d{1,6})$")
_PAYLOAD_GEO_RE = re.compile(r"^geo_(\d{1,2})p(\d+)_(\d{1,3})p(\d+)$")
_PAYLOAD_CODE_RE = re.compile(r"^u_([A-Za-z0-9]{4,16})$")


def parse_landing_payload(args: str | None) -> tuple[str, str] | None:
    """Payload лендинга → (kind, value); не лендинг → None.

    ("text", <КН или «lat, lon»>) — текст для штатного пайплайна ввода;
    ("code", <код>) — требует resolve через эндпоинт лендинга.
    """
    if not args:
        return None
    payload = args.strip()
    match = _PAYLOAD_KN_RE.match(payload)
    if match:
        return "text", ":".join(match.groups())
    match = _PAYLOAD_GEO_RE.match(payload)
    if match:
        lat = f"{match.group(1)}.{match.group(2)}"
        lon = f"{match.group(3)}.{match.group(4)}"
        return "text", f"{lat}, {lon}"
    match = _PAYLOAD_CODE_RE.match(payload)
    if match:
        return "code", match.group(1)
    return None


async def resolve_landing_code(
    resolve_url: str, code: str, *, timeout_s: float = 10.0
) -> str | None:
    """u_<код> → исходная ссылка через resolve-эндпоинт лендинга.

    None — код не найден или эндпоинт недоступен (вызывающий отвечает
    пользователю ошибкой).
    """
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=timeout_s)
        ) as session, session.get(
            resolve_url, params={"code": code}
        ) as response:
            if response.status != 200:
                LOGGER.warning(
                    "landing resolve %s -> HTTP %s", code, response.status
                )
                return None
            payload = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
        LOGGER.warning("landing resolve %s failed: %s", code, exc)
        return None
    url = payload.get("url") if isinstance(payload, dict) else None
    return str(url) if url else None
