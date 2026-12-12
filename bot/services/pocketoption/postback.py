from __future__ import annotations

import hmac
import ipaddress
import logging
import math
import re
import time
from collections import defaultdict, deque
from typing import Any, Dict

from aiohttp import web

from bot.config import settings
from bot.services.pocketoption.store import PocketOptionStore

log = logging.getLogger(__name__)


POCKET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
MAX_BODY_BYTES = 16 * 1024
MAX_DEPOSIT = 1_000_000
RATE_LIMIT = 60          # requests
RATE_WINDOW_SEC = 60.0   # per minute per IP


class PostbackServer:
    """HTTP receiver for broker postbacks (registration / deposit events).

    Security:
    * shared secret compared in constant time (``hmac.compare_digest``);
    * optional IP allowlist (``POCKETOPTION_POSTBACK_ALLOWED_IPS``, IPs or CIDRs);
    * per-IP rate limit and request body size limit;
    * strict validation of the trader ID and deposit amount.
    """

    def __init__(self):
        self.store = PocketOptionStore(settings.pocketoption_store_path)
        self.secret = settings.pocketoption_postback_secret or ""
        if len(self.secret) < 16:
            raise RuntimeError("POCKETOPTION_POSTBACK_SECRET must be set (at least 16 characters)")
        self.allowed_networks = _parse_networks(settings.pocketoption_postback_allowed_ips)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _client_ip(self, request: web.Request) -> str:
        return request.remote or ""

    def _rate_limited(self, ip: str) -> bool:
        now = time.monotonic()
        hits = self._hits[ip]
        while hits and now - hits[0] > RATE_WINDOW_SEC:
            hits.popleft()
        hits.append(now)
        return len(hits) > RATE_LIMIT

    def _ip_allowed(self, ip: str) -> bool:
        if not self.allowed_networks:
            return True
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        return any(addr in net for net in self.allowed_networks)

    async def handler(self, request: web.Request) -> web.Response:
        ip = self._client_ip(request)
        if self._rate_limited(ip):
            raise web.HTTPTooManyRequests(text="too many requests")
        if not self._ip_allowed(ip):
            log.warning("PocketOption postback rejected: IP %s is not allowed", ip)
            raise web.HTTPForbidden(text="forbidden")

        token = request.query.get("token") or request.headers.get("X-PO-Token") or ""
        if not hmac.compare_digest(token.encode(), self.secret.encode()):
            log.warning("PocketOption postback rejected: invalid token from %s", ip)
            raise web.HTTPForbidden(text="invalid token")

        payload = await _safe_payload(request)
        pocket_id = str(payload.get("pocket_id") or payload.get("user_id") or "").strip()
        if not POCKET_ID_RE.fullmatch(pocket_id):
            raise web.HTTPBadRequest(text="invalid pocket_id")

        event = (payload.get("event") or payload.get("type") or "").lower()
        deposit_value = payload.get("deposit") or payload.get("deposit_amount") or payload.get("amount")

        if event == "registration":
            self.store.mark_registered(pocket_id)
            log.info("PocketOption registration confirmed for %s", pocket_id)
        elif event == "deposit":
            amount = _safe_float(deposit_value)
            if 0 < amount <= MAX_DEPOSIT:
                self.store.record_deposit(pocket_id, amount)
                log.info("PocketOption deposit recorded for %s amount=%.2f", pocket_id, amount)
        else:
            log.info("PocketOption postback got unknown event=%r for %s", event[:32], pocket_id)

        return web.json_response({"ok": True})


async def _safe_payload(request: web.Request) -> Dict[str, Any]:
    try:
        if request.content_type and "json" in request.content_type:
            return await request.json()
        data = await request.post()
        return dict(data or {})
    except Exception:
        return dict(request.rel_url.query)


def _safe_float(value: Any) -> float:
    try:
        number = float(value)
    except Exception:
        return 0.0
    return number if math.isfinite(number) else 0.0


def _parse_networks(raw: str | None) -> list:
    networks = []
    for part in (raw or "").replace(";", ",").split(","):
        part = part.strip()
        if part:
            networks.append(ipaddress.ip_network(part, strict=False))
    return networks


def create_app() -> web.Application:
    server = PostbackServer()
    app = web.Application(client_max_size=MAX_BODY_BYTES)
    path = settings.pocketoption_postback_path or "/pocketoption/postback"
    app.router.add_post(path, server.handler)
    app.router.add_get(path, server.handler)
    return app


def run() -> None:
    port = int(settings.pocketoption_postback_port or 9009)
    web.run_app(create_app(), host="0.0.0.0", port=port)


if __name__ == "__main__":
    run()
