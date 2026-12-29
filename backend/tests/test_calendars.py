import asyncio
import json
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import calendars, main

SPAN = date(2026, 11, 1), date(2028, 1, 1)


def days(first=0, last=7):
    """The query for the days around today"""
    return {k: (date.today() + timedelta(days=n)).isoformat() for k, n in (("start", first), ("end", last))}


def ics(*events: str, name="Family") -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:test", f"X-WR-CALNAME:{name}"]
    for i, e in enumerate(events):
        lines += ["BEGIN:VEVENT", *([] if "UID:" in e else [f"UID:e{i}"]), *e.split("\n"), "END:VEVENT"]
    return "\r\n".join([*lines, "END:VCALENDAR", ""]).encode()


def titles(*events, **kwargs):
    return [(e["title"], e["start"]) for e in calendars.read(ics(*events, **kwargs), *SPAN)]


def test_times_become_utc_and_days_stay_days():
    [trip, dentist] = calendars.read(ics(
        "SUMMARY:Dentist\nLOCATION:Main St\nDTSTART;TZID=America/Denver:20261229T090000\n"
        "DTEND;TZID=America/Denver:20261229T100000",
        "SUMMARY:Trip\nDTSTART;VALUE=DATE:20261228\nDTEND;VALUE=DATE:20261231"), *SPAN)
    assert (dentist["start"], dentist["end"]) == ("2026-12-29T16:00:00Z", "2026-12-29T17:00:00Z")
    assert dentist["location"] == "Main St" and not dentist["all_day"]
    assert (trip["start"], trip["end"], trip["all_day"]) == ("2026-12-28", "2026-12-31", True)


def test_repeats_keep_their_local_time_and_exceptions():
    found = titles(
        "UID:a\nSUMMARY:Swim\nDTSTART;TZID=America/Denver:20260302T180000\nDURATION:PT1H\nRRULE:FREQ=WEEKLY;UNTIL=20270320T000000Z\n"
        "EXDATE;TZID=America/Denver:20261228T180000",
        "UID:a\nSUMMARY:Swim meet\nRECURRENCE-ID;TZID=America/Denver:20270104T180000\n"
        "DTSTART;TZID=America/Denver:20270105T170000\nDURATION:PT1H")
    found = {start: title for title, start in found}
    assert "2026-12-29T01:00:00Z" not in found and "2027-01-05T01:00:00Z" not in found
    assert found["2027-01-06T00:00:00Z"] == "Swim meet"
    assert found["2027-01-12T01:00:00Z"] == "Swim"
    assert found["2027-03-16T00:00:00Z"] == "Swim"  # still 18:00 there once summer time starts


def test_leaves_out_what_isnt_happening():
    day = "\nDTSTART;VALUE=DATE:20261230"
    guest = "\nATTENDEE;PARTSTAT={}:mailto:jo@example.com"
    assert [t for t, _ in titles(
        "SUMMARY:Off\nSTATUS:CANCELLED" + day, "SUMMARY:No thanks" + day + guest.format("DECLINED"),
        "SUMMARY:Yes" + day + guest.format("ACCEPTED"), "SUMMARY:Old\nDTSTART;VALUE=DATE:20200101",
        "SUMMARY:Secret\nLOCATION:Here\nCLASS:PRIVATE" + day, name="jo@example.com")] == ["Yes", "Busy"]


def test_explains_what_isnt_a_calendar():
    with pytest.raises(calendars.CalendarError, match="web page"):
        calendars.read(b"<html>Sign in</html>", *SPAN)
    for bad in ("nope", "file:///etc/passwd", "https://", "https://a b"):
        with pytest.raises(calendars.CalendarError, match="isn’t a link"):
            calendars.tidy_url(bad)
    assert calendars.tidy_url(" webcal://p1.icloud.com/x ") == "https://p1.icloud.com/x"


@pytest.fixture
def linked(monkeypatch):
    """The admin page, with a made-up calendar server. Its answers can be changed."""
    answers = {}
    day = date.today().strftime("%Y%m%d")

    def one(uid, title):
        return ics(f"UID:{uid}\nSUMMARY:{title}\nLOCATION:Home\nDTSTART;VALUE=DATE:{day}")
    answers["https://cal.example/jo-secret.ics"] = one("shared", "Dinner")
    answers["https://cal.example/sam-secret.ics"] = one("shared", "Dinner")

    def download(url):
        if isinstance(answers[url], Exception):
            raise answers[url]
        return answers[url]
    monkeypatch.setattr(calendars, "download", download)
    admin = TestClient(main.admin, base_url="http://192.168.1.50:7401")
    admin.post("/api/session", json={"password": "letmein"})
    yield admin, answers
    main.db.query("DELETE FROM calendar_events")
    for key in ("calendars", "calendar_state", "calendar_share", "added_events"):
        main.db.query("DELETE FROM settings WHERE key = ?", (key,))


