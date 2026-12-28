"""Installs, updates, configures and runs the apps.

DATA_DIR/
  manager.db                 which apps there are and how they're set up
  apps/<id>/                 an app's own data: its DATA_DIR
  code/<id>/<version>-<x>/   its unpacked bundle, with a virtual environment in .venv
  backups/<id>/<time>/       a copy of its data from before an update
"""
import asyncio
import hashlib
import logging
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import uv

from . import bundles, config, releases
from .db import Database
from .runner import Launch, Runner

log = logging.getLogger("dash-manager")
BACKUPS_KEPT = 3
HEALTHY_WITHIN = 90
PASSED_ON = ("PATH", "HOME", "LANG", "LC_ALL", "TZ", "SSL_CERT_FILE")  # never dash-manager's own password


class ManagerError(Exception):
    pass


class Busy(ManagerError):
    pass


class Manager:
    def __init__(self, db: Database, data: Path, healthy_within: float = HEALTHY_WITHIN):
        self.db = db
        self.data = data
        self.healthy_within = healthy_within
        self.runners: dict[str, Runner] = {}
        self._tokens: dict[str, str] = {}
        # What's being worked on, or how the last thing went. One at a time keeps this simple and safe.
        self.job: dict | None = None
        self._task: asyncio.Task | None = None

    # --- starting and stopping -----------------------------------------------------
    async def open(self) -> None:
        for app in self.db.apps():
            if app["pending"]:  # dash-manager stopped halfway through an update
                log.warning("%s: an update was interrupted, going back to %s", app["id"], app["pending"]["version"])
                await asyncio.to_thread(self._undo, app["id"])
        for app in self.db.apps():
            if app["enabled"]:
                self.runner(app["id"]).start()

    async def close(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        await asyncio.gather(*(r.stop() for r in self.runners.values()))

    def runner(self, app_id: str) -> Runner:
        if app_id not in self.runners:
            self.runners[app_id] = Runner(app_id, lambda: self.launch(app_id))
        return self.runners[app_id]

    async def set_enabled(self, app_id: str, enabled: bool) -> None:
        self.check_idle()
        self.db.update_app(app_id, {"enabled": int(enabled)})
        if enabled:
            self.runner(app_id).start()
        else:
            await self.runner(app_id).stop()

    async def restart(self, app_id: str) -> None:
        self.check_idle()
        await self.runner(app_id).stop()
        if self.db.app(app_id)["enabled"]:
            self.runner(app_id).start()

    async def configure(self, app_id: str, fields: dict) -> None:
        """Saves how an app is set up. It reads that when it starts, so it's restarted."""
        self.check_idle()
        port = fields["port"]
        if port in (config.PORT, config.ADMIN_PORT):
            raise ManagerError(f"Port {port} is dash-manager’s own")
        if other := next((a for a in self.db.apps() if a["port"] == port and a["id"] != app_id), None):
            raise ManagerError(f"{other['manifest']['name']} already uses port {port}")
        self.db.update_app(app_id, fields)
        await self.restart(app_id)

    async def restart_shared(self) -> None:
        """After the shared password changed."""
        for app in self.db.apps():
            if app["password_mode"] == "shared":  # noqa: S105
                await self.restart(app["id"])

    # --- running an app ------------------------------------------------------------
    def launch(self, app_id: str) -> Launch:
        app = self.db.app(app_id)
        folder, manifest = self.code(app), app["manifest"]
        self._install_requirements(folder)  # done already, unless dash-manager's Python has changed since
        data = self.data / "apps" / app_id
        data.mkdir(parents=True, exist_ok=True)
        password = self.password(app)
        env = {k: os.environ[k] for k in PASSED_ON if k in os.environ}
        options = {s["key"]: app["options"].get(s["key"], s["default"]) for s in manifest["settings"]}
        env |= {key: value for key, value in options.items() if value}  # left out, so the app uses its own default
        env |= {
            "PATH": f"{folder / '.venv/bin'}:{env.get('PATH', os.defpath)}",
            "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "PORT": str(app["port"]), "DATA_DIR": str(data), "STATIC_DIR": str(folder / "static"),
            "ADMIN_PASSWORD": password, "SUMMARY_TOKEN": self.token(app_id),
            # apps refuse to start when private without a password
            "PRIVATE": "true" if app["private"] and password and manifest["private"] else "false",
        }
        command = [part.replace("{port}", str(app["port"])) for part in manifest["command"]]
        command[0] = str(folder / ".venv/bin" / command[0])
        return Launch(command, folder, env, app["port"], manifest["health"])

    def token(self, app_id: str) -> str:
        """Lets us read an app's summary when it's private. New each time dash-manager starts."""
        return self._tokens.setdefault(app_id, secrets.token_urlsafe(32))

    def password(self, app: dict) -> str:
        return {"none": "", "own": app["password"], "shared": self.db.get_setting("shared_password", "")}[
            app["password_mode"]]

    def code(self, app: dict) -> Path:
        return self.data / "code" / app["id"] / app["code"]

    def _install_requirements(self, folder: Path) -> None:
        requirements, venv = folder / "requirements.txt", folder / ".venv"
        made_for = "\n".join([sys.base_prefix, platform.python_version(), platform.machine(),
                              hashlib.sha256(requirements.read_bytes()).hexdigest()])
        ready = venv / ".ready"
        if ready.is_file() and ready.read_text() == made_for:
            return
        shutil.rmtree(venv, ignore_errors=True)
        env = {k: os.environ[k] for k in PASSED_ON if k in os.environ}
        env |= {"UV_CACHE_DIR": str(self.data / "cache"), "UV_PYTHON_DOWNLOADS": "never"}
        for args in (["venv", "--python", sys.executable, str(venv)],
                     ["pip", "install", "--python", str(venv / "bin/python"), "-r", str(requirements)]):
            done = subprocess.run([uv.find_uv_bin(), "--no-config", *args], cwd=folder, env=env,  # noqa: S603
                                  capture_output=True, text=True)
            if done.returncode:
                raise OSError(f"Its Python packages couldn’t be installed: {done.stderr.strip()[-600:]}")
        ready.write_text(made_for)

    # --- installing and updating ---------------------------------------------------
    def check_idle(self) -> None:
        if self.job and self.job["running"]:
            raise Busy("Something is being installed or updated. Try again when that’s done.")

    def _begin(self, title: str, work: Callable, app_id: str | None = None) -> None:
        self.check_idle()
        self.job = {"id": secrets.token_hex(4), "app": app_id, "title": title, "step": "Starting",
                    "running": True, "error": None}

        async def run() -> None:
            try:
                await work()
            except (ManagerError, bundles.BundleError, releases.ReleaseError, OSError) as e:
                log.warning("%s: %s", title, e)
                self.job["error"] = str(e)
            except Exception as e:
                log.exception("%s", title)
                self.job["error"] = f"Something went wrong: {e}"
            finally:
                self.job["running"] = False

        self._task = asyncio.create_task(run())

    def _step(self, text: str) -> None:
        self.job["step"] = text

    def install_from_github(self, repo: str) -> None:
        async def work() -> None:
            self._step("Looking for the latest release")
            release = await asyncio.to_thread(releases.latest, repo)
            await self._download_and_apply(repo, release)

        self._begin(f"Installing {repo.split('/')[1]}", work)

    def update(self, app_id: str) -> None:
        app = self.db.app(app_id)
        if not app["repo"]:
            raise ManagerError("This app was installed from a file. Install a newer file to update it.")

        async def work() -> None:
            self._step("Looking for the latest release")
            release = await asyncio.to_thread(releases.latest, app["repo"])
            self.db.update_app(app_id, {"latest": release})
            if release["version"] != app["version"]:
                await self._download_and_apply(app["repo"], release, app_id)

        self._begin(f"Updating {app['manifest']['name']}", work, app_id)

    async def _download_and_apply(self, repo: str, release: dict, app_id: str | None = None) -> None:
        self._step(f"Downloading {release['version']}")
        with tempfile.TemporaryDirectory(dir=self.data) as tmp:
            archive = Path(tmp) / "bundle"
            await asyncio.to_thread(releases.download, release, archive)
            await self._apply(archive, repo, release, app_id)

    def install_file(self, archive: Path) -> None:
        async def work() -> None:
            try:
                await self._apply(archive, None, None)
            finally:
                archive.unlink(missing_ok=True)

        self._begin("Installing from a file", work)

    async def _apply(self, archive: Path, repo: str | None, release: dict | None, app_id: str | None = None) -> None:
        """Installs a bundle: a new app, or another version of one that's here already."""
        self._step("Unpacking")
        unpacked = self.data / "code" / f".new-{secrets.token_hex(4)}"
        folder = None
        try:
            manifest = await asyncio.to_thread(bundles.unpack, archive, unpacked)
            if release and manifest["version"] != release["version"]:
                raise ManagerError(f"The release is called {release['version']}, but its bundle says "
                                   f"{manifest['version']}")
            if app_id and manifest["id"] != app_id:
                raise ManagerError(f"That release is a different app, {manifest['id']}")
            current = self.db.app(manifest["id"])
            if current and repo and current["repo"] and current["repo"].lower() != repo.lower():
                raise ManagerError(f"{manifest['id']} is already installed from {current['repo']}")
            folder = self.data / "code" / manifest["id"] / f"{manifest['version']}-{secrets.token_hex(3)}"
            folder.parent.mkdir(exist_ok=True)
            unpacked.rename(folder)
            self._step("Installing its Python packages")
            await asyncio.to_thread(self._install_requirements, folder)
            new = {"version": manifest["version"], "code": folder.name, "manifest": manifest}
            if release:
                new |= {"repo": repo, "latest": release}
            if current:
                await self._replace(current, new)
            else:
                await self._add(manifest, new)
        except BaseException:
            shutil.rmtree(unpacked, ignore_errors=True)
            app = folder and self.db.app(folder.parent.name)
            if folder and (not app or app["code"] != folder.name):
                shutil.rmtree(folder, ignore_errors=True)
            raise

    async def _add(self, manifest: dict, new: dict) -> None:
        taken = {config.PORT, config.ADMIN_PORT, *(a["port"] for a in self.db.apps())}
        port = manifest["port"]
        while port in taken:
            port += 1
        self.db.add_app({"id": manifest["id"], "port": port, **new})
        await self._start_and_wait(manifest["id"])

    async def _replace(self, current: dict, new: dict) -> None:
        """Changes the version, and changes it back, data included, if the new one doesn't come up."""
        app_id = current["id"]
        self._step("Backing up its data")
        await self.runner(app_id).stop()
        try:
            backup = await asyncio.to_thread(self._back_up, current)
        except BaseException:
            if current["enabled"]:
                self.runner(app_id).start()
            raise
        self.db.update_app(app_id, {**new, "pending": {
            "version": current["version"], "code": current["code"], "manifest": current["manifest"],
            "repo": current["repo"], "backup": backup,
        }})
        try:
            await self._start_and_wait(app_id)
        except ManagerError as e:
            self._step(f"Going back to {current['version']}")
            await self.runner(app_id).stop()
            await asyncio.to_thread(self._undo, app_id)
            if current["enabled"]:
                self.runner(app_id).start()
            raise ManagerError(f"{new['version']} didn’t start, so {current['version']} and its data were put back. "
                               f"{e}") from e
        self.db.update_app(app_id, {"pending": None})
        if not current["enabled"]:
            await self.runner(app_id).stop()
        await asyncio.to_thread(self._tidy, app_id)

    async def _start_and_wait(self, app_id: str) -> None:
        self._step("Starting it")
        runner = self.runner(app_id)
        runner.start()
        deadline = time.monotonic() + self.healthy_within
        while not runner.healthy:
            if runner.error or time.monotonic() > deadline:
                last = " / ".join(list(runner.output)[-3:])
                raise ManagerError(f"{runner.error or 'It didn’t answer in time'}. {last}".strip())
            await asyncio.sleep(0.2)

    # --- backups -------------------------------------------------------------------
    def _back_up(self, app: dict) -> str:
        """Only call this while the app is stopped, so its database is complete on disk."""
        source = self.data / "apps" / app["id"]
        source.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        target = self.data / "backups" / app["id"] / name
        left_out = set(app["manifest"]["backup_exclude"])
        try:
            shutil.copytree(source, target, symlinks=True,
                            ignore=lambda folder, names: left_out & set(names) if Path(folder) == source else ())
        except (OSError, shutil.Error) as e:
            shutil.rmtree(target, ignore_errors=True)
            raise ManagerError(f"Its data couldn’t be backed up, so nothing was changed: {e}") from e
        return name

    def _undo(self, app_id: str) -> None:
        """Can be repeated if it's interrupted: the backup stays until it's finished."""
        app = self.db.app(app_id)
        before = app["pending"]
        data, backup = self.data / "apps" / app_id, self.data / "backups" / app_id / before["backup"]
        keep = set(before["manifest"]["backup_exclude"])
        for entry in data.iterdir():
            if entry.name in keep:
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        shutil.copytree(backup, data, symlinks=True, dirs_exist_ok=True)
        self.db.update_app(app_id, {**{k: before[k] for k in ("version", "code", "manifest", "repo")},
                                    "pending": None})
        self._tidy(app_id)

    def _tidy(self, app_id: str) -> None:
        """Keeps the version in use and the newest few backups."""
        app = self.db.app(app_id)
        for folder in (self.data / "code" / app_id).iterdir():
            if folder.name != app["code"]:
                shutil.rmtree(folder, ignore_errors=True)
        backups = self.data / "backups" / app_id
        for folder in sorted(backups.iterdir() if backups.is_dir() else [])[:-BACKUPS_KEPT]:
            shutil.rmtree(folder, ignore_errors=True)

    async def uninstall(self, app_id: str) -> None:
        """Removes the app but not its data, which is used again if it's reinstalled."""
        self.check_idle()
        await self.runner(app_id).stop()
        del self.runners[app_id]
        self.db.remove_app(app_id)
        await asyncio.to_thread(shutil.rmtree, self.data / "code" / app_id, True)

    # --- looking for updates -------------------------------------------------------
    async def check_updates(self) -> list[str]:
        problems = []
        for app in self.db.apps():
            if not app["repo"]:
                continue
            try:
                release = await asyncio.to_thread(releases.latest, app["repo"])
                self.db.update_app(app["id"], {"latest": release})
            except releases.ReleaseError as e:
                problems.append(f"{app['manifest']['name']}: {e}")
        self.db.set_setting("checked_at", int(time.time()))
        return problems

    async def keep_checking(self) -> None:
        while True:
            due = (self.db.get_setting("checked_at") or 0) + config.UPDATE_CHECK_INTERVAL
            await asyncio.sleep(max(5, min(due - time.time(), config.UPDATE_CHECK_INTERVAL)))
            for problem in await self.check_updates():
                log.warning("Checking for updates: %s", problem)


def clean_options(manifest: dict, given: dict[str, str | None], before: dict[str, str]) -> dict[str, str]:
    """Values for the app's own settings. None leaves one as it is."""
    options = {}
    for s in manifest["settings"]:
        value = given.get(s["key"])
        if value is None:
            if s["key"] in before:
                options[s["key"]] = before[s["key"]]
            continue
        value = value.strip()
        if "\0" in value or "\n" in value:
            raise ManagerError(f"{s['label']} has to be a single line")
        if s["type"] == "number" and value and not re.fullmatch(r"-?\d+(\.\d+)?", value):
            raise ManagerError(f"{s['label']} has to be a number")
        if s["type"] == "boolean" and value not in ("true", "false"):
            raise ManagerError(f"{s['label']} has to be on or off")
        options[s["key"]] = value
    return options
