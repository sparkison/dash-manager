import asyncio
import hashlib
import shutil

import httpx
import pytest

from app import bundles, releases, summaries
from app.db import Database
from app.manager import Busy, Manager, ManagerError, clean_options


@pytest.fixture
def data(tmp_path):
    return tmp_path / "data"


def run(data, scenario):
    """Runs a scenario against a manager, and always stops what it started."""
    async def go():
        manager = Manager(Database(data / "manager.db"), data, healthy_within=20)
        await manager.open()
        try:
            await scenario(manager)
        finally:
            await manager.close()
    asyncio.run(go())


async def install(manager, bundle):
    copy = bundle.with_suffix(".copy")
    shutil.copy(bundle, copy)
    manager.install_file(copy)
    await manager._task
    return manager.job["error"]


async def ask(manager):
    async with httpx.AsyncClient(trust_env=False) as client:
        return (await client.get(f"http://127.0.0.1:{manager.db.app('tiny')['port']}/")).json()


async def healthy(manager):
    for _ in range(100):
        if manager.runner("tiny").healthy:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(manager.runner("tiny").error)


def test_install_configure_and_uninstall(data, make_bundle, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "secret")

    settings = [{"key": k, "label": k, "type": "number", "default": "5"} for k in ("GIVEN", "CLEARED")]

    async def scenario(manager):
        assert await install(manager, make_bundle(settings=settings)) is None
        env = await ask(manager)
        assert env["ADMIN_PASSWORD"] == "" and env["PRIVATE"] == "false"  # not dash-manager's own password
        assert "GITHUB_TOKEN" not in env
        assert env["DATA_DIR"] == str(data / "apps/tiny")

        port = manager.db.app("tiny")["port"]
        await manager.configure("tiny", {"port": port, "password_mode": "own", "password": "pw", "private": True,
                                         "options": {"CLEARED": ""}})
        await healthy(manager)
        env = await ask(manager)
        assert (env["ADMIN_PASSWORD"], env["PRIVATE"]) == ("pw", "true")
        assert env["GIVEN"] == "5" and "CLEARED" not in env  # an empty number would crash an app that reads it
        with pytest.raises(ManagerError, match="own"):
            await manager.configure("tiny", {"port": 7401})

        await manager.uninstall("tiny")
        assert not (data / "code/tiny").exists() and (data / "apps/tiny/starts.txt").exists()
        assert manager.db.apps() == []
    run(data, scenario)


def test_update_keeps_data_and_settings(data, make_bundle):
    async def scenario(manager):
        await install(manager, make_bundle("v1"))
        assert await install(manager, make_bundle("v2")) is None
        assert (await ask(manager))["version"] == "v2"
        assert (data / "apps/tiny/starts.txt").read_text() == "v1 v2 "
        assert len(list((data / "code/tiny").iterdir())) == 1
        assert len(list((data / "backups/tiny").iterdir())) == 1
    run(data, scenario)


def test_broken_update_is_undone(data, make_bundle):
    async def scenario(manager):
        await install(manager, make_bundle("v1", backup_exclude=["videos"]))
        (data / "apps/tiny/videos").mkdir()
        (data / "apps/tiny/videos/a.mp4").write_text("big")
        error = await install(manager, make_bundle("v2", broken=True))
        assert "v2 didn’t start" in error and "cannot start" in error
        await healthy(manager)
        assert (await ask(manager))["version"] == "v1"
        # what v2 wrote is gone, and what wasn't backed up is still there
        assert "v2" not in (data / "apps/tiny/starts.txt").read_text()
        assert (data / "apps/tiny/videos/a.mp4").exists()
        assert not list((data / "backups/tiny").iterdir())[0].joinpath("videos").exists()
        app = manager.db.app("tiny")
        assert app["pending"] is None and app["version"] == "v1"
    run(data, scenario)


def test_interrupted_update_is_undone_at_the_next_start(data, make_bundle):
    async def interrupted(manager):
        await install(manager, make_bundle("v1"))
        real = manager._start_and_wait

        async def killed(app_id):
            await real(app_id)
            await asyncio.sleep(60)
        manager._start_and_wait = killed
        manager.install_file(make_bundle("v2"))
        while (manager.db.app("tiny")["version"], manager.runner("tiny").healthy) != ("v2", True):
            await asyncio.sleep(0.1)
    run(data, interrupted)

    async def afterwards(manager):
        await healthy(manager)
        assert (await ask(manager))["version"] == "v1"
        assert "v2" not in (data / "apps/tiny/starts.txt").read_text()
    run(data, afterwards)


def test_stopped_app_stays_stopped_after_an_update(data, make_bundle):
    async def scenario(manager):
        await install(manager, make_bundle("v1"))
        await manager.set_enabled("tiny", False)
        assert await install(manager, make_bundle("v2")) is None
        assert manager.runner("tiny").state == "stopped"
    run(data, scenario)


def test_restarts_an_app_that_crashes(data, make_bundle):
    async def scenario(manager):
        await install(manager, make_bundle())
        manager.runner("tiny")._process.kill()
        await asyncio.sleep(0.3)
        await healthy(manager)
        assert (data / "apps/tiny/starts.txt").read_text() == "v1 v1 "
    run(data, scenario)


