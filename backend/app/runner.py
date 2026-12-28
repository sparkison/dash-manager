"""Runs one app as a process: starts it, passes on its output, and restarts it when it stops by itself."""
import asyncio
import contextlib
import logging
import os
import signal
import socket
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger("dash-manager")
STOP_SECONDS = 10
STEADY_SECONDS = 60  # running this long counts as recovered
MAX_WAIT = 60


@dataclass
class Launch:
    command: list[str]
    folder: Path
    env: dict[str, str]
    port: int
    health: str


def port_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))  # noqa: S104 - the address the apps use
        except OSError:
            return False
    with socket.socket() as s:  # macOS lets both bind when the other only listens on localhost
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) != 0


class Runner:
    def __init__(self, app_id: str, prepare: Callable[[], Launch]):
        self.app_id = app_id
        self._prepare = prepare  # asked before every start, so changed settings are picked up
        self._task: asyncio.Task | None = None
        self._process: asyncio.subprocess.Process | None = None
        self.output: deque[str] = deque(maxlen=500)
        self.error: str | None = None
        self.started_at: float | None = None
        self.healthy = False

    @property
    def state(self) -> str:
        if not self._task or self._task.done():
            return "stopped"
        if self._process:
            return "running" if self.healthy else "starting"
        return "failed" if self.error else "starting"

    def start(self) -> None:
        if not self._task or self._task.done():
            self.error = None
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if not self._task:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None
        self.error = None

    async def _run(self) -> None:
        wait = 1
        while True:
            began = time.monotonic()
            try:
                code = await self._run_once()
                self.error = f"It stopped by itself (exit code {code})"
            except OSError as e:
                self.error = str(e)
            if time.monotonic() - began > STEADY_SECONDS:
                wait = 1
            log.warning("%s: %s. Trying again in %s s", self.app_id, self.error, wait)
            await asyncio.sleep(wait)
            wait = min(wait * 2, MAX_WAIT)

    async def _run_once(self) -> int:
        launch = await asyncio.to_thread(self._prepare)
        if not await asyncio.to_thread(port_free, launch.port):
            raise OSError(f"Port {launch.port} is used by something else")
        self._process = await asyncio.create_subprocess_exec(
            *launch.command, cwd=launch.folder, env=launch.env, start_new_session=True,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        self.started_at = time.time()
        reader = asyncio.create_task(self._read(self._process.stdout))
        checker = asyncio.create_task(self._check(launch))
        try:
            return await self._process.wait()
        finally:
            checker.cancel()
            await self._end(self._process)
            reader.cancel()
            self._process, self.started_at, self.healthy = None, None, False

    async def _end(self, process: asyncio.subprocess.Process) -> None:
        """Asks the app and anything it started to stop, and insists after a while."""
        for sig in (signal.SIGTERM, signal.SIGKILL):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, sig)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(process.wait(), STOP_SECONDS)
                return

    async def _read(self, stream: asyncio.StreamReader) -> None:
        while True:
            try:
                line = await stream.readline()
            except ValueError:  # a line longer than the buffer
                continue
            if not line:
                return
            text = line.decode(errors="replace").rstrip()
            self.output.append(text)
            print(f"[{self.app_id}] {text}", flush=True)

    async def _check(self, launch: Launch) -> None:
        url = f"http://127.0.0.1:{launch.port}{launch.health}"
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            while True:
                try:
                    self.healthy = (await client.get(url)).is_success
                except httpx.HTTPError:
                    self.healthy = False
                await asyncio.sleep(15 if self.healthy else 0.5)
