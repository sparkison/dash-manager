import asyncio
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import Database


@pytest.fixture
def admin():
    return TestClient(main.admin, base_url="http://192.168.1.50:7401")


def test_public_port_has_no_controls():
    public = TestClient(main.public)
    session = public.get("/api/session").json()
    assert not session["admin"] and session["admin_url"].endswith(":7401")
    for header in ("Cf-Ray", "Cf-Connecting-Ip"):
        assert public.get("/api/session", headers={header: "x"}).json()["admin_url"] is None
    assert public.get("/api/dashboards").json() == []
    paths = {(m, r.path) for r in main.public.routes for m in getattr(r, "methods", None) or ()}
    assert {m for m, _ in paths} <= {"GET", "HEAD"}
    assert not any("manager" in p or p.startswith("/api/apps") for _, p in paths)


def test_everything_on_the_admin_port_needs_the_password(admin):
    open_paths = {"/api/session", "/api/health", "/api/dashboards", "/api/dashboards/{app_id}/icon",
                  "/api/weather", "/api/calendar", "/{path:path}"}
    for route in main.admin.routes:
        if route.path in open_paths or not route.path.startswith("/api/"):
            continue
        for method in route.methods - {"HEAD"}:
            path = route.path.replace("{app_id}", "x").replace("{action}", "start")
            assert admin.request(method, path, json={}).status_code == 401, (method, path)


def test_log_in(admin):
    assert admin.post("/api/session", json={"password": "wrong"}).status_code == 401
    assert admin.get("/api/session").json()["public_url"] == "http://192.168.1.50:7400"
    assert admin.post("/api/session", json={"password": "letmein"}).status_code == 200
    overview = admin.get("/api/manager").json()
    assert overview["apps"] == [] and overview["lan_host"] == "192.168.1.50"
    assert admin.post("/api/apps", json={"repo": "someone-else/app"}).status_code == 422
    assert admin.post("/api/apps/none/start").status_code == 404


def test_refuses_the_tunnel_and_other_websites(admin):
    login = {"password": "letmein"}
    assert admin.post("/api/session", json=login, headers={"Cf-Ray": "x"}).status_code == 403
    assert admin.post("/api/session", json=login, headers={"Origin": "http://192.168.1.50:7220"}).status_code == 403
    assert admin.post("/api/session", json=login, headers={"Origin": "http://192.168.1.50:7401"}).status_code == 200


def test_behind_a_proxy(admin):
    """A proxy can change Host, which used to look like another website."""
    def status(**headers):
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        return admin.post("/api/session", json={"password": "letmein"}, headers=headers).status_code
    assert status(Origin="http://localhost:5173", Sec_Fetch_Site="same-origin") == 200
    assert status(Origin="https://dash.test", X_Forwarded_Host="dash.test") == 200
    assert status(Origin="https://dash.test") == 403
    # another website, or another app on this server
    assert status(Origin="http://192.168.1.50:7401", Sec_Fetch_Site="cross-site") == 403
    assert status(Origin="http://192.168.1.50:7401", Sec_Fetch_Site="same-site") == 403


@pytest.fixture
def app():
    main.db.add_app({
        "id": "tiny", "version": "v1", "code": "x", "port": 7300, "latest": {"version": "v2", "page": None},
        "manifest": {"name": "Tiny", "description": "", "icon": "", "private": False, "settings": []},
        "summary": {"at": 5, "stats": [{"label": "Spent", "value": "$9"}], "notices": [], "recent": []},
    })
    yield "tiny"
    main.db.remove_app("tiny")


def test_who_sees_a_summary(app):
    public = TestClient(main.public)

    def sees(away):
        [d] = public.get("/api/dashboards", headers={"Cf-Ray": "x"} if away else {}).json()
        assert d["name"] == "Tiny"
        assert bool(d["stats"]) == bool(d["as_of"]) == bool(d["notices"])
        return bool(d["stats"])
    assert [sees(away=False), sees(away=True)] == [True, False]  # unless it's changed
    main.db.update_app(app, {"share": "everywhere"})
    assert [sees(away=False), sees(away=True)] == [True, True]
    main.db.update_app(app, {"share": "nobody"})
    assert [sees(away=False), sees(away=True)] == [False, False]


def test_title(admin):
    public = TestClient(main.public)
    admin.post("/api/session", json={"password": "letmein"})

    def titles():
        away = public.get("/api/session", headers={"Cf-Ray": "x"}).json()["title"]
        return {public.get("/api/session").json()["title"], admin.get("/api/session").json()["title"], away}

    def save(**settings):
        return admin.put("/api/settings", json={"lan_host": "192.168.1.50", **settings}).status_code
    assert titles() == {"Dashboards"}
    assert save(title="  Our House ") == 200 and titles() == {"Our House"}
    assert save() == 200 and titles() == {"Our House"}
    assert save(title="x" * 41) == 422 and save(title="a\nb") == 422
    assert save(title="") == 200 and titles() == {"Dashboards"}


def test_order(admin, app):
    public = TestClient(main.public)
    admin.post("/api/session", json={"password": "letmein"})

    def add(app_id, port):
        main.db.add_app({**{k: v for k, v in main.db.app(app).items() if k != "id"}, "id": app_id, "port": port})

    def shown():
        ids = [a["id"] for a in public.get("/api/dashboards").json()]
        assert ids == [a["id"] for a in admin.get("/api/manager").json()["apps"]]
        return ids
    add("b", 7301)
    add("c", 7302)
    try:
        assert shown() == ["tiny", "b", "c"]
        assert admin.put("/api/order", json={"ids": ["c", "gone", "tiny", "c", "b"]}).status_code == 200
        assert shown() == ["c", "tiny", "b"]
        add("a", 7303)  # a new one goes last
        assert shown() == ["c", "tiny", "b", "a"]
    finally:
        for app_id in "abc":
            main.db.remove_app(app_id)
        main.db.set_setting("order", [])


def test_weather(admin, monkeypatch):
    public = TestClient(main.public)
    admin.post("/api/session", json={"password": "letmein"})
    assert public.get("/api/weather").json() is None
    town = {"name": "Provo", "region": "Utah", "country_code": "US", "latitude": 40.2, "longitude": -111.7}
    assert admin.put("/api/place", json=town).status_code == 200
    calls = []
    monkeypatch.setattr(main.weather, "forecast", lambda place: calls.append(place) or {"temperature": 50})
    asyncio.run(main.forecasts.refresh())
    asyncio.run(main.forecasts.refresh())
    assert calls == [town]
    assert public.get("/api/weather").json() == {"temperature": 50, "place": "Provo"}
    assert public.get("/api/weather", headers={"Cf-Ray": "x"}).json() == {"temperature": 50, "place": None}
    assert admin.delete("/api/place").status_code == 200
    assert public.get("/api/weather").json() is None


def test_adds_columns_to_a_database_from_before(tmp_path):
    old = sqlite3.connect(tmp_path / "old.db")
    old.execute("CREATE TABLE apps (id TEXT PRIMARY KEY, enabled INTEGER, private INTEGER)")
    old.execute("INSERT INTO apps VALUES ('tiny', 1, 0)")
    old.commit()
    old.close()
    [app] = Database(tmp_path / "old.db").apps()
    assert app["share"] == "home" and app["summary"] is None
