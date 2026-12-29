"""Two web servers in one process. The public one shows the dashboards and can't change anything. The admin one, on
its own port, installs and configures apps. A tunnel should only ever point at the first."""
import asyncio
import contextlib
import logging
import signal
import tempfile
import zoneinfo
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.requests import HTTPConnection
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, model_validator

from . import access, bundles, calendars, config, icons, releases, services, weather
from .auth import COOKIE, MAX_AGE, Auth
from .db import Database
from .gateway import Gateway, paths
from .manager import Busy, Manager, ManagerError, clean_options
from .summaries import Summaries

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("dash-manager")

if not config.ADMIN_PASSWORD:
    raise SystemExit("Set ADMIN_PASSWORD. Installing an app runs its code, so that can’t be open to everyone.")
if config.PORT == config.ADMIN_PORT:
    raise SystemExit("PORT and ADMIN_PORT have to differ, so a tunnel can point at only the first.")

db = Database(config.DATA_DIR / "manager.db")
auth = Auth(db)
manager = Manager(db, config.DATA_DIR)
summaries = Summaries(manager)
forecasts = weather.Weather(db)
agenda = calendars.Calendars(db)
login = access.Access(db)
linked = services.Services(db, config.DATA_DIR / "service-icons")
uploaded = icons.Icons(config.DATA_DIR / "icons")

public = FastAPI(title="Dashboards", docs_url=None, redoc_url=None, openapi_url=None)
admin = FastAPI(title="dash-manager", docs_url=None, redoc_url=None, openapi_url=None)
ADMIN = [Depends(auth.require)]


# --- both ------------------------------------------------------------------------------
def found(app_id: str) -> dict:
    app = db.app(app_id)
    if not app:
        raise HTTPException(404, "That app isn’t installed")
    return app


def through_tunnel(request: HTTPConnection) -> bool:
    """Cloudflare adds these to everything it passes on, and a visitor can't take them out."""
    return "cf-ray" in request.headers or "cf-connecting-ip" in request.headers


gateway = Gateway(public, apps=db.apps, password=manager.password, away=through_tunnel, login=login,
                  running=lambda app_id: manager.runner(app_id).started_at is not None)


def title() -> str:
    return db.get_setting("title") or "Dashboards"


def home_url(request: Request, port: int) -> str:
    host = db.get_setting("lan_host") or request.url.hostname
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def app_url(request: Request, app: dict, path: str) -> str | None:
    """Where an app opens for this visitor, if it does. Ones that don't know about paths have only their own port."""
    if through_tunnel(request):
        return f"/{path}/" if gateway.opens(app, away=True) else None
    return f"{home_url(request, config.PORT)}/{path}/" if app["manifest"].get("relative") else home_url(
        request, app["port"])


def dashboards(request: Request) -> list[dict]:
    """Names, whether they're up, and an address that works where the visitor is, if there is one. An app's summary
    only for those it's shared with."""
    away = through_tunnel(request)
    apps, result = db.apps(), []
    where = paths(apps)
    for a in apps:
        if not a["enabled"]:
            continue
        shown = a["share"] == "everywhere" or (a["share"] == "home" and not away)
        summary = (shown and a["summary"]) or {"at": None, "stats": [], "notices": [], "recent": []}
        notices = list(summary["notices"])
        if shown and a["latest"] and a["latest"]["version"] != a["version"]:
            notices.append({"id": f"update-{a['latest']['version']}", "level": "info",
                            "text": f"{a['latest']['version']} is available"})
        result.append({
            "id": a["id"], "name": a["manifest"]["name"], "description": a["manifest"]["description"],
            "version": a["version"], "online": manager.runner(a["id"]).healthy,
            "icon": icon_mark(a["id"]), "url": app_url(request, a, where[a["id"]]),
            "as_of": summary["at"], "stats": summary["stats"], "notices": notices, "recent": summary["recent"],
        })
    result += [service_card(s, away) for s in linked.all()]
    widths, colors = db.get_setting("widths", {}), db.get_setting("colors", {})
    return in_order([{**card, "width": widths.get(card["id"], "normal"), "color": colors.get(card["id"])}
                     for card in result])


def in_order(items: list[dict]) -> list[dict]:
    """Apps and services, as they were put on the admin page, then the newer ones."""
    place = {item_id: i for i, item_id in enumerate(db.get_setting("order", []))}
    return sorted(items, key=lambda i: place.get(i["id"], len(place)))


