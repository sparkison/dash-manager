"""Against pretend services that answer like the real ones, over real connections."""
import asyncio
import http.server
import json
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import main, services

PNG = b"\x89PNG\r\n\x1a\n not really"


def ago(seconds):
    return int((time.time() - seconds) * 1000)


def session(who, title, seconds, listened=600, at=100, duration=1000):
    return {"user": {"username": who}, "displayTitle": title, "updatedAt": ago(seconds), "timeListening": listened,
            "currentTime": at, "duration": duration}


MEALIE = {
    "/api/app/about": {"version": "v3.1"},
    "/api/households/statistics": {"totalRecipes": 1234},
    "/api/households/mealplans/today": [{"entryType": "dinner", "title": "", "text": "", "recipe": {"name": "Tacos"}}],
    "/api/households/shopping/items": {"total": 7, "items": []},
    "/api/recipes": {"items": [{"name": "Soup", "createdAt": "2026-12-01T10:00:00"}]},
}
SHELF = {
    "/status": {"serverVersion": "3.0.1"},
    "/api/libraries": {"libraries": [{"mediaType": "book", "stats": {"totalItems": 312}},
                                     {"mediaType": "podcast", "stats": {"totalItems": 4}}]},
    "/api/sessions/open": {"sessions": [session("anna", "Dune", 30), session("ben", "Emma", 7200)]},
    "/api/sessions": {"sessions": [
        session("anna", "Dune", 30), session("anna", "Dune", 4000), session("ben", "Emma", 7200, at=990),
        session("ben", "Blip", 7300, listened=5), session("ben", "Old", 30 * 86400)]},
}


@pytest.fixture
def server():
    """Starts a pretend service. `answers` can be changed while it runs, and `asked` is what it was sent."""
    running = []

    def start(answers, key="secret-key"):
        asked = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                asked.append((url.path, parse_qs(url.query), self.headers.get("Authorization")))
                answer = answers.get(url.path)
                status, kind, data = 200, "application/json", b""
                if isinstance(answer, int):
                    status = answer
                elif isinstance(answer, tuple):
                    kind, data = answer
                elif answer is None:
                    status = 404
                elif url.path.startswith("/api/") and url.path != "/api/app/about" and (
                        self.headers.get("Authorization") != f"Bearer {key}"):
                    status = 401
                else:
                    data = json.dumps(answer).encode()
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "https://login.example/")
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        running.append(web)
        return f"http://127.0.0.1:{web.server_port}", asked

    yield start
    for web in running:
        web.shutdown()
        web.server_close()


@pytest.fixture
def admin():
    client = TestClient(main.admin, base_url="http://192.168.1.50:7401")
    client.post("/api/session", json={"password": "letmein"})
    yield client
    for s in main.linked.all():
        main.linked.remove(s["id"])
    main.db.set_setting("order", [])


def add(admin, kind, url, **more):
    return admin.post("/api/services", json={"kind": kind, "name": "Mine", "url": url, "key": "secret-key", **more})


def cards(**headers):
    return TestClient(main.public).get("/api/dashboards", headers=headers).json()


def check():
    for s in main.linked.all():
        asyncio.run(main.linked.check(s))


def test_mealie(admin, server):
    address, asked = server(dict(MEALIE))
    assert add(admin, "mealie", "https://food.example.com", address=address + "/").status_code == 200
    card = cards()[0]
    assert [(s["label"], s["value"]) for s in card["stats"]] == [
        ("Dinner", "Tacos"), ("To buy", "7"), ("Recipes", "1,234")]
    assert card["online"] and card["version"] == "v3.1" and card["url"] == "https://food.example.com"
    assert card["description"] == "Recipes and meal plans"
    assert card["recent"] == [{"at": 1796119200, "text": "New recipe: Soup"}]
    assert ("/api/households/shopping/items", {"perPage": ["1"], "queryFilter": ["checked = false"]},
            "Bearer secret-key") in asked


@pytest.mark.parametrize(("meals", "stat"), [
    ([], ("Today", "Not planned")),
    ([{"entryType": "lunch", "title": "Leftovers", "text": "", "recipe": None},
      {"entryType": "dinner", "title": "", "text": "x" * 200, "recipe": None}], ("Today", "Leftovers, " + "x" * 69)),
])
def test_meals_of_today(admin, server, meals, stat):
    address, _ = server({**MEALIE, "/api/households/mealplans/today": meals})
    assert add(admin, "mealie", address).status_code == 200
    first = cards()[0]["stats"][0]
    assert (first["label"], first["value"]) == stat


