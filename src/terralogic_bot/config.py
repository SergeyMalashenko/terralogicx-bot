"""Конфигурация бота из переменных окружения (без секретов в коде)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    terralogic_mcp_url: str
    request_timeout_s: float
    max_concurrent_reports: int
    log_level: str
    telegram_proxy: str | None = None
    support_group_id: int | None = None
    support_session_ttl_s: float = 3600.0
    support_db_path: str = "data/support.sqlite3"
    report_limit: int = 0
    unlimited_user_ids: frozenset[int] = frozenset()
    quota_db_path: str = "data/quota.sqlite3"
    robokassa_merchant_login: str | None = None
    robokassa_password1: str | None = None
    robokassa_password2: str | None = None
    robokassa_test: bool = True
    robokassa_webhook_host: str = "127.0.0.1"
    robokassa_webhook_port: int = 0
    # общий секрет для /system-alert (алерты системного монитора в группу
    # поддержки); пусто — endpoint выключен
    system_alert_token: str | None = None
    demo_report_path: str | None = None
    offer_url: str | None = None
    privacy_url: str | None = None
    offer_version: str | None = None
    offer_text_path: str = "assets/TerraLogicX_Public_Offer.md"
    # URL callback-сервера promo-сервиса (кнопки «Опубликовать»/«Пропустить»
    # в группе поддержки); пусто — promo-кнопки отвечают ошибкой
    promo_callback_url: str | None = None
    # resolve-эндпоинт shortener'а лендинга (u_<код> → ссылка); пусто —
    # короткие ссылки не разворачиваются. Не нужен, когда shortener
    # развёрнут локально (landing_shorten_enabled) — бот резолвит коды
    # напрямую из общего store
    landing_resolve_url: str | None = "https://terralogicx.com/api/resolve.php"
    # shortener лендинга на сервере бота (POST /api/shorten, GET
    # /api/resolve на webhook-порту): ссылки объявлений u_<код> → URL
    landing_shorten_enabled: bool = True
    links_db_path: str = "data/links.sqlite3"
    landing_cors_origin: str = "https://terralogicx.com"
    landing_link_ttl_s: float = 7 * 24 * 3600
    landing_shorten_rate_per_hour: int = 30
    telegram_bot_username: str = "terra_logic_x_bot"

    @property
    def payments_enabled(self) -> bool:
        return bool(
            self.robokassa_merchant_login
            and self.robokassa_password1
            and self.robokassa_password2
        )

    @property
    def webhook_enabled(self) -> bool:
        return self.payments_enabled and self.robokassa_webhook_port > 0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        if env is None:
            from dotenv import load_dotenv

            load_dotenv()  # .env рядом с запуском; реальные env-переменные важнее
        source = os.environ if env is None else env
        token = (source.get("TELEGRAM_BOT_TOKEN") or "").strip()
        if not token:
            raise RuntimeError(
                "TELEGRAM_BOT_TOKEN не задан — получите токен у @BotFather"
            )
        raw_group = (source.get("SUPPORT_GROUP_ID") or "").strip()
        support_group_id: int | None = None
        if raw_group:
            try:
                support_group_id = int(raw_group)
            except ValueError as exc:
                raise RuntimeError(
                    "SUPPORT_GROUP_ID должен быть целым числом "
                    "(id группы, например -1001234567890)"
                ) from exc
        unlimited_user_ids: set[int] = set()
        raw_unlimited = (source.get("UNLIMITED_USER_IDS") or "").strip()
        if raw_unlimited:
            try:
                unlimited_user_ids = {
                    int(item) for item in raw_unlimited.split(",") if item.strip()
                }
            except ValueError as exc:
                raise RuntimeError(
                    "UNLIMITED_USER_IDS должен быть списком id через запятую, "
                    "например 123456789,987654321"
                ) from exc
        return cls(
            telegram_bot_token=token,
            terralogic_mcp_url=source.get(
                "TERRALOGIC_MCP_URL", "http://127.0.0.1:8004/mcp"
            ),
            request_timeout_s=float(source.get("TERRALOGIC_REQUEST_TIMEOUT_S", "900")),
            max_concurrent_reports=int(source.get("MAX_CONCURRENT_REPORTS", "2")),
            log_level=source.get("LOG_LEVEL", "INFO"),
            telegram_proxy=(source.get("TELEGRAM_PROXY") or "").strip() or None,
            support_group_id=support_group_id,
            support_session_ttl_s=float(source.get("SUPPORT_SESSION_TTL_S", "3600")),
            support_db_path=source.get("SUPPORT_DB_PATH", "data/support.sqlite3"),
            report_limit=int(source.get("REPORT_LIMIT", "0")),
            unlimited_user_ids=frozenset(unlimited_user_ids),
            quota_db_path=source.get("QUOTA_DB_PATH", "data/quota.sqlite3"),
            robokassa_merchant_login=(
                source.get("ROBOKASSA_MERCHANT_LOGIN") or ""
            ).strip()
            or None,
            robokassa_password1=(source.get("ROBOKASSA_PASSWORD1") or "").strip()
            or None,
            robokassa_password2=(source.get("ROBOKASSA_PASSWORD2") or "").strip()
            or None,
            robokassa_test=(source.get("ROBOKASSA_TEST", "1") or "1").strip()
            not in {"0", "false", "no"},
            robokassa_webhook_host=(
                source.get("ROBOKASSA_WEBHOOK_HOST") or "127.0.0.1"
            ).strip(),
            robokassa_webhook_port=int(
                (source.get("ROBOKASSA_WEBHOOK_PORT") or "0").strip() or "0"
            ),
            system_alert_token=(source.get("SYSTEM_ALERT_TOKEN") or "").strip()
            or None,
            demo_report_path=(source.get("DEMO_REPORT_PATH") or "").strip() or None,
            offer_url=(source.get("OFFER_URL") or "").strip() or None,
            privacy_url=(source.get("PRIVACY_URL") or "").strip() or None,
            offer_version=(source.get("OFFER_VERSION") or "").strip() or None,
            offer_text_path=(
                source.get("OFFER_TEXT_PATH")
                or "assets/TerraLogicX_Public_Offer.md"
            ).strip(),
            promo_callback_url=(source.get("PROMO_CALLBACK_URL") or "").strip()
            or None,
            landing_resolve_url=(
                source.get("LANDING_RESOLVE_URL")
                or "https://terralogicx.com/api/resolve.php"
            ).strip()
            or None,
            landing_shorten_enabled=(
                source.get("LANDING_SHORTEN_ENABLED", "1") or "1"
            ).strip()
            not in {"0", "false", "no"},
            links_db_path=source.get("LANDING_LINKS_DB_PATH", "data/links.sqlite3"),
            landing_cors_origin=(
                source.get("LANDING_CORS_ORIGIN") or "https://terralogicx.com"
            ).strip(),
            landing_link_ttl_s=float(
                source.get("LANDING_LINK_TTL_S", str(7 * 24 * 3600))
            ),
            landing_shorten_rate_per_hour=int(
                source.get("LANDING_SHORTEN_RATE_PER_HOUR", "30")
            ),
            telegram_bot_username=(
                source.get("TELEGRAM_BOT_USERNAME") or "terra_logic_x_bot"
            ).strip(),
        )