def service_card(service: dict, away: bool) -> dict:
    """Away from home, only an address that works there, and like the apps only behind a login."""
    state = linked.state(service["id"])
    shown = service["share"] == "everywhere" or (service["share"] == "home" and not away)
    summary = (shown and state["summary"]) or {"stats": [], "recent": []}
    opens = not away or (login.on and not services.only_at_home(service["url"]))
    return {
        "id": service["id"], "name": service["name"],
        "description": service["description"] or services.KINDS[service["kind"]][1],
        "version": state["version"], "online": state["online"], "icon": icon_mark(service["id"]),
        "url": service["url"] if opens else None,
        "as_of": state["at"] if shown else None, "stats": summary["stats"],
        "notices": linked.notices(service) if shown else [], "recent": summary["recent"],
    }


def current_weather(request: Request) -> dict | None:
    """Without the town's name for anyone away from home."""
    now, place = forecasts.current(), db.get_setting("place")
    return {**now, "place": None if through_tunnel(request) else place["name"]} if now and place else None


def calendar(request: Request, start: date, end: date) -> dict | None:
    """The days from `start` up to `end`. Nothing without a calendar, or for someone it isn't shown to."""
    low, high = calendars.years()
    if not 0 < (end - start).days <= 100 or not low - 1 <= start.year <= end.year <= high + 1:
        raise HTTPException(422, "Ask for at most 100 days, within the years there are")
    return agenda.shown(through_tunnel(request), start, end)


def icon(app_id: str) -> Response:
    # an SVG can hold scripts, which this keeps from running if it's opened by itself
    headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
               "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
    service = linked.one(app_id)
    app = None if service else found(app_id)
    if custom := uploaded.find(app_id):
        return FileResponse(custom[0], media_type=custom[1], headers=headers)
    if service:
        media_type, data = linked.icon(service)
        return Response(data, media_type=media_type, headers=headers)
    return FileResponse(manager.code(app) / app["manifest"]["icon"],
                        headers={**headers, "Cache-Control": "public, max-age=3600"})


def icon_mark(item_id: str) -> str:
    """Changes along with its logo, so a page that's already open shows the new one."""
    custom = uploaded.find(item_id)
    file = custom[0] if custom else linked.icon_file(item_id)
    try:
        return str(file.stat().st_mtime_ns) if file else ""
    except FileNotFoundError:  # replaced this very moment
        return ""


def health() -> dict:
    return {"ok": True}


for server in (public, admin):
    server.get("/api/dashboards")(dashboards)
    server.get("/api/dashboards/{app_id}/icon")(icon)
    server.get("/api/weather")(current_weather)
    server.get("/api/calendar")(calendar)
    server.get("/api/health")(health)


@public.get("/api/session")
def public_session(request: Request):
    """With the admin page's address, but only for someone at home."""
    return {"admin": False, "authenticated": False, "title": title(),
            "admin_url": None if through_tunnel(request) else home_url(request, config.ADMIN_PORT)}


# --- admin: who's asking ---------------------------------------------------------------
def from_our_page(request: Request) -> bool:
    """Whether a change was asked for by the admin page. The apps on this server's other ports don't count."""
    if site := request.headers.get("sec-fetch-site"):  # set by the browser, so it holds behind a proxy too
        return site in ("same-origin", "none")
    origin = request.headers.get("origin")  # browsers leave the other one out on plain http, except on localhost
    hosts = (request.headers.get("host"), request.headers.get("x-forwarded-host"))
    return origin is None or urlsplit(origin).netloc in hosts


@admin.middleware("http")
async def home_only(request: Request, call_next):
    """The admin port isn't for the internet, and other websites can't use a logged-in browser to reach it."""
    if through_tunnel(request):
        return JSONResponse({"detail": "The admin port can’t be used through a tunnel."}, 403)
    if request.method not in ("GET", "HEAD") and not from_our_page(request):
        return JSONResponse({"detail": "That request came from another website."}, 403)
    return await call_next(request)


@admin.exception_handler(ManagerError)
async def manager_error(request: Request, error: ManagerError):
    return JSONResponse({"detail": str(error)}, 409 if isinstance(error, Busy) else 422)


