"""Opens every app under the dashboards' own address: /jarvis/ goes to Jarvis, on its own port. So one address is
enough, at home and through a tunnel, where only someone Cloudflare Access let in gets this far."""
import asyncio
import contextlib
import html
import re
from collections.abc import Callable

import httpx
from starlette.requests import HTTPConnection, Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from . import access, auth

# About one connection, so they aren't passed on
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "proxy-connection", "te", "trailer",
       "transfer-encoding", "upgrade"}
OURS = {"api", "assets"}
# Logins for something else: an app has no business with them
PRIVATE_COOKIES = {auth.COOKIE, "CF_Authorization"}


def paths(apps: list[dict]) -> dict[str, str]:
    """Each app's id and its path: "minecat" for one named Minecat, or its id when that isn't free."""
    ids = {a["id"] for a in apps}
    result: dict[str, str] = {}
    for a in apps:
        name = re.sub(r"[^a-z0-9]+", "-", a["manifest"]["name"].lower()).strip("-").removesuffix("-dashboard")
        if not name or name in OURS or name in ids - {a["id"]} or name in result.values():
            name = f"app-{a['id']}" if a["id"] in OURS else a["id"]
        result[a["id"]] = name
    return result


def cookies(header: str) -> str:
    return ";".join(c for c in header.split(";") if c.split("=")[0].strip() not in PRIVATE_COOKIES).strip()


def passed_on(connection: HTTPConnection, without: set[str] = frozenset()) -> list[tuple[str, str]]:
    result = []
    for name, value in connection.headers.items():
        if name in HOP or name in without or name == access.HEADER:
            continue
        if name == "cookie" and not (value := cookies(value)):
            continue
        result.append((name, value))
    return result


class Gateway:
    def __init__(self, inner: ASGIApp, *, apps: Callable[[], list[dict]], password: Callable[[dict], str],
                 running: Callable[[str], bool],
                 away: Callable[[HTTPConnection], bool], login: access.Access):
        self.inner, self.apps, self.password, self.running = inner, apps, password, running
        self.away, self.login = away, login
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5), trust_env=False,
                                        limits=httpx.Limits(max_connections=None, max_keepalive_connections=20))

    def opens(self, app: dict, away: bool) -> bool:
        """Whether an app can be opened here. Away from home only behind a login, and with a password for changes."""
        return bool(app["enabled"] and app["manifest"].get("relative")
                    and (not away or (self.login.on and self.password(app))))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.inner(scope, receive, send)
        connection = HTTPConnection(scope)
        away = self.away(connection)
        if away and self.login.on and not await self.login.allows(connection.headers.get(access.HEADER)):
            return await self.refuse(scope, receive, send, 403,
                                     "This needs Cloudflare’s login, and that didn’t check out.")
        raw = scope.get("raw_path") or scope["path"].encode()
        first, slash, rest = raw.lstrip(b"/").partition(b"/")
        name = first.decode("latin-1")
        app = self.find(name)
        if not app:
            return await self.inner(scope, receive, send)
        if not self.opens(app, away):
            title = app["manifest"]["name"]
            return await self.refuse(scope, receive, send, 403 if app["enabled"] else 503,
                                     f"{title} only opens at home." if app["enabled"] else f"{title} is stopped.")
        if not self.running(app["id"]):  # something else may be on its port
            return await self.refuse(scope, receive, send, 503, f"{app['manifest']['name']} isn’t running.")
        if not slash and scope["type"] == "http":  # its links are relative, so the slash matters
            return await RedirectResponse(f"/{name}/")(scope, receive, send)
        target = b"/" + rest + (b"?" + scope["query_string"] if scope["query_string"] else b"")
        if scope["type"] == "http":
            await self.http(app, target, Request(scope, receive), send)
        else:
            await self.websocket(app, target, WebSocket(scope, receive, send))

    def find(self, name: str) -> dict | None:
        if not name or name in OURS:
            return None
        apps = self.apps()
        by_path = {path: app_id for app_id, path in paths(apps).items()}
        app_id = by_path.get(name, name)
        return next((a for a in apps if a["id"] == app_id), None)

    async def refuse(self, scope: Scope, receive: Receive, send: Send, status: int, text: str) -> None:
        if scope["type"] == "websocket":
            return await WebSocket(scope, receive, send).close(1008)
        response: Response = JSONResponse({"detail": text}, status)
        if "text/html" in HTTPConnection(scope).headers.get("accept", ""):
            response = HTMLResponse(
                '<!doctype html><meta name="viewport" content="width=device-width"><meta name="color-scheme" '
                'content="light dark"><body style="font-family:system-ui;text-align:center;padding:20vh 1rem">'
                f'<p>{html.escape(text)}</p><p><a href="/">Back to the dashboards</a></p>', status)
        response.headers["Cache-Control"] = "no-store"
        await response(scope, receive, send)

    async def http(self, app: dict, target: bytes, request: Request, send: Send) -> None:
        has_body = "content-length" in request.headers or "transfer-encoding" in request.headers
        try:
            answer = await self.client.send(self.client.build_request(
                request.method, httpx.URL(scheme="http", host="127.0.0.1", port=app["port"], raw_path=target),
                headers=passed_on(request), content=request.stream() if has_body else None), stream=True)
        except httpx.TransportError:
            return await self.refuse(request.scope, request.receive, send, 503,
                                     f"{app['manifest']['name']} isn’t answering. It may be starting.")
        try:
            response = StreamingResponse(answer.aiter_raw(), answer.status_code)
            response.raw_headers = [(k.lower(), v) for k, v in answer.headers.raw if k.lower().decode() not in HOP]
            await response(request.scope, request.receive, send)
        finally:
            await answer.aclose()

    async def websocket(self, app: dict, target: bytes, socket: WebSocket) -> None:
        # the library sets the host itself, so the app hears the real one like from any proxy
        headers = passed_on(socket, {"host", "origin", "x-forwarded-host"} | {
            h for h in socket.headers if h.startswith("sec-websocket-")})
        headers.append(("X-Forwarded-Host", socket.headers.get("host", "")))
        try:
            app_socket = await connect(
                f"ws://127.0.0.1:{app['port']}{target.decode('latin-1')}", origin=socket.headers.get("origin"),
                subprotocols=socket.scope.get("subprotocols") or None, additional_headers=headers,
                compression=None, max_size=None, open_timeout=5, proxy=None)
        except (OSError, TimeoutError, InvalidHandshake):
            return await socket.close(1011)
        async with app_socket:
            await socket.accept(app_socket.subprotocol)
            ways = [asyncio.create_task(way(socket, app_socket)) for way in (self._to_app, self._to_browser)]
            try:
                await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for way in ways:
                    way.cancel()
                await asyncio.gather(*ways, return_exceptions=True)
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):  # the browser may have left first
                code = app_socket.close_code
                await socket.close(code if code and code not in (1005, 1006, 1015) else 1000)

    @staticmethod
    async def _to_app(socket: WebSocket, app_socket: ClientConnection) -> None:
        with contextlib.suppress(ConnectionClosed):
            while (message := await socket.receive())["type"] == "websocket.receive":
                await app_socket.send(message["text"] if message.get("text") is not None else message["bytes"])

    @staticmethod
    async def _to_browser(socket: WebSocket, app_socket: ClientConnection) -> None:
        with contextlib.suppress(ConnectionClosed, WebSocketDisconnect, RuntimeError):
            async for message in app_socket:
                await (socket.send_text if isinstance(message, str) else socket.send_bytes)(message)
