"""Protects the service: API key, size of a request, number of requests. Writes one log line for each request.

AASTHA_API_KEYS          keys, separated by commas (two at once allow a change without a break). Sent in the header X-API-Key,
                         or as "Authorization: Bearer ..." (Prometheus)
AASTHA_MAX_BODY_MB       largest request, default 40
AASTHA_RATE_PER_MINUTE   requests a minute for each key, or for each address without a valid key; default 120, 0 = no limit
AASTHA_ENV=production    the service does not start without an API key and an HMAC key of at least 24 characters
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass

from .observe import CALLER, record

log = logging.getLogger(__name__)
OPEN_PATHS = {"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}  # no campaign data in any of them
MIN_SECRET = 24


@dataclass(frozen=True)
class Settings:
    keys: tuple[str, ...] = ()
    max_body: int = 40 * 1024 * 1024
    per_minute: int = 120


def load_settings(env=os.environ) -> Settings:
    keys = tuple(k.strip() for k in env.get("AASTHA_API_KEYS", "").split(",") if k.strip())
    if env.get("AASTHA_ENV", "").lower() == "production":
        if not keys or any(len(k) < MIN_SECRET for k in keys) or len(env.get("AASTHA_HMAC_KEY", "")) < MIN_SECRET:
            raise RuntimeError(f"AASTHA_ENV=production needs AASTHA_API_KEYS and AASTHA_HMAC_KEY, each with at least {MIN_SECRET} characters.")
    elif not keys:
        log.warning("AASTHA_API_KEYS is not set: everybody who can reach this service can use it.")
    return Settings(keys, int(float(env.get("AASTHA_MAX_BODY_MB", "40")) * 1024 * 1024), int(env.get("AASTHA_RATE_PER_MINUTE", "120")))


class RateLimit:
    """Token bucket: `per_minute` requests at once, refilled evenly. Kept in the memory of this process."""

    def __init__(self, per_minute: int, clock=time.monotonic) -> None:
        self.per_minute, self.clock, self.buckets = per_minute, clock, {}

    def wait(self, who: str) -> float:
        """0 if the request is allowed, else the seconds until the next one is."""
        if not self.per_minute:
            return 0.0
        now, rate = self.clock(), self.per_minute / 60
        if len(self.buckets) > 10_000:  # callers whose bucket is full again need no entry
            self.buckets = {k: v for k, v in self.buckets.items() if v[0] + (now - v[1]) * rate < self.per_minute}
        left, last = self.buckets.get(who, (float(self.per_minute), now))
        left = min(float(self.per_minute), left + (now - last) * rate)
        allowed = left >= 1
        self.buckets[who] = (left - allowed, now)
        return 0.0 if allowed else (1 - left) / rate


class Guard:
    def __init__(self, app, settings: Settings) -> None:
        self.app, self.s, self.limit = app, settings, RateLimit(settings.per_minute)

    async def __call__(self, scope, receive, send) -> None:
        # /demo exists only without keys and loads many small files
        if scope["type"] != "http" or scope["path"] in OPEN_PATHS or scope["path"].startswith("/demo"):
            return await self.app(scope, receive, send)
        headers, start, status = dict(scope["headers"]), time.monotonic(), 500
        sent = headers.get(b"x-api-key") or headers.get(b"authorization", b"").removeprefix(b"Bearer ")
        # part of the hash of the key: tells the callers apart without showing the key
        valid = [hashlib.sha256(k.encode()).hexdigest()[:8] for k in self.s.keys if hmac.compare_digest(k.encode(), sent)]
        caller = f"key-{valid[0]}" if valid else "no-key"
        given = headers.get(b"x-request-id", b"").decode("latin-1")
        request_id = given if re.fullmatch(r"[\w.-]{1,64}", given, re.ASCII) else uuid.uuid4().hex

        async def answer(m):
            nonlocal status
            if m["type"] == "http.response.start":
                status = m["status"]
                m = m | {"headers": [*m.get("headers", []), (b"x-request-id", request_id.encode())]}
            await send(m)

        token = CALLER.set(caller)
        try:
            who = caller if valid else f"address {(scope.get('client') or ('unknown',))[0]}"
            await self._handle(scope, receive, answer, headers, who, bool(valid))
        finally:
            CALLER.reset(token)
            path = getattr(scope.get("route"), "path", "other")  # with {campaign_id}, not the ID itself
            record(request_id, caller, scope["method"], path, status, time.monotonic() - start)

    async def _handle(self, scope, receive, send, headers: dict, who: str, valid: bool) -> None:
        wait = self.limit.wait(who)
        if wait:
            return await _refuse(send, 429, "Too many requests.", [(b"retry-after", str(int(wait) + 1).encode())])
        if self.s.keys and not valid:
            return await _refuse(send, 401, "Send a valid API key in the header X-API-Key.")

        too_large = f"The request is larger than {self.s.max_body / 1024 / 1024:g} MB."
        size = headers.get(b"content-length", b"")
        if size.isdigit() and int(size) > self.s.max_body:
            return await _refuse(send, 413, too_large)
        body, more = bytearray(), True
        while more:  # a request without content-length is counted while it arrives
            m = await receive()
            if m["type"] == "http.disconnect":
                return None
            body += m.get("body", b"")
            more = m.get("more_body", False)
            if len(body) > self.s.max_body:
                return await _refuse(send, 413, too_large)
        done = False

        async def replay():
            nonlocal done
            if done:
                return await receive()
            done = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, replay, send)


async def _refuse(send, status: int, text: str, headers: list = []) -> None:  # noqa: B006 - never changed
    body = json.dumps({"detail": text}).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), *headers]})
    await send({"type": "http.response.body", "body": body})