@admin.exception_handler(access.AccessError)
@admin.exception_handler(calendars.CalendarError)
@admin.exception_handler(icons.IconError)
@admin.exception_handler(releases.ReleaseError)
@admin.exception_handler(services.ServiceError)
async def release_error(request: Request, error: Exception):
    return JSONResponse({"detail": str(error)}, 422)


class PasswordIn(BaseModel):
    password: str


one_guess = asyncio.Lock()


def admin_state(request: Request, authenticated: bool) -> dict:
    return {"admin": True, "authenticated": authenticated, "title": title(),
            "public_url": home_url(request, config.PORT)}


@admin.get("/api/session")
def admin_session(request: Request):
    return admin_state(request, auth.authenticated(request))


@admin.post("/api/session")
async def log_in(body: PasswordIn, request: Request, response: Response):
    async with one_guess:  # one at a time, so guessing many at once is no faster
        if not auth.check_password(body.password):
            await asyncio.sleep(1)
            raise HTTPException(401, "Wrong password")
    response.set_cookie(COOKIE, auth.make_token(), max_age=MAX_AGE, httponly=True, samesite="strict")
    host = request.url.hostname
    if not db.get_setting("lan_host") and host not in (None, "localhost", "127.0.0.1", "::1"):
        db.set_setting("lan_host", host)  # this port is only used at home, so that's the server's address there
    return admin_state(request, True)


@admin.delete("/api/session")
def log_out(request: Request, response: Response):
    response.delete_cookie(COOKIE)
    return admin_state(request, False)


# --- admin: apps -----------------------------------------------------------------------
def app_details(app: dict, url: str) -> dict:
    runner, manifest = manager.runner(app["id"]), app["manifest"]
    latest = app["latest"]
    return {
        "id": app["id"], "name": manifest["name"], "description": manifest["description"], "repo": app["repo"],
        "version": app["version"], "port": app["port"], "enabled": app["enabled"],
        "state": runner.state, "error": runner.error, "started_at": runner.started_at,
        "update": latest if latest and latest["version"] != app["version"] else None,
        "password_mode": app["password_mode"], "has_password": bool(app["password"]),
        "private": app["private"], "share": app["share"], "can_be_private": manifest["private"],
        "url": url, "icon": icon_mark(app["id"]), "custom_icon": bool(uploaded.find(app["id"])),
        "settings": [
            # secrets don't go back to the browser, only whether there is one
            {**s, "value": "" if s["type"] == "password" else app["options"].get(s["key"], s["default"]),
             "is_set": bool(app["options"].get(s["key"]))}
            for s in manifest["settings"]
        ],
    }


@admin.get("/api/manager", dependencies=ADMIN)
def overview(request: Request):
    apps = db.apps()
    where = paths(apps)
    return {
        "apps": [app_details(a, app_url(request, a, where[a["id"]])) for a in apps],
        "services": [{**s, "icon": icon_mark(s["id"]), "custom_icon": bool(uploaded.find(s["id"]))}
                     for s in linked.details()],
        "order": [i["id"] for i in in_order([*apps, *linked.all()])],
        "widths": db.get_setting("widths", {}),
        "colors": db.get_setting("colors", {}),
        "access": login.settings,
        "job": manager.job,
        "title": db.get_setting("title") or "",
        "lan_host": db.get_setting("lan_host") or "",
        "place": db.get_setting("place"),
        "calendars": agenda.details(),
        "calendar_share": agenda.share(),
        "events": sorted(agenda.added(), key=lambda e: e["start"]),
        "has_shared_password": bool(db.get_setting("shared_password")),
        "checked_at": db.get_setting("checked_at"),
        "owners": sorted(config.ALLOWED_OWNERS),
    }


class RepoIn(BaseModel):
    repo: Annotated[str, Field(max_length=300)]


@admin.post("/api/apps", dependencies=ADMIN, status_code=202)
async def install(body: RepoIn):
    manager.install_from_github(releases.parse_repo(body.repo))
    return {"ok": True}


@admin.post("/api/apps/file", dependencies=ADMIN, status_code=202)
async def install_file(request: Request):
    """A bundle made on your own computer, for trying an app before releasing it."""
    with tempfile.NamedTemporaryFile(dir=config.DATA_DIR, prefix=".upload-", delete=False) as f:
        path, size = Path(f.name), 0
        try:
            async for chunk in request.stream():
                size += len(chunk)
                if size > bundles.MAX_BUNDLE:
                    raise HTTPException(413, "That file is over 200 MB")
                f.write(chunk)
            f.flush()
            manager.install_file(path)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    return {"ok": True}