def test_audiobookshelf(admin, server):
    address, _ = server(dict(SHELF))
    assert add(admin, "audiobookshelf", address).status_code == 200
    card = cards()[0]
    assert [(s["label"], s["value"]) for s in card["stats"]] == [
        ("Listening now", "anna"), ("Past 7 days", "30m"), ("Books", "312"), ("Podcasts", "4")]
    assert [r["text"] for r in card["recent"]] == ["anna listened to Dune", "ben finished Emma", "ben listened to Old"]


@pytest.mark.parametrize(("kind", "answers", "key", "says"), [
    ("mealie", MEALIE, "wrong", "didn’t accept the key"),
    ("mealie", SHELF, "secret-key", "isn’t Mealie"),
    ("mealie", {**MEALIE, "/api/recipes": 302}, "secret-key", "login is in front"),
    ("mealie", {**MEALIE, "/api/recipes": 502}, "secret-key", "answered 502"),
    ("mealie", {**MEALIE, "/api/recipes": {"new": "shape"}}, "secret-key", "doesn’t know"),
    ("mealie", {**MEALIE, "/api/recipes": ("text/html", b"<html>")}, "secret-key", "doesn’t answer like"),
    ("mealie", MEALIE, "", "Enter the key"),
    ("audiobookshelf", {**SHELF, "/api/sessions": 404}, "secret-key", "admin account"),
])
def test_tried_before_it_is_kept(admin, server, kind, answers, key, says):
    address, _ = server(dict(answers))
    res = add(admin, kind, address, key=key)
    assert res.status_code == 422 and says in res.json()["detail"]
    assert "secret-key" not in res.text and main.linked.all() == []


@pytest.mark.parametrize("url", ["", "books", "ftp://x.com", "javascript:alert(1)", "http://a:b@x.com", "http://x y"])
def test_odd_addresses(admin, url):
    assert add(admin, "link", url).status_code == 422


def test_the_key_stays_here(admin, server, caplog):
    address, _ = server(dict(MEALIE))
    add(admin, "mealie", address)
    overview = admin.get("/api/manager")
    assert overview.json()["services"][0]["has_key"] and "secret-key" not in overview.text
    assert "secret-key" not in json.dumps(cards()) and "secret-key" not in caplog.text


def test_changing_and_removing(admin, server):
    address, asked = server(dict(MEALIE))
    add(admin, "mealie", address)
    service = admin.get("/api/manager").json()["services"][0]
    path, before = f"/api/services/{service['id']}", len(asked)
    body = {"kind": "link", "name": "Kitchen", "url": address}
    assert admin.put(path, json=body).status_code == 200
    kept = main.linked.one(service["id"])
    assert (kept["kind"], kept["name"], kept["key"], len(asked)) == ("mealie", "Kitchen", "secret-key", before)
    assert admin.put(path, json={**body, "key": "wrong"}).status_code == 422
    assert main.linked.one(service["id"])["key"] == "secret-key"
    assert admin.delete(path).status_code == 200
    assert cards() == [] and admin.put(path, json=body).status_code == 404


def test_going_down_and_losing_the_key(admin, server):
    answers = dict(MEALIE)
    address, _ = server(answers)
    add(admin, "mealie", address)
    answers["/api/recipes"] = 502
    check()
    card = cards()[0]
    assert not card["online"] and card["stats"] and card["as_of"] and card["notices"] == []
    answers["/api/recipes"] = 401
    check()
    card = cards()[0]
    assert card["online"] and card["notices"][0]["text"] == "Mealie didn’t accept the key"
    answers["/api/recipes"] = MEALIE["/api/recipes"]
    check()
    assert cards()[0]["notices"] == []


def test_a_link(admin, server):
    address, asked = server({"/": 401})
    assert add(admin, "link", address, description="The cameras").status_code == 200
    check()
    card = cards()[0]
    assert card["online"] and card["stats"] == [] and card["description"] == "The cameras"
    assert not any(auth for _, _, auth in asked)
    assert main.linked.all()[0]["key"] == ""


def test_away_from_home(admin, server, monkeypatch):
    address, _ = server(dict(MEALIE))
    add(admin, "mealie", "https://food.example.com", address=address)
    add(admin, "link", address)
    away = cards(**{"Cf-Ray": "x"})
    assert [c["url"] for c in away] == [None, None] and away[0]["stats"] == [] and away[0]["as_of"] is None
    assert away[0]["name"] == "Mine" and address not in json.dumps(away)
    monkeypatch.setattr(type(main.login), "on", True)
    request = type("Away", (), {"headers": {"cf-ray": "x"}})()
    assert [c["url"] for c in main.dashboards(request)] == ["https://food.example.com", None]


@pytest.mark.parametrize(("url", "home"), [
    ("http://192.168.1.50:9925", True), ("http://[fd00::1]", True), ("http://nas", True), ("http://nas.local", True),
    ("https://books.example.com", False), ("http://8.8.8.8", False)])
