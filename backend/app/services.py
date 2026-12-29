"""Cards for things that run somewhere else: a plain link with a light, or one that also reads some numbers.

Each kind only needs a function that turns that service's own answers into a Summary; the rest is the same for all.
Services are only read. Their keys stay here: they aren't sent to a browser or written to a log.
"""
import asyncio
import hashlib
import html
import ipaddress
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from .db import Database
from .summaries import Notice, Recent, Stat, Summary

log = logging.getLogger("dash-manager")
EVERY = 60  # seconds
ICON_EVERY = 24 * 60 * 60
MAX_SERVICES = 50
MAX_ICON = 1024 * 1024
ICON_TYPES = {"image/svg+xml": "svg", "image/png": "png", "image/webp": "webp", "image/jpeg": "jpg",
              "image/x-icon": "ico", "image/vnd.microsoft.icon": "ico"}
DAY = 86400


class ServiceError(Exception):
    """Something to tell the person setting it up. Never holds the key."""

    def __init__(self, text: str, online: bool = False):
        super().__init__(text)
        self.online = online  # it's there, but something else is wrong


def tidy_url(text: str) -> str:
    url = text.strip().rstrip("/")
    try:
        parts = urlsplit(url)
        fine = parts.scheme in ("http", "https") and parts.hostname and not parts.username and parts.port != 0
    except ValueError:
        fine = False
    if not fine or parts.query or parts.fragment or any(c.isspace() for c in url):
        raise ServiceError("That isn’t an address. It should look like http://192.168.1.50:9925")
    return url


def only_at_home(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".localhost"))


# --- what each kind shows --------------------------------------------------------------
class Reader:
    """Asks one service, and turns whatever goes wrong into a sentence."""

    def __init__(self, client: httpx.AsyncClient, name: str):
        self.client, self.name = client, name

    async def get(self, path: str, **params: Any) -> Any:
        try:
            res = await self.client.get(path, params=params)
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise ServiceError(f"Couldn’t reach {self.name}") from e
        if res.status_code >= 500:
            raise ServiceError(f"{self.name} answered {res.status_code}")
        if res.is_redirect:
            raise ServiceError("That address sends visitors to another page. If a login is in front of it, use its "
                               "address at home for reading", online=True)
        if res.status_code == 401:
            raise ServiceError(f"{self.name} didn’t accept the key", online=True)
        if res.status_code in (403, 404):
            raise ServiceError(f"{self.name} doesn’t show that to this key, or this isn’t {self.name}", online=True)
        try:
            res.raise_for_status()
            return res.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ServiceError(f"That address doesn’t answer like {self.name}", online=True) from e


def _utc(text: str) -> int:
    at = datetime.fromisoformat(text)
    return int((at if at.tzinfo else at.replace(tzinfo=UTC)).timestamp())


async def mealie(ask: Reader) -> tuple[str, Summary]:
    about, totals, meals, items, newest = await asyncio.gather(
        ask.get("/api/app/about"),
        ask.get("/api/households/statistics"),
        ask.get("/api/households/mealplans/today"),
        ask.get("/api/households/shopping/items", perPage=1, queryFilter="checked = false"),
        ask.get("/api/recipes", perPage=5, orderBy="createdAt", orderDirection="desc"),
    )
    planned = [(m["entryType"], (m.get("recipe") or {}).get("name") or m.get("title") or m.get("text") or "")
               for m in meals]
    planned = [(kind, name.strip()) for kind, name in planned if name.strip()]
    stats = [
        Stat(label=planned[0][0].capitalize() if len(planned) == 1 else "Today",
             value=(", ".join(name for _, name in planned) or "Not planned")[:80]),
        Stat(label="To buy", value=f"{items['total']:,}"),
        Stat(label="Recipes", value=f"{totals['totalRecipes']:,}"),
    ]
    recent = [Recent(at=_utc(r["createdAt"]), text=f"New recipe: {r['name']}"[:300])
              for r in newest["items"] if r.get("createdAt")]
    return str(about["version"]), Summary(stats=stats, recent=recent)


