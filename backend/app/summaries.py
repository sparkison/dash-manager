"""What the dashboards page shows about each app. Apps answer it on /api/summary; ones that don't are still listed."""
import asyncio
import logging
import time
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .manager import Manager

log = logging.getLogger("dash-manager")
EVERY = 60  # seconds
Text = Annotated[str, Field(max_length=300)]


class Stat(BaseModel):
    label: Annotated[str, Field(max_length=80)]
    value: Annotated[str, Field(max_length=80)]
    hidden: bool = False  # shown as dots until someone selects it. It still reaches the browser


class Notice(BaseModel):
    id: Annotated[str, Field(max_length=200)]  # dismissing one hides it until this changes
    level: Literal["info", "warning"] = "info"
    text: Text


class Recent(BaseModel):
    at: Annotated[int, Field(ge=0)]  # seconds since 1970
    text: Text


class Summary(BaseModel):
    stats: Annotated[list[Stat], Field(max_length=8)] = []
    notices: Annotated[list[Notice], Field(max_length=20)] = []
    recent: Annotated[list[Recent], Field(max_length=20)] = []


class Summaries:
    def __init__(self, manager: Manager):
        self.manager = manager
        self._asked: dict[str, tuple[float | None, float]] = {}  # app: which run of it was asked, and when
        self._problems: dict[str, str] = {}

    async def run(self) -> None:
        while True:
            try:
                await self.collect()
            except Exception:
                log.exception("Collecting summaries")
            await asyncio.sleep(2)

    async def collect(self) -> None:
        """Asks each app that's up and hasn't been asked for a while. One that's down keeps its last answer."""
        due = []
        for app in self.manager.db.apps():
            runner = self.manager.runner(app["id"])
            run, at = self._asked.get(app["id"], (None, 0))
            if runner.healthy and (run != runner.started_at or time.monotonic() - at > EVERY):
                self._asked[app["id"]] = (runner.started_at, time.monotonic())
                due.append(self._ask(app))
        await asyncio.gather(*due)

    async def _ask(self, app: dict) -> None:
        url = f"http://127.0.0.1:{app['port']}/api/summary"
        headers = {"Authorization": f"Bearer {self.manager.token(app['id'])}"}
        problem = ""
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
                res = await client.get(url, headers=headers)
            if res.status_code == 404:  # a version from before there were summaries
                self.manager.db.update_app(app["id"], {"summary": None})
                return
            res.raise_for_status()
            summary = Summary.model_validate_json(res.content).model_dump()
            self.manager.db.update_app(app["id"], {"summary": {"at": int(time.time()), **summary}})
        except (httpx.HTTPError, ValidationError) as e:
            problem = str(e).splitlines()[0]
        if problem and self._problems.get(app["id"]) != problem:  # once, not every minute
            log.warning("%s has no usable summary: %s", app["id"], problem)
        self._problems[app["id"]] = problem