def test_only_at_home(url, home):
    assert services.only_at_home(url) is home


def test_logo(admin, server):
    page = (b'<link rel="icon" href="/favicon.ico"><link rel="icon" href="//elsewhere.example/x.svg">'
            b'<link rel="apple-touch-icon" href="/big.png">')
    address, asked = server({**MEALIE, "/": ("text/html", page), "/big.png": ("image/png", PNG)})
    add(admin, "mealie", address)
    path = f"/api/dashboards/{main.linked.all()[0]['id']}/icon"
    public = TestClient(main.public)
    drawn = public.get(path)
    assert drawn.headers["content-type"].startswith("image/svg") and ">M</text>" in drawn.text
    check()
    logo = public.get(path)
    assert (logo.content, logo.headers["content-type"]) == (PNG, "image/png")
    assert "sandbox" in logo.headers["content-security-policy"]
    assert all(auth is None for p, _, auth in asked if p in ("/", "/big.png"))


def test_uploaded_logo(admin, server):
    address, _ = server({"/": {}})
    item = add(admin, "link", address).json()["id"]
    path, shown = f"/api/icons/{item}", f"/api/dashboards/{item}/icon"
    public = TestClient(main.public)
    before = cards()[0]["icon"]
    svg = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for data, kind in ((PNG, "image/png"), (svg, "image/svg+xml"), (b"RIFF1234WEBPVP8 ", "image/webp"),
                       (b"\xff\xd8\xff\xe0", "image/jpeg")):
        assert admin.put(path, content=data).status_code == 200
        logo = public.get(shown)
        assert (logo.content, logo.headers["content-type"]) == (data, kind)
        assert "sandbox" in logo.headers["content-security-policy"]
    assert cards()[0]["icon"] != before and admin.get("/api/manager").json()["services"][0]["custom_icon"]
    for bad, status in ((b"<html><body>hi", 422), (b"", 422), (b"GIF89a", 422), (PNG + b"x" * 2**20, 413)):
        assert admin.put(path, content=bad).status_code == status
    assert public.get(shown).headers["content-type"] == "image/jpeg"  # still the last good one
    assert admin.put("/api/icons/none", content=PNG).status_code == 404
    assert public.put(path, content=PNG).status_code in (404, 405)
    assert admin.delete(path).status_code == 200 and "</text>" in public.get(shown).text
    admin.put(path, content=PNG)
    admin.delete(f"/api/services/{item}")
    assert list(main.uploaded.folder.iterdir()) == []


def test_width(admin, server):
    address, _ = server({"/": {}})
    item = add(admin, "link", address).json()["id"]
    path = f"/api/widths/{item}"
    assert cards()[0]["width"] == "normal"
    assert admin.put(path, json={"width": "wide"}).status_code == 200
    assert cards()[0]["width"] == "wide" and admin.get("/api/manager").json()["widths"] == {item: "wide"}
    assert admin.put(path, json={"width": "huge"}).status_code == 422
    assert admin.put("/api/widths/none", json={"width": "full"}).status_code == 404
    admin.delete(f"/api/services/{item}")
    assert admin.get("/api/manager").json()["widths"] == {}


def test_color(admin, server):
    address, _ = server({"/": {}})
    item = add(admin, "link", address).json()["id"]
    path = f"/api/colors/{item}"
    assert cards()[0]["color"] is None
    assert admin.put(path, json={"color": "#E58325"}).status_code == 200
    assert cards()[0]["color"] == "#e58325" and admin.get("/api/manager").json()["colors"] == {item: "#e58325"}
    for wrong in ("red", "#fff", "#e58325;background:url(x)", "#e58325\n"):
        assert admin.put(path, json={"color": wrong}).status_code == 422
    assert admin.put("/api/colors/none", json={"color": "#e58325"}).status_code == 404
    assert admin.put(path, json={"color": None}).status_code == 200
    assert cards()[0]["color"] is None
    admin.put(path, json={"color": "#e58325"})
    admin.delete(f"/api/services/{item}")
    assert admin.get("/api/manager").json()["colors"] == {}


def test_order(admin, server):
    address, _ = server({"/": {}})
    for name in ("One", "Two", "Three"):
        add(admin, "link", address, name=name)
    ids = admin.get("/api/manager").json()["order"]
    assert admin.put("/api/order", json={"ids": [ids[2], ids[0], "gone", ids[1]]}).status_code == 200
    assert [c["name"] for c in cards()] == ["Three", "One", "Two"]
    assert admin.get("/api/manager").json()["order"] == [ids[2], ids[0], ids[1]]