def _length(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


async def audiobookshelf(ask: Reader) -> tuple[str, Summary]:
    status = await ask.get("/status")
    libraries = await ask.get("/api/libraries", include="stats")
    try:
        opened, played = await asyncio.gather(
            ask.get("/api/sessions/open"),
            ask.get("/api/sessions", itemsPerPage=300, sort="updatedAt", desc=1))
    except ServiceError as e:  # it answers 404 to anyone else
        if not e.online:
            raise
        raise ServiceError("Use a key that belongs to an admin account. Others can’t see who’s listening",
                           online=True) from e
    now = time.time()
    # players report back every so often, but a session stays open for a day and a half after the last time
    listening = {(s.get("user") or {}).get("username") or "Someone" for s in opened["sessions"]
                 if now - s["updatedAt"] / 1000 < 5 * 60}
    week = sum(s["timeListening"] or 0 for s in played["sessions"] if now - s["updatedAt"] / 1000 < 7 * DAY)
    totals = {"book": 0, "podcast": 0}
    for library in libraries["libraries"]:
        totals[library["mediaType"]] += (library.get("stats") or {}).get("totalItems") or 0
    stats = [
        Stat(label="Listening now", value=(", ".join(sorted(listening)) or "No one")[:80]),
        Stat(label="Past 7 days", value=_length(week)),
        *(Stat(label=label, value=f"{totals[kind]:,}") for kind, label in (("book", "Books"), ("podcast", "Podcasts"))
          if totals[kind] or (kind == "book" and not totals["podcast"])),
    ]
    recent, seen = [], set()
    for s in played["sessions"]:  # newest first, and once for each book someone is in
        who, title = (s.get("user") or {}).get("username") or "Someone", s["displayTitle"] or "something"
        if (who, title) in seen or (s["timeListening"] or 0) < 60:
            continue
        seen.add((who, title))
        done = s["duration"] and s["currentTime"] >= s["duration"] * 0.98
        recent.append(Recent(at=int(s["updatedAt"] / 1000),
                             text=f"{who} {'finished' if done else 'listened to'} {title}"[:300]))
    return str(status["serverVersion"]), Summary(stats=stats, recent=recent[:5])


KINDS: dict[str, tuple[str, str, Callable[[Reader], Awaitable[tuple[str, Summary]]] | None]] = {
    "link": ("", "", None),
    "mealie": ("Mealie", "Recipes and meal plans", mealie),
    "audiobookshelf": ("Audiobookshelf", "Audiobooks and podcasts", audiobookshelf),
}


async def read(service: dict) -> tuple[str, Summary]:
    """Its version and its numbers. A plain link has neither, and only has to answer."""
    name, _, reader = KINDS[service["kind"]]
    if not reader:
        try:
            # nothing secret is sent, and plenty of devices at home have a certificate they made themselves
            async with (httpx.AsyncClient(timeout=15, trust_env=False, verify=False) as client,  # noqa: S501
                        client.stream("GET", service["address"]) as res):
                if res.status_code >= 500:
                    raise ServiceError(f"It answered {res.status_code}")
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise ServiceError("Couldn’t reach it") from e
        return "", Summary()
    headers = {"Authorization": f"Bearer {service['key']}", "Accept": "application/json", "User-Agent": "dash-manager"}
    async with httpx.AsyncClient(base_url=service["address"], headers=headers, timeout=15, trust_env=False) as client:
        try:
            return await reader(Reader(client, name))
        except (KeyError, TypeError, ValueError, AttributeError) as e:  # a version that answers differently
            log.warning("Reading %s: %s", name, type(e).__name__)
            raise ServiceError(f"This version of {name} answers in a way dash-manager doesn’t know",
                               online=True) from e


# --- logos -----------------------------------------------------------------------------
class IconLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found: list[tuple[int, str]] = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        rel = a.get("rel", "").lower().split()
        if tag != "link" or not a.get("href") or not {"icon", "apple-touch-icon"} & set(rel):
            return
        href = a["href"].lower().split("?")[0]
        rank = 0 if href.endswith(".svg") else 1 if "apple-touch-icon" in rel else 2 if href.endswith(".png") else 3
        self.found.append((rank, a["href"]))


async def find_icon(address: str) -> tuple[str, bytes] | None:
    """The logo a service gives browsers. Asked for without its key."""
    async def fetch(client: httpx.AsyncClient, url: str) -> tuple[httpx.Response, bytes]:
        async with client.stream("GET", url) as res:
            data = bytearray()
            async for chunk in res.aiter_bytes():
                data += chunk
                if len(data) > MAX_ICON:
                    raise ValueError("too big")
            return res, bytes(data)

    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False, verify=False, follow_redirects=True,  # noqa: S501
                                     max_redirects=5) as client:
            page, body = await fetch(client, address)
            links = IconLinks()
            links.feed(body.decode("utf-8", "replace"))
            for href in [h for _, h in sorted(links.found, key=lambda f: f[0])] + ["/favicon.ico"]:
                url = urljoin(str(page.url), href)
                if urlsplit(url).netloc != page.url.netloc.decode():
                    continue
                res, data = await fetch(client, url)
                kind = ICON_TYPES.get(res.headers.get("content-type", "").split(";")[0].strip().lower())
                if res.status_code == 200 and data and kind:
                    return kind, data
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        pass
    return None


def letter(service: dict) -> bytes:
    hue = int(hashlib.sha256(service["id"].encode()).hexdigest(), 16) % 360
    first = html.escape(service["name"][:1].upper())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" '
            f'fill="hsl({hue} 55% 42%)"/><text x="32" y="33" fill="#fff" font-family="system-ui, sans-serif" '
            f'font-size="34" font-weight="600" text-anchor="middle" dominant-baseline="central">{first}</text></svg>'
            ).encode()


