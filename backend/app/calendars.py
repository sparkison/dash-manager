"""Events from calendar links, and those added here.

A link is the private iCal address that Google, iCloud, Outlook and most others give out. It can only be read.

Whoever has such a link can read the whole calendar, so it stays here: it isn't sent to a browser or written to a log.
"""
import asyncio
import hashlib
import logging
import re
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events

from .db import Database

log = logging.getLogger("dash-manager")

TIMEOUT, MAX_SIZE, MAX_EVENTS = 20, 20 * 1024 * 1024, 50_000
KEEP, RETRY = 15 * 60, 5 * 60  # seconds
BEFORE, AFTER = 3, 5  # whole years around this one that can be looked through
MAX_CALENDARS, MAX_ADDED = 20, 1000
HOUSEHOLD = {"id": "household", "name": "Household", "color": "teal"}  # for events that are nobody's in particular
REPEATS = {"day": {"freq": "daily"}, "week": {"freq": "weekly"}, "2weeks": {"freq": "weekly", "interval": 2},
           "month": {"freq": "monthly"}, "year": {"freq": "yearly"}}


class CalendarError(Exception):
    """Something to tell the person adding a calendar. Never holds the link."""


def tidy_url(text: str) -> str:
    url = text.strip()
    if url.lower().startswith("webcal://"):  # what iCloud gives; it's the same address
        url = "https://" + url[len("webcal://"):]
    try:
        parts = urlsplit(url)
        fine = parts.scheme in ("http", "https") and parts.hostname
    except ValueError:
        fine = False
    if not fine or any(c.isspace() for c in url):
        raise CalendarError("That isn’t a link. It should start with https:// or webcal://")
    return url


def download(url: str) -> bytes:
    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            for _ in range(5):
                with client.stream("GET", url, headers={"User-Agent": "dash-manager"}) as res:
                    if res.is_redirect:
                        url = tidy_url(urljoin(url, res.headers.get("location", "")))
                        continue
                    if res.status_code in (401, 403, 404, 410):
                        raise CalendarError("The calendar’s server doesn’t know that link. Copy it again: it has to be "
                                            "the secret address, and it changes when it’s reset")
                    if res.status_code != 200:
                        raise CalendarError(f"The calendar’s server answered {res.status_code}")
                    data = bytearray()
                    for chunk in res.iter_bytes():
                        data += chunk
                        if len(data) > MAX_SIZE:
                            raise CalendarError("That calendar is over 20 MB")
                    return bytes(data)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise CalendarError("Couldn’t reach the calendar’s server") from e
    raise CalendarError("That link keeps pointing somewhere else")


def _moment(value: date | datetime) -> str:
    """A day as it is, and a time in UTC, which each browser shows in its own time zone."""
    if not isinstance(value, datetime):
        return value.isoformat()
    # one without a time zone means the local time wherever you are; the server's is the best guess
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _declined(event: icalendar.Event, owner: str) -> bool:
    guests = event.get("ATTENDEE", [])
    for guest in guests if isinstance(guests, list) else [guests]:
        if str(guest).lower().removeprefix("mailto:") == owner:
            return str(guest.params.get("PARTSTAT", "")).upper() == "DECLINED"
    return False


def read(data: bytes, first: date, last: date) -> list[dict]:
    """Every event between those days, with each time of a repeating one on its own."""
    if b"BEGIN:VCALENDAR" not in data[:2000].upper():
        raise CalendarError("That link opens a web page, not a calendar. Use the secret address in iCal format, "
                            "which ends in .ics")
    try:
        calendar = icalendar.Calendar.from_ical(data)
        found = recurring_ical_events.of(calendar, skip_bad_series=True).between(first, last)
    except Exception as e:  # calendars in the wild are broken in every way
        raise CalendarError("Couldn’t read that calendar") from e
    owner = str(calendar.get("X-WR-CALNAME", "")).strip().lower()  # Google names a main calendar after its address
    events = []
    for event in found:
        if str(event.get("STATUS", "")).upper() == "CANCELLED" or ("@" in owner and _declined(event, owner)):
            continue
        try:
            start, end = event.start, event.end
        except Exception:  # noqa: S112 - one odd event shouldn't hide the others
            continue
        hidden = str(event.get("CLASS", "")).upper() in ("PRIVATE", "CONFIDENTIAL")
        events.append({
            "uid": str(event.get("UID", "")) or uuid.uuid4().hex,
            "title": "Busy" if hidden else str(event.get("SUMMARY", "")).strip()[:300] or "No title",
            "location": "" if hidden else str(event.get("LOCATION", "")).strip()[:300],
            "start": _moment(start), "end": _moment(end), "all_day": not isinstance(start, datetime),
        })
    return sorted(events, key=lambda e: e["start"])[-MAX_EVENTS:]