@admin.post("/api/updates/check", dependencies=ADMIN)
async def check_updates():
    return {"problems": await manager.check_updates()}


@admin.post("/api/apps/{app_id}/update", dependencies=ADMIN, status_code=202)
async def update(app_id: str):
    found(app_id)
    manager.update(app_id)
    return {"ok": True}


@admin.post("/api/apps/{app_id}/{action}", dependencies=ADMIN)
async def control(app_id: str, action: Literal["start", "stop", "restart"]):
    found(app_id)
    if action == "restart":
        await manager.restart(app_id)
    else:
        await manager.set_enabled(app_id, action == "start")
    return {"ok": True}


Password = Annotated[str, StringConstraints(max_length=200, pattern=r"^[^\x00\r\n]*$")]


class ConfigIn(BaseModel):
    port: Annotated[int, Field(ge=1024, le=65535)]
    password_mode: Literal["none", "shared", "own"]
    password: Password | None = None  # None keeps the one it has
    private: bool = False
    share: Literal["home", "everywhere", "nobody"] = "home"
    options: dict[str, Annotated[str, Field(max_length=2000)] | None] = {}


@admin.put("/api/apps/{app_id}", dependencies=ADMIN)
async def configure(app_id: str, body: ConfigIn):
    app = found(app_id)
    fields = body.model_dump(exclude={"password"})
    fields["options"] = clean_options(app["manifest"], body.options, app["options"])
    if body.password is not None:
        fields["password"] = body.password
    password = manager.password({**app, **fields})
    if body.password_mode != "none" and not password:  # noqa: S105
        raise ManagerError("Set a shared password in Settings first" if body.password_mode == "shared"  # noqa: S105
                           else "Enter a password for this app")
    if body.private and not password:
        raise ManagerError("Asking for a password before showing anything needs a password")
    await manager.configure(app_id, fields)
    return {"ok": True}


@admin.delete("/api/apps/{app_id}", dependencies=ADMIN)
async def uninstall(app_id: str):
    found(app_id)
    await manager.uninstall(app_id)
    return {"ok": True}


@admin.get("/api/apps/{app_id}/log", dependencies=ADMIN)
def app_log(app_id: str):
    found(app_id)
    return {"lines": list(manager.runner(app_id).output)}


class OrderIn(BaseModel):
    ids: Annotated[list[Annotated[str, Field(max_length=100)]], Field(max_length=500)]


@admin.put("/api/order", dependencies=ADMIN)
def set_order(body: OrderIn):
    installed = {i["id"] for i in [*db.apps(), *linked.all()]}
    db.set_setting("order", [i for i in dict.fromkeys(body.ids) if i in installed])
    return {"ok": True}


class WidthIn(BaseModel):
    width: Literal["normal", "half", "wide", "full"]


@admin.put("/api/widths/{item_id}", dependencies=ADMIN)
async def set_width(item_id: str, body: WidthIn):
    """How much of a row its card gets, before the row is filled up."""
    if not linked.one(item_id):
        found(item_id)
    db.set_setting("widths", {**db.get_setting("widths", {}), item_id: body.width})
    return {"ok": True}


class AccessIn(BaseModel):
    # "smiths" or its whole address
    team: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=(
        r"(?i)^((https://)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.cloudflareaccess\.com/?)?)?$"))]
    audience: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^([0-9a-f]{64})?$")]


@admin.put("/api/access", dependencies=ADMIN)
async def save_access(body: AccessIn):
    await login.save(body.team.lower().removeprefix("https://").split(".")[0], body.audience)
    return {"ok": True}


class SettingsIn(BaseModel):
    # None keeps the one it has, and an empty one goes back to the usual
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40,
                                            pattern=r"^[^\x00-\x1f]*$")] | None = None
    lan_host: Annotated[str, StringConstraints(strip_whitespace=True, max_length=253,
                                               pattern=r"^([A-Za-z0-9.-]+|[0-9A-Fa-f:]+)?$")]
    shared_password: Password | None = None