# --- all of them -----------------------------------------------------------------------
class Services:
    def __init__(self, db: Database, icons: Path):
        self.db, self.icons = db, icons
        self._asked: dict[str, float] = {}
        self._icon_asked: dict[str, float] = {}
        self._states: dict[str, dict] = db.get_setting("service_states", {})

    def all(self) -> list[dict]:
        return self.db.get_setting("services", [])

    def one(self, service_id: str) -> dict | None:
        return next((s for s in self.all() if s["id"] == service_id), None)

    def state(self, service_id: str) -> dict:
        return self._states.get(service_id) or {"online": False, "at": None, "error": None, "version": "",
                                                "summary": None}

    def details(self) -> list[dict]:
        """For the admin page: whether there's a key, not which."""
        return [{**{k: v for k, v in s.items() if k != "key"}, "has_key": bool(s["key"]),
                 **{k: self.state(s["id"])[k] for k in ("online", "at", "error", "version")}} for s in self.all()]

    def notices(self, service: dict) -> list[dict]:
        state = self.state(service["id"])
        summary = (state["summary"] or {}).get("notices", [])
        if state["online"] and state["error"]:  # when it's down, the card already says so
            return [Notice(id="connection", level="warning", text=state["error"]).model_dump(), *summary]
        return summary

    async def save(self, service_id: str | None, fields: dict) -> str | None:
        """Tries it first when it's new or connects differently. Its id, or None if it isn't there anymore."""
        old = self.one(service_id) if service_id else None
        if service_id and not old:
            return None
        kind = old["kind"] if old else fields["kind"]
        url = tidy_url(fields["url"])
        service = {
            "id": service_id or f"_{uuid.uuid4().hex}", "kind": kind, "name": fields["name"],
            "description": fields["description"], "url": url,
            "address": tidy_url(fields["address"]) if fields["address"] else url,
            "key": "" if kind == "link" else fields["key"] or (old["key"] if old else ""), "share": fields["share"],
        }
        if kind != "link" and not service["key"]:
            raise ServiceError("Enter the key it gave you")
        connection = ("address", "key")
        changed = not old or any(old[k] != service[k] for k in connection)
        result = None
        if changed and kind != "link":  # a link may well be off right now
            result = await read(service)
        services = self.all()  # as it is now, after waiting
        if old and not any(s["id"] == service["id"] for s in services):
            return None
        if not old and len(services) >= MAX_SERVICES:
            raise ServiceError(f"{MAX_SERVICES} is the most there can be")
        self.db.set_setting("services", [service if s["id"] == service["id"] else s for s in services]
                            if old else [*services, service])
        if result:
            self._keep(service, *result)
        if changed:  # so its logo is there in a moment too
            self._asked.pop(service["id"], None)
            self._icon_asked.pop(service["id"], None)
        return service["id"]

    def remove(self, service_id: str) -> None:
        if not self.one(service_id):
            return
        self.db.set_setting("services", [s for s in self.all() if s["id"] != service_id])
        if self._states.pop(service_id, None):
            self.db.set_setting("service_states", self._states)
        for file in self.icons.glob(f"{service_id}.*"):
            file.unlink(missing_ok=True)

    def icon_file(self, service_id: str) -> Path | None:
        return next((f for e in ICON_TYPES.values() if (f := self.icons / f"{service_id}.{e}").is_file()), None)

    def icon(self, service: dict) -> tuple[str, bytes]:
        for media_type, ending in ICON_TYPES.items():
            file = self.icons / f"{service['id']}.{ending}"
            if file.is_file():
                return media_type, file.read_bytes()
        return "image/svg+xml", letter(service)

    async def run(self) -> None:
        while True:
            try:
                now = time.monotonic()
                due = [s for s in self.all() if now - self._asked.get(s["id"], -EVERY) >= EVERY]
                for s in due:
                    self._asked[s["id"]] = now
                await asyncio.gather(*(self.check(s) for s in due))
            except Exception:
                log.exception("Checking services")
            await asyncio.sleep(2)

    async def check(self, service: dict) -> None:
        try:
            self._keep(service, *await read(service))
        except ServiceError as e:
            self._store(service, {**self.state(service["id"]), "online": e.online, "error": str(e)})
        if not self.state(service["id"])["online"]:
            return
        now = time.monotonic()
        if now - self._icon_asked.get(service["id"], -ICON_EVERY) >= ICON_EVERY:
            self._icon_asked[service["id"]] = now
            found = await find_icon(service["address"])
            if found and self.one(service["id"]):
                self.icons.mkdir(parents=True, exist_ok=True)
                for file in self.icons.glob(f"{service['id']}.*"):
                    file.unlink(missing_ok=True)
                (self.icons / f"{service['id']}.{found[0]}").write_bytes(found[1])

    def _keep(self, service: dict, version: str, summary: Summary) -> None:
        self._store(service, {"online": True, "at": int(time.time()), "error": None, "version": version[:40],
                              "summary": summary.model_dump()})

    def _store(self, service: dict, state: dict) -> None:
        if self.one(service["id"]) != service:  # changed or removed while it was being asked
            return
        if state["error"] and state["error"] != self.state(service["id"])["error"]:  # once, not every minute
            log.warning("%s: %s", service["name"], state["error"])
        self._states[service["id"]] = state
        self.db.set_setting("service_states", self._states)
