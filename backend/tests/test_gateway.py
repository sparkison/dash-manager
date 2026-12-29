import asyncio
import json
import threading
import time

import httpx
import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.testclient import TestClient
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from app import access, main
from app.gateway import paths
from tests.conftest import free_port

AWAY = {"Cf-Ray": "x"}
AUDIENCE = "a" * 64
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def named(app_id, name):
    return {"id": app_id, "manifest": {"name": name}}


def test_paths():
    assert paths([named("jarvis", "Jarvis"), named("mooncat-dashboard", "Minecat"),
                  named("bambu-dashboard", "Bambu Dashboard"), named("plants", "Jarvis"), named("x1", "API"),
                  named("y1", "植物"), named("assets", "Assets"), named("z1", "Plants")]) == {
        "jarvis": "jarvis", "mooncat-dashboard": "minecat", "bambu-dashboard": "bambu", "plants": "plants",
        "x1": "x1", "y1": "y1", "assets": "app-assets", "z1": "z1"}


def token(key=KEY, kid="k1", **claims):
    return jwt.encode({"aud": [AUDIENCE], "iss": "https://smiths.cloudflareaccess.com", "exp": time.time() + 60,
                       **claims}, key, algorithm="RS256", headers={"kid": kid})


def keys():
    return {"k1": jwt.PyJWK.from_dict({**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())),
                                       "kid": "k1", "alg": "RS256"})}


inside = FastAPI()


@inside.api_route("/api/echo/{rest:path}", methods=["GET", "POST"])
async def echo(request: Request, response: Response):
    response.headers.append("set-cookie", "a=1; HttpOnly")
    response.headers.append("set-cookie", "b=2")
    return {"path": request.scope["raw_path"].decode(), "query": request.url.query, "headers": dict(request.headers),
            "body": (await request.body()).decode()}


@inside.websocket("/ws/{name}")
async def ws(socket: WebSocket, name: str):
    if name == "no":
        return await socket.close(1008)
    await socket.accept()
    await socket.send_json({"origin": socket.headers["origin"], "host": socket.headers["x-forwarded-host"]})
    await socket.send_bytes(await socket.receive_bytes())
    await socket.send_text(await socket.receive_text())
    await socket.close(4001)


@pytest.fixture(scope="module")
def ports():
    """The gateway and an app behind it, both really running."""
    servers = [uvicorn.Server(uvicorn.Config(app, port=free_port(), log_level="warning"))
               for app in (main.gateway, inside)]
    threads = [threading.Thread(target=s.run, daemon=True) for s in servers]
    for t in threads:
        t.start()
    while not all(s.started for s in servers):
        time.sleep(0.02)
    yield [s.config.port for s in servers]
    for s in servers:
        s.should_exit = True
    for t in threads:
        t.join(5)


@pytest.fixture
def tiny(ports):
    main.db.add_app({
        "id": "tiny-dashboard", "version": "v1", "code": "x", "port": ports[1], "latest": None, "summary": None,
        "manifest": {"name": "Tiny", "description": "", "icon": "", "private": False, "relative": True, "settings": []},
    })
    main.manager.runner("tiny-dashboard").started_at = 1
    yield httpx.Client(base_url=f"http://127.0.0.1:{ports[0]}")
    main.db.remove_app("tiny-dashboard")


@pytest.fixture
def behind_access(monkeypatch):
    async def download(team):
        return keys()
    monkeypatch.setattr(main.login, "_download", download)
    asyncio.run(main.login.save("smiths", AUDIENCE))
    yield
    main.db.set_setting("access", {"team": "", "audience": ""})


def test_passes_requests_on(tiny, ports):
    res = tiny.post("/tiny/api/echo/a%2Fb?x=1&y=%20", content="hello", headers={
        "Cookie": "tiny=1; dash_manager_admin=secret; CF_Authorization=secret; odd[]=2", access.HEADER: "s"})
    got = res.json()
    assert (got["path"], got["query"], got["body"]) == ("/api/echo/a%2Fb", "x=1&y=%20", "hello")
    assert got["headers"]["host"] == f"127.0.0.1:{ports[0]}"
    assert got["headers"]["cookie"] == "tiny=1; odd[]=2" and "cf-access-jwt-assertion" not in got["headers"]
    assert res.headers.get_list("set-cookie") == ["a=1; HttpOnly", "b=2"]
    assert tiny.get("/tiny-dashboard/api/echo/").status_code == 200  # by its id too
    assert tiny.get("/tiny").headers["location"] == "/tiny/"
    assert tiny.get("/api/dashboards").json()[0]["url"].endswith(f":{main.config.PORT}/tiny/")
    assert tiny.get("/tiny/../api/health").json() == {"ok": True}