def test_linking_for_two_people(linked):
    admin, answers = linked
    public = TestClient(main.public)
    assert public.get("/api/calendar", params=days()).json() is None

    def add(name, color="blue"):
        return admin.post("/api/calendars", json={"name": name, "color": color,
                                                  "url": f"webcal://cal.example/{name.lower()}-secret.ics"})
    assert add("Jo").status_code == add("Sam", "green").status_code == 200
    assert add("Jo").status_code == 422  # already there

    shown = public.get("/api/calendar", params=days()).json()
    [event] = shown["events"]
    assert event["title"] == "Dinner" and event["calendars"] == [c["id"] for c in shown["calendars"]]
    assert [c["name"] for c in shown["calendars"]] == ["Jo", "Sam"]
    everything = json.dumps([shown, admin.get("/api/manager").json()])
    assert "secret" not in everything and "cal.example" in everything

    # only at home, unless it's changed, and never with the address
    away = {"Cf-Ray": "x"}
    assert public.get("/api/calendar", params=days(), headers=away).json() is None
    admin.put("/api/calendar-share", json={"share": "everywhere"})
    assert public.get("/api/calendar", params=days(), headers=away).json()["events"][0]["location"] == ""
    admin.put("/api/calendar-share", json={"share": "nobody"})
    assert public.get("/api/calendar", params=days()).json() is None
    admin.put("/api/calendar-share", json={"share": "home"})

    # renaming keeps the link and the events
    [jo, sam] = [c["id"] for c in shown["calendars"]]
    assert admin.put(f"/api/calendars/{jo}", json={"name": "Joanna", "color": "pink"}).status_code == 200
    assert admin.delete(f"/api/calendars/{sam}").status_code == 200
    assert admin.put(f"/api/calendars/{sam}", json={"name": "Sam", "color": "red"}).status_code == 404
    shown = public.get("/api/calendar", params=days()).json()
    assert [c["name"] for c in shown["calendars"]] == ["Joanna"] and shown["events"][0]["calendars"] == [jo]


def test_a_failed_refresh_keeps_the_events(linked, caplog):
    admin, answers = linked
    url = "https://cal.example/jo-secret.ics"
    admin.post("/api/calendars", json={"name": "Jo", "color": "blue", "url": url})
    answers[url] = calendars.CalendarError("Couldn’t reach the calendar’s server")
    asyncio.run(main.agenda.refresh())  # just read, so not yet
    assert admin.get("/api/manager").json()["calendars"][0]["error"] is None
    kept = main.db.get_setting("calendar_state")
    for c in kept.values():
        c["tried"] = 0
    main.db.set_setting("calendar_state", kept)
    asyncio.run(main.agenda.refresh())
    [jo] = admin.get("/api/manager").json()["calendars"]
    assert "reach" in jo["error"] and jo["at"]
    assert len(admin.get("/api/calendar", params=days()).json()["events"]) == 1
    assert "secret" not in caplog.text


def test_downloads_follow_redirects_but_only_to_links(monkeypatch):
    def answer(request):
        path = request.url.path
        if path == "/moved":
            return httpx.Response(302, headers={"location": "/there"})
        if path == "/trap":
            return httpx.Response(302, headers={"location": "file:///etc/passwd"})
        return httpx.Response(200, content=b"BEGIN:VCALENDAR") if path == "/there" else httpx.Response(404)
    real = httpx.Client
    monkeypatch.setattr(calendars.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(answer), **k))
    assert calendars.download("https://c.example/moved") == b"BEGIN:VCALENDAR"
    for path in ("trap", "gone"):
        with pytest.raises(calendars.CalendarError):
            calendars.download(f"https://c.example/{path}")