@admin.put("/api/settings", dependencies=ADMIN)
async def save_settings(body: SettingsIn):
    manager.check_idle()
    if body.shared_password == "" and any(a["password_mode"] == "shared" for a in db.apps()):  # noqa: S105
        raise ManagerError("Apps are using the shared password, so it can’t be empty")
    db.set_setting("lan_host", body.lan_host)
    if body.title is not None:
        db.set_setting("title", body.title)
    if body.shared_password is not None and body.shared_password != db.get_setting("shared_password", ""):
        db.set_setting("shared_password", body.shared_password)
        await manager.restart_shared()
    return {"ok": True}


class Place(BaseModel):
    """A town, as found by /api/places."""
    name: Annotated[str, Field(min_length=1, max_length=200)]
    region: Annotated[str, Field(max_length=200)] = ""
    country_code: Annotated[str, Field(max_length=2)] = ""
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


@admin.get("/api/places", dependencies=ADMIN)
def find_places(q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]):
    try:
        return weather.search(q)
    except httpx.HTTPError as e:
        raise HTTPException(502, "Couldn’t reach the weather service. Try again in a minute.") from e


@admin.put("/api/place", dependencies=ADMIN)
async def set_place(body: Place):
    forecasts.set_place(body.model_dump())
    return {"ok": True}


@admin.delete("/api/place", dependencies=ADMIN)
async def remove_place():
    forecasts.set_place(None)
    return {"ok": True}


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[^\x00-\x1f]*$")]
Link = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class CalendarIn(BaseModel):
    name: Name
    color: Literal["blue", "green", "purple", "orange", "pink", "teal", "red", "yellow"]
    url: Link = ""  # an empty one keeps the link it has


@admin.post("/api/calendars", dependencies=ADMIN)
async def add_calendar(body: CalendarIn):
    await agenda.add(body.name, body.color, body.url)
    return {"ok": True}


@admin.put("/api/calendars/{calendar_id}", dependencies=ADMIN)
async def change_calendar(calendar_id: str, body: CalendarIn):
    if not await agenda.change(calendar_id, body.name, body.color, body.url or None):
        raise HTTPException(404, "That calendar isn’t linked anymore")
    return {"ok": True}


@admin.delete("/api/calendars/{calendar_id}", dependencies=ADMIN)
async def remove_calendar(calendar_id: str):
    agenda.remove(calendar_id)
    return {"ok": True}


Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^[^\x00-\x1f]*$")]


class EventIn(BaseModel):
    title: Annotated[Text, Field(min_length=1)]
    location: Text = ""
    all_day: bool
    start: str  # "2026-12-30" when it's all day, else "2026-12-30T18:30", as on a clock there
    end: str  # when it's all day, this day is part of it
    timezone: Annotated[str, Field(max_length=100)]
    repeat: Literal["never", "day", "week", "2weeks", "month", "year"] = "never"
    until: date | None = None
    calendars: Annotated[list[Annotated[str, Field(max_length=100)]], Field(max_length=20)] = []

    @model_validator(mode="after")
    def makes_sense(self):
        try:
            zoneinfo.ZoneInfo(self.timezone)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError) as e:
            raise ValueError("that time zone isn’t known") from e
        shape = "%Y-%m-%d" if self.all_day else "%Y-%m-%dT%H:%M"
        try:
            start, end = (datetime.strptime(v, shape) for v in (self.start, self.end))  # noqa: DTZ007
        except ValueError as e:
            raise ValueError("the start and end have to be dates") from e
        self.start, self.end = start.strftime(shape), end.strftime(shape)
        if not 1970 <= start.year <= end.year <= 2200:
            raise ValueError("the year is out of range")
        if end < start:
            raise ValueError("it can’t end before it starts")
        if self.repeat == "never":
            self.until = None
        if self.until and self.until < start.date():
            raise ValueError("it can’t stop repeating before it starts")
        return self


@admin.post("/api/events", dependencies=ADMIN)
async def add_event(body: EventIn):
    agenda.save_event(None, body.model_dump(mode="json"))
    return {"ok": True}


@admin.put("/api/events/{event_id}", dependencies=ADMIN)
async def change_event(event_id: str, body: EventIn):
    if not agenda.save_event(event_id, body.model_dump(mode="json")):
        raise HTTPException(404, "That event isn’t there anymore")
    return {"ok": True}


@admin.delete("/api/events/{event_id}", dependencies=ADMIN)
async def remove_event(event_id: str):
    agenda.remove_event(event_id)
    return {"ok": True}