def years() -> tuple[int, int]:
    now = datetime.now().astimezone().year
    return now - BEFORE, now + AFTER


def written(event: dict) -> icalendar.Event:
    """An event added here, in the same form as those from elsewhere, so repeats and time zones work the same."""
    result = icalendar.Event()
    zone = ZoneInfo(event["timezone"])
    if event["all_day"]:
        start, end = date.fromisoformat(event["start"]), date.fromisoformat(event["end"]) + timedelta(days=1)
    else:
        start, end = (datetime.fromisoformat(event[k]).replace(tzinfo=zone) for k in ("start", "end"))
    for key, value in (("uid", event["id"]), ("summary", event["title"]), ("location", event["location"]),
                       ("dtstart", start), ("dtend", end)):
        result.add(key, value)
    if event["repeat"] != "never":
        rule = dict(REPEATS[event["repeat"]])
        if event["until"]:
            until = date.fromisoformat(event["until"])
            rule["until"] = until if event["all_day"] else datetime.combine(until, clock.max, zone).astimezone(UTC)
        result.add("rrule", rule)
    return result


class Calendars:
    """Keeps the events fresh in the background, so opening the page never waits for them."""

    def __init__(self, db: Database):
        self.db = db

    # what's linked, with the links, and apart from it how reading them went
    def linked(self) -> list[dict]:
        return self.db.get_setting("calendars", [])

    def _kept(self) -> dict:
        return self.db.get_setting("calendar_state", {})

    def _keep(self, calendar_id: str, events: list[dict] | None = None, **fields) -> None:
        ids = {c["id"] for c in self.linked()}
        kept = {k: v for k, v in self._kept().items() if k in ids}
        if calendar_id in ids:  # it can be removed while waiting for its server
            kept[calendar_id] = {"at": None, "error": None, "digest": None, **kept.get(calendar_id, {}), **fields}
            if events is not None:
                self.db.replace_events(calendar_id, events)
        else:
            self.db.replace_events(calendar_id, [])
        self.db.set_setting("calendar_state", kept)

    def share(self) -> str:
        return self.db.get_setting("calendar_share", "home")

    def details(self) -> list[dict]:
        """For the admin page. The host says which link it is without giving it away."""
        kept = self._kept()
        return [{
            "id": c["id"], "name": c["name"], "color": c["color"], "host": urlsplit(c["url"]).hostname,
            "at": kept.get(c["id"], {}).get("at"), "error": kept.get(c["id"], {}).get("error"),
        } for c in self.linked()]

    def shown(self, away: bool, first: date, last: date) -> dict | None:
        """For the dashboards page. An event in several calendars, like a shared appointment, is there once."""
        linked, added = self.linked(), self.added()
        if not (linked or added) or self.share() == "nobody" or (away and self.share() != "everywhere"):
            return None
        # a day more on both sides: the visitor's day can begin earlier or later than it does in UTC
        first, last = first - timedelta(days=1), last + timedelta(days=1)
        events: dict = {}
        order = {c["id"]: i for i, c in enumerate(linked)}
        rows = self.db.query("SELECT * FROM calendar_events WHERE start < ? AND end >= ?",
                             (last.isoformat(), first.isoformat()))
        for e in sorted((r for r in rows if r["calendar_id"] in order), key=lambda r: order[r["calendar_id"]]):
            same = events.setdefault((e["uid"], e["start"]), {
                "id": None, **{k: e[k] for k in ("title", "location", "start", "end")},
                "all_day": bool(e["all_day"]), "calendars": [],
            })
            if e["calendar_id"] not in same["calendars"]:
                same["calendars"].append(e["calendar_id"])
        result = [*events.values(), *self._added_between(added, order, first, last)]
        if away:
            result = [{**e, "id": None, "location": ""} for e in result]
        people = [{k: c[k] for k in ("id", "name", "color")} for c in linked]
        if any(not order.keys() & set(e["calendars"]) for e in added):
            people.append(HOUSEHOLD)
        return {"calendars": people, "years": years(),
                "events": sorted(result, key=lambda e: (e["start"], e["title"]))}

    # --- events added here ---------------------------------------------------------
    def added(self) -> list[dict]:
        return self.db.get_setting("added_events", [])

    @staticmethod
    def _added_between(added: list[dict], known: dict, first: date, last: date) -> list[dict]:
        if not added:
            return []
        calendar = icalendar.Calendar()
        for e in added:
            calendar.add_component(written(e))
        whose = {e["id"]: [c for c in e["calendars"] if c in known] or [HOUSEHOLD["id"]] for e in added}
        return [{"id": e["uid"], **{k: e[k] for k in ("title", "location", "start", "end", "all_day")},
                 "calendars": whose[e["uid"]]} for e in read(calendar.to_ical(), first, last)]

    def save_event(self, event_id: str | None, fields: dict) -> bool:
        added = self.added()
        if event_id:
            if not any(e["id"] == event_id for e in added):
                return False
            added = [{"id": event_id, **fields} if e["id"] == event_id else e for e in added]
        elif len(added) >= MAX_ADDED:
            raise CalendarError(f"{MAX_ADDED} events is the most that can be added here")
        else:
            added = [*added, {"id": uuid.uuid4().hex[:12], **fields}]
        self.db.set_setting("added_events", added)
        return True

    def remove_event(self, event_id: str) -> None:
        self.db.set_setting("added_events", [e for e in self.added() if e["id"] != event_id])

    # --- links ---------------------------------------------------------------------
    async def add(self, name: str, color: str, url: str) -> None:
        if len(self.linked()) >= MAX_CALENDARS:
            raise CalendarError(f"{MAX_CALENDARS} calendars is the most there can be")
        url = tidy_url(url)
        events, digest = await asyncio.to_thread(self._load, url)
        if any(c["url"] == url for c in self.linked()):
            raise CalendarError("That calendar is already linked")
        new = {"id": uuid.uuid4().hex[:12], "name": name, "color": color, "url": url}
        self.db.set_setting("calendars", [*self.linked(), new])
        self._keep(new["id"], events, at=time.time(), tried=time.time(), digest=digest)

    async def change(self, calendar_id: str, name: str, color: str, url: str | None) -> bool:
        fields = {"name": name, "color": color}
        events = digest = None
        if url:
            fields["url"] = tidy_url(url)
            events, digest = await asyncio.to_thread(self._load, fields["url"])
        linked = self.linked()
        if not any(c["id"] == calendar_id for c in linked):
            return False
        self.db.set_setting("calendars", [{**c, **fields} if c["id"] == calendar_id else c for c in linked])
        if events is not None:
            self._keep(calendar_id, events, at=time.time(), tried=time.time(), digest=digest, error=None)
        return True

    def remove(self, calendar_id: str) -> None:
        self.db.set_setting("calendars", [c for c in self.linked() if c["id"] != calendar_id])
        self._keep(calendar_id)

    @staticmethod
    def _load(url: str, known: str | None = None) -> tuple[list[dict] | None, str]:
        """The events, or None when nothing changed since `known`, which saves working out every repeat again."""
        data = download(url)
        first, last = years()
        # Google stamps every event with the time of the download
        digest = hashlib.sha256(f"{first}\n".encode() + re.sub(rb"(?m)^DTSTAMP[^\n]*\n", b"", data)).hexdigest()
        if digest == known:
            return None, digest
        return read(data, date(first, 1, 1), date(last + 1, 1, 1)), digest

    async def run(self) -> None:
        while True:
            await self.refresh()
            await asyncio.sleep(60)

    async def refresh(self) -> None:
        for c in self.linked():
            kept = self._kept().get(c["id"], {})
            if time.time() - kept.get("tried", 0) < (RETRY if kept.get("error") else KEEP):
                continue
            try:
                events, digest = await asyncio.to_thread(self._load, c["url"], kept.get("digest"))
                fields = {"at": time.time(), "error": None, "digest": digest}
            except CalendarError as e:
                events = None
                log.warning("Couldn’t refresh the calendar “%s”: %s", c["name"], e)
                fields = {"error": str(e)}  # the events from last time stay
            if any(x["id"] == c["id"] and x["url"] == c["url"] for x in self.linked()):
                self._keep(c["id"], events, tried=time.time(), **fields)
