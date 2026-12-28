import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def admin():
    return TestClient(main.admin, base_url="http://192.168.1.50:7401")


def test_public_port_has_no_controls():
    public = TestClient(main.public)
    assert public.get("/api/session").json() == {"admin": False, "authenticated": False}
    assert public.get("/api/dashboards").json() == []
    paths = {(m, r.path) for r in main.public.routes for m in getattr(r, "methods", None) or ()}
    assert {m for m, _ in paths} <= {"GET", "HEAD"}
    assert not any("manager" in p or p.startswith("/api/apps") for _, p in paths)


def test_everything_on_the_admin_port_needs_the_password(admin):
    open_paths = {"/api/session", "/api/health", "/api/dashboards", "/api/dashboards/{app_id}/icon", "/{path:path}"}
    for route in main.admin.routes:
        if route.path in open_paths or not route.path.startswith("/api/"):
            continue
        for method in route.methods - {"HEAD"}:
            path = route.path.replace("{app_id}", "x").replace("{action}", "start")
            assert admin.request(method, path, json={}).status_code == 401, (method, path)


def test_log_in(admin):
    assert admin.post("/api/session", json={"password": "wrong"}).status_code == 401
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