def test_port_in_use(data, make_bundle):
    async def scenario(manager):
        await install(manager, make_bundle())
        port = manager.db.app("tiny")["port"]
        error = await install(manager, make_bundle(id="other"))
        assert error is None
        assert manager.db.app("other")["port"] == port + 1  # two apps wanting one port
        await manager.runner("other").stop()
        server = await asyncio.start_server(lambda r, w: w.close(), "0.0.0.0", port + 1)  # noqa: S104
        manager.runner("other").start()
        await asyncio.sleep(0.5)
        assert "used by something else" in manager.runner("other").error
        server.close()
    run(data, scenario)


def test_one_thing_at_a_time(data, make_bundle):
    async def scenario(manager):
        manager.install_file(make_bundle())
        with pytest.raises(Busy):
            manager.install_file(make_bundle())
        await manager._task
    run(data, scenario)


def test_bad_bundles_leave_nothing_behind(data, make_bundle, tmp_path):
    junk = tmp_path / "junk.tar.gz"
    junk.write_bytes(b"not a tar")

    async def scenario(manager):
        for bundle, message in (
            (junk, "unpacked"),
            (make_bundle(extra={"../../escaped": "x"}), "outside"),
            (make_bundle(icon="../../../manager.db"), "no ../"),
            (make_bundle(settings=[{"key": "ADMIN_PASSWORD", "label": "x"}]), "set by dash-manager"),
            (make_bundle(extra={"requirements.txt": "no-such-package-zzz==9"}), "packages"),
        ):
            error = await install(manager, bundle)
            assert error and message in error
        assert [f for d in (data / "code").iterdir() for f in ([d] if d.name.startswith(".") else d.iterdir())] == []
        assert manager.db.apps() == []
    run(data, scenario)


def test_update_from_github(data, make_bundle, monkeypatch):
    bundle = {"path": make_bundle("v1"), "version": "v1"}

    def github(request):
        content = bundle["path"].read_bytes()
        if request.url.path.endswith("/latest"):
            return httpx.Response(200, json={"tag_name": bundle["version"], "assets": [{
                "name": "tiny-bundle.tar.gz", "url": "https://api.github.com/asset",
                "digest": bundle.get("digest") or f"sha256:{hashlib.sha256(content).hexdigest()}"}]})
        return httpx.Response(200, content=content)
    client = httpx.Client(transport=httpx.MockTransport(github))
    monkeypatch.setattr(releases.httpx, "get", lambda url, timeout, follow_redirects, headers: client.get(url))
    monkeypatch.setattr(releases.httpx, "stream",
                        lambda method, url, timeout, follow_redirects, headers: client.stream(method, url))

    async def scenario(manager):
        manager.install_from_github("sparkison/tiny")
        await manager._task
        assert manager.job["error"] is None
        bundle.update(path=make_bundle("v2"), version="v2")
        assert await manager.check_updates() == []
        assert manager.db.app("tiny")["latest"]["version"] == "v2"
        manager.update("tiny")
        await manager._task
        assert (await ask(manager))["version"] == "v2"

        bundle.update(path=make_bundle("v3"), version="v3", digest="sha256:0")
        manager.update("tiny")
        await manager._task
        assert "checksum" in manager.job["error"]
        bundle.update(version="v4", digest=None)
        manager.update("tiny")
        await manager._task
        assert "its bundle says v3" in manager.job["error"]
        assert (await ask(manager))["version"] == "v2"
    run(data, scenario)


def test_repos():
    for text in ("sparkison/jarvis", "https://github.com/sparkison/jarvis", "https://github.com/Sparkison/jarvis.git"):
        assert releases.parse_repo(text).lower() == "sparkison/jarvis"
    for text in ("evil/jarvis", "https://example.com/sparkison/jarvis", "sparkison/..", "sparkison"):
        with pytest.raises(releases.ReleaseError):
            releases.parse_repo(text)


def test_options():
    manifest = {"settings": [bundles.Setting(key="N", label="N", type="number").model_dump(),
                             bundles.Setting(key="S", label="S", type="password").model_dump()]}
    assert clean_options(manifest, {"N": "5", "S": None, "OTHER": "x"}, {"S": "kept"}) == {"N": "5", "S": "kept"}
    with pytest.raises(ManagerError):
        clean_options(manifest, {"N": "five"}, {})


def test_collects_summaries(data, make_bundle, caplog):
    async def scenario(manager):
        file = data / "apps/tiny/summary.json"
        collector = summaries.Summaries(manager)

        async def collect():
            collector._asked.clear()
            await collector.collect()
            return manager.db.app("tiny")["summary"]
        await install(manager, make_bundle())
        assert await collect() is None  # an app without one
        file.write_text('{"stats": [{"label": "Plants", "value": "3"}], "more": 1}')
        kept = await collect()
        assert kept["stats"] == [{"label": "Plants", "value": "3", "hidden": False}]
        assert kept["notices"] == [] and kept["at"]
        await collector.collect()  # not due yet
        for wrong in ('{"stats": [{"label": 3}]}', "nonsense", '{"stats": [{"label": 3}]}'):
            file.write_text(wrong)
            assert await collect() == kept
        await manager.set_enabled("tiny", False)
        assert await collect() == kept
    run(data, scenario)
    assert "no usable summary" in caplog.text
