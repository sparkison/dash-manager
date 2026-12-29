"""Checks that someone who came through the tunnel got past Cloudflare Access, instead of trusting that it's there.

Access signs a token for everyone it lets in and adds it to each request:
https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/
"""
import asyncio
import logging
import time

import httpx
import jwt

from .db import Database

log = logging.getLogger("dash-manager")
HEADER = "cf-access-jwt-assertion"
KEYS_FOR = 86400  # seconds; Cloudflare changes them every few weeks
RETRY = 60


class AccessError(Exception):
    pass


class Access:
    def __init__(self, db: Database):
        self.db = db
        self._keys: dict[str, jwt.PyJWK] = {}
        self._read_at = self._tried_at = float("-inf")
        self._lock = asyncio.Lock()

    @property
    def settings(self) -> dict:
        return self.db.get_setting("access") or {"team": "", "audience": ""}

    @property
    def on(self) -> bool:
        return bool(self.settings["audience"])

    async def save(self, team: str, audience: str) -> None:
        """Both, or neither to turn it off."""
        if bool(team) != bool(audience):
            raise AccessError("Fill in both the team and the audience tag, or neither")
        async with self._lock:
            keys = await self._download(team) if team else {}
            self.db.set_setting("access", {"team": team, "audience": audience})
            self._keys, self._read_at = keys, time.monotonic()

    async def allows(self, token: str | None) -> bool:
        if not token or not self.on:
            return False
        try:
            key = await self._key(jwt.get_unverified_header(token).get("kid"))
            if not key:
                return False
            jwt.decode(token, key, algorithms=["RS256"], audience=self.settings["audience"],
                       issuer=self._issuer(self.settings["team"]), options={"require": ["exp", "iss", "aud"]})
        except jwt.PyJWTError:
            return False
        return True

    @staticmethod
    def _issuer(team: str) -> str:
        return f"https://{team}.cloudflareaccess.com"

    async def _key(self, name: str | None) -> jwt.PyJWK | None:
        def due() -> bool:
            now = time.monotonic()
            return (name not in self._keys or now - self._read_at > KEYS_FOR) and now - self._tried_at > RETRY
        if due():
            async with self._lock:
                if due():  # someone else may have just done it
                    self._tried_at = time.monotonic()
                    try:
                        self._keys = await self._download(self.settings["team"])
                        self._read_at = time.monotonic()
                    except AccessError as e:
                        log.warning("%s", e)  # the ones from before still count
        return self._keys.get(name)

    async def _download(self, team: str) -> dict[str, jwt.PyJWK]:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                res = await client.get(f"{self._issuer(team)}/cdn-cgi/access/certs")
            res.raise_for_status()
            return {k.key_id: k for k in jwt.PyJWKSet.from_dict(res.json()).keys if k.key_id}
        except (httpx.HTTPError, ValueError, AttributeError, jwt.PyJWTError) as e:
            raise AccessError(f"Cloudflare has no login keys for the team “{team}”, or can’t be reached") from e