class ColorIn(BaseModel):
    color: Annotated[str, StringConstraints(to_lower=True, pattern=r"^#[0-9a-fA-F]{6}$")] | None  # None is its logo's


@admin.put("/api/colors/{item_id}", dependencies=ADMIN)
async def set_color(item_id: str, body: ColorIn):
    """What its card glows in."""
    if not linked.one(item_id):
        found(item_id)
    others = {k: v for k, v in db.get_setting("colors", {}).items() if k != item_id}
    db.set_setting("colors", {**others, item_id: body.color} if body.color else others)
    return {"ok": True}


class ServiceIn(BaseModel):
    kind: Literal["link", "mealie", "audiobookshelf"]  # stays what it was when it's changed
    name: Name
    description: Annotated[Text, Field(max_length=80)] = ""
    url: Link  # what its card opens
    address: Link = ""  # where it's read from, when that's another one
    # an empty one keeps the key it has
    key: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000, pattern=r"^[\x21-\x7e]*$")] = ""
    share: Literal["home", "everywhere", "nobody"] = "home"


@admin.post("/api/services", dependencies=ADMIN)
async def add_service(body: ServiceIn):
    return {"id": await linked.save(None, body.model_dump())}


@admin.put("/api/services/{service_id}", dependencies=ADMIN)
async def change_service(service_id: str, body: ServiceIn):
    if not await linked.save(service_id, body.model_dump()):
        raise HTTPException(404, "That service isn’t linked anymore")
    return {"ok": True}


@admin.delete("/api/services/{service_id}", dependencies=ADMIN)
async def remove_service(service_id: str):
    if linked.one(service_id):
        linked.remove(service_id)
        uploaded.remove(service_id)
        for look in ("widths", "colors"):
            db.set_setting(look, {k: v for k, v in db.get_setting(look, {}).items() if k != service_id})
    return {"ok": True}


@admin.put("/api/icons/{item_id}", dependencies=ADMIN)
async def upload_icon(item_id: str, request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > icons.MAX_SIZE:
            raise HTTPException(413, "That picture is over 1 MB")
    if not linked.one(item_id):
        found(item_id)
    uploaded.save(item_id, bytes(data))
    return {"ok": True}


@admin.delete("/api/icons/{item_id}", dependencies=ADMIN)
async def remove_icon(item_id: str):
    if not linked.one(item_id):
        found(item_id)
    uploaded.remove(item_id)
    return {"ok": True}


class CalendarShareIn(BaseModel):
    share: Literal["home", "everywhere", "nobody"]


@admin.put("/api/calendar-share", dependencies=ADMIN)
async def share_calendar(body: CalendarShareIn):
    db.set_setting("calendar_share", body.share)
    return {"ok": True}


# --- frontend --------------------------------------------------------------------------
async def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    root = config.STATIC_DIR.resolve()
    file = (root / path).resolve()
    if path and file.is_file() and root in file.parents:
        return FileResponse(file)
    return FileResponse(config.STATIC_DIR / "index.html")


if config.STATIC_DIR.is_dir():
    for server in (public, admin):
        server.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets"), name="assets")
        server.get("/{path:path}", include_in_schema=False)(spa)
else:
    log.info("No frontend build at %s; serving API only", config.STATIC_DIR)


# --- running both ----------------------------------------------------------------------
class Server(uvicorn.Server):
    def capture_signals(self):  # uvicorn's own would only stop one of the two
        return contextlib.nullcontext()


async def main() -> None:
    servers = [
        Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning",  # noqa: S104
                              timeout_graceful_shutdown=3, ws_per_message_deflate=False))
        for app, port in ((gateway, config.PORT), (admin, config.ADMIN_PORT))
    ]

    def stop() -> None:
        for s in servers:
            s.should_exit = True

    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop)
    await manager.open()
    jobs = [asyncio.create_task(job) for job in (manager.keep_checking(), summaries.run(), forecasts.run(),
                                              agenda.run(), linked.run())]
    log.info("Dashboards on port %s, admin on port %s", config.PORT, config.ADMIN_PORT)
    try:
        await asyncio.gather(*(s.serve() for s in servers))
    finally:
        stop()
        for job in jobs:
            job.cancel()
        await manager.close()


if __name__ == "__main__":
    asyncio.run(main())