def test_looking_through_the_years(linked):
    admin, answers = linked
    now = date.today().year
    url = "https://cal.example/jo-secret.ics"
    answers[url] = ics(*(f"SUMMARY:Year {y}\nDTSTART;VALUE=DATE:{y}0615" for y in range(now - 5, now + 8)))
    admin.post("/api/calendars", json={"name": "Jo", "color": "blue", "url": url})

    def june(year):
        res = admin.get("/api/calendar", params={"start": f"{year}-06-01", "end": f"{year}-07-01"})
        return [e["title"] for e in res.json()["events"]] if res.status_code == 200 else res.status_code
    shown = admin.get("/api/calendar", params=days()).json()
    assert shown["years"] == [now - 3, now + 5]
    assert [june(y) for y in (now - 3, now, now + 5)] == [[f"Year {y}"] for y in (now - 3, now, now + 5)]
    assert june(now + 50) == 422
    assert admin.get("/api/calendar", params={"start": f"{now}-01-01", "end": f"{now}-12-31"}).status_code == 422
    assert admin.get("/api/calendar").status_code == 422


def test_reading_the_same_calendar_again_is_skipped(linked, monkeypatch):
    admin, answers = linked
    url = "https://cal.example/jo-secret.ics"
    answers[url] = ics("SUMMARY:A\nDTSTAMP:20260101T000000Z\nDTSTART;VALUE=DATE:20261230")
    events, digest = calendars.Calendars._load(url)
    answers[url] = answers[url].replace(b"20260101T000000Z", b"20260202T000000Z")
    assert calendars.Calendars._load(url, digest) == (None, digest)
    answers[url] = answers[url].replace(b"SUMMARY:A", b"SUMMARY:B")
    assert calendars.Calendars._load(url, digest)[0][0]["title"] == "B"


EVENT = {"title": "Recycling", "all_day": False, "start": "2026-03-02T18:00", "end": "2026-03-02T19:00",
         "timezone": "America/Denver", "location": "Curb"}


def test_adding_events(linked):
    admin, _ = linked
    public = TestClient(main.public)

    def starts(first, last, **headers):
        shown = public.get("/api/calendar", params={"start": first, "end": last}, headers=headers).json()
        return shown and [e["start"] for e in shown["events"]]
    assert admin.post("/api/events", json={**EVENT, "repeat": "week", "until": "2026-03-16"}).status_code == 200
    # 18:00 on the clock in both, though summer time starts on the 8th; the last day counts
    assert starts("2026-03-01", "2026-04-30") == [
        "2026-03-03T01:00:00Z", "2026-03-10T00:00:00Z", "2026-03-17T00:00:00Z"]
    shown = public.get("/api/calendar", params={"start": "2026-03-01", "end": "2026-03-05"}).json()
    assert [c["name"] for c in shown["calendars"]] == ["Household"]
    [event] = shown["events"]
    assert event["calendars"] == ["household"] and event["location"] == "Curb"

    # someone's own, for whole days, the last one included
    admin.post("/api/calendars", json={"name": "Jo", "color": "blue", "url": "https://cal.example/jo-secret.ics"})
    [jo] = [c["id"] for c in admin.get("/api/manager").json()["calendars"]]
    trip = {**EVENT, "title": "Trip", "all_day": True, "start": "2026-05-01", "end": "2026-05-03", "calendars": [jo]}
    assert admin.put(f"/api/events/{event['id']}", json=trip).status_code == 200
    shown = public.get("/api/calendar", params={"start": "2026-05-01", "end": "2026-05-10"}).json()
    [event] = shown["events"]
    assert (event["start"], event["end"], event["calendars"]) == ("2026-05-01", "2026-05-04", [jo])
    assert [c["name"] for c in shown["calendars"]] == ["Jo"]

    # away from home it can't be edited, so it comes without an id
    admin.put("/api/calendar-share", json={"share": "everywhere"})
    [away] = public.get("/api/calendar", params={"start": "2026-05-01", "end": "2026-05-10"},
                        headers={"Cf-Ray": "x"}).json()["events"]
    assert away["id"] is None and away["location"] == ""

    # it outlives the calendar it was in
    admin.delete(f"/api/calendars/{jo}")
    assert starts("2026-05-01", "2026-05-10") == ["2026-05-01"]
    assert admin.delete(f"/api/events/{event['id']}").status_code == 200
    assert starts("2026-05-01", "2026-05-10") is None
    assert admin.put(f"/api/events/{event['id']}", json=trip).status_code == 404


@pytest.mark.parametrize("wrong", [
    {"title": " "}, {"start": "soon"}, {"end": "2026-03-01T10:00"}, {"timezone": "Mars/Base"}, {"timezone": "../x"},
    {"repeat": "week", "until": "2026-01-01"}, {"all_day": True}, {"repeat": "hour"},
])
def test_events_have_to_make_sense(linked, wrong):
    assert linked[0].post("/api/events", json={**EVENT, **wrong}).status_code == 422