def test_live_connections(tiny, ports):
    url, origin = f"ws://127.0.0.1:{ports[0]}/tiny/ws", f"http://127.0.0.1:{ports[0]}"
    with connect(f"{url}/yes", origin=origin) as socket:
        assert json.loads(socket.recv()) == {"origin": origin, "host": f"127.0.0.1:{ports[0]}"}
        socket.send(b"\x00\x01")
        assert socket.recv() == b"\x00\x01"
        socket.send("text")
        assert socket.recv() == "text"
        with pytest.raises(ConnectionClosed):
            socket.recv()
        assert socket.close_code == 4001
    for path, headers in (("no", {}), ("yes", AWAY)):
        with pytest.raises(InvalidStatus):
            connect(f"{url}/{path}", additional_headers=headers)


def test_apps_that_cant_be_opened(tiny):
    main.db.update_app("tiny-dashboard", {"port": free_port()})
    assert tiny.get("/tiny/").status_code == 503
    page = tiny.get("/tiny/", headers={"Accept": "text/html"})
    assert page.status_code == 503 and "Back to the dashboards" in page.text
    main.manager.runner("tiny-dashboard").started_at = None
    assert "isn’t running" in tiny.get("/tiny/").text
    main.db.update_app("tiny-dashboard", {"enabled": False})
    assert "stopped" in tiny.get("/tiny/").text


def test_away_needs_the_login_and_a_password(tiny, behind_access):
    def status(path="/tiny/api/echo/", **headers):
        return tiny.get(path, headers={**AWAY, **headers}).status_code
    good = {access.HEADER: token()}
    assert status(**good) == 403  # nobody could be kept from changing things
    main.db.update_app("tiny-dashboard", {"password_mode": "own", "password": "secret"})
    assert status(**good) == 200
    assert tiny.get("/api/dashboards", headers={**AWAY, **good}).json()[0]["url"] == "/tiny/"
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for wrong in ("", "nonsense", token(key=other), token(kid="k2"), token(aud=["b" * 64]), token(exp=time.time() - 5),
                  token(iss="https://others.cloudflareaccess.com"), jwt.encode({"aud": AUDIENCE}, "x" * 32),
                  jwt.encode({"aud": AUDIENCE}, None, algorithm="none")):
        assert status(**{access.HEADER: wrong}) == status("/api/dashboards", **{access.HEADER: wrong}) == 403
    assert tiny.get("/tiny/api/echo/").status_code == 200  # at home there's no login to check


def test_away_without_a_login_only_shows_the_page(tiny):
    main.db.update_app("tiny-dashboard", {"password_mode": "own", "password": "secret"})
    assert tiny.get("/tiny/api/echo/", headers={**AWAY, access.HEADER: token()}).status_code == 403
    assert tiny.get("/api/dashboards", headers=AWAY).json()[0]["url"] is None


def test_setting_up_the_login(monkeypatch):
    admin = TestClient(main.admin)
    admin.post("/api/session", json={"password": "letmein"})
    asked = []

    async def download(team):
        asked.append(team)
        if team == "nobody":
            raise access.AccessError("no such team")
        return keys()
    monkeypatch.setattr(main.login, "_download", download)

    def save(team, audience):
        return admin.put("/api/access", json={"team": team, "audience": audience}).status_code
    assert save("https://Smiths.cloudflareaccess.com/", AUDIENCE) == 200 and asked == ["smiths"]
    for wrong in (("nobody", AUDIENCE), ("smiths", ""), ("", AUDIENCE), ("evil.com/x", AUDIENCE), ("smiths", "short")):
        assert save(*wrong) == 422
    assert admin.get("/api/manager").json()["access"] == {"team": "smiths", "audience": AUDIENCE}
    assert save("", "") == 200 and not main.login.on
    main.db.set_setting("lan_host", "")  # logging in filled it in
