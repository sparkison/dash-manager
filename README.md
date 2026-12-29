<h1><img src="frontend/public/favicon.svg" alt="" width="40" align="top"> dash-manager</h1>

Runs several self-hosted dashboards in one Docker container. It installs them from GitHub, updates them, sets their ports and passwords, and shows them all on one page.

- **Install:** paste a GitHub link. The app's latest release is downloaded, checked and started.
- **Update:** new releases show up as a button. The app's data is backed up first. If the new version doesn't start, the old one and its data are put back.
- **Configure:** port, password (none, shared or its own) and each app's own settings.
- **Arrange:** drag the apps on the admin page into the order you want them on the dashboards page. You can give the page your own name there too.
- **At a glance:** a few numbers from each app, what needs attention, what happened lately, and the weather. An app that's down shows its last numbers and when they're from.
- **Calendar** (optional)**:** everyone's events together, by week or month, from Google Calendar, iCloud, Outlook or any other calendar with an iCal link. You can add events of your own too.
- **Keep running:** an app that stops by itself is restarted. Each has its log on the admin page.

## Screenshots

The numbers are made up.

![The dashboards page: weather, a card for each app, what needs attention and what happened lately](docs/screenshots/dashboards.webp)

| Light theme | Admin |
| --- | --- |
| ![The dashboards page in the light theme](docs/screenshots/dashboards-light.webp) | ![The admin page: apps, an update that's ready, and settings](docs/screenshots/admin.webp) |

## Two ports

| Port | What it's for |
|---|---|
| `7400` | The dashboards, with their numbers and notices, the weather and the calendar. The apps open here too, under their own paths. |
| `7401` | Admin: installing, updating, passwords and logs. Always asks for `ADMIN_PASSWORD`. |

**Only ever point a tunnel at `7400`.** The admin port turns away requests that come through Cloudflare, but don't rely on that alone, and the apps' own ports don't check anything. Through a tunnel, `7400` shows the apps' names and whether they're up, and nothing opens until you've [set up a login](#opening-the-apps-away-from-home).

Each app opens at `http://<your-server>:7400/<name>/`, such as `/jarvis/`. Its own port works too, at home. The apps have 7200 to 7399 to themselves. By default:

| App | Port |
|---|---|
| [bambu-dashboard](https://github.com/sparkison/bambu-dashboard) | `7200` |
| [mooncat-dashboard](https://github.com/sparkison/mooncat-dashboard) | `7210` |
| [jarvis](https://github.com/sparkison/jarvis) | `7220` |
| The next one | `7230`, and so on |

If an app's usual port already belongs to another app, it gets the next free one. Any of them can be changed on the admin page.

### Who sees the numbers

Each app has a setting for this on the admin page:

- **Only at home** (the default): visitors through Cloudflare see the app's name and whether it's online, not its numbers or notices.
- **Everywhere:** through the tunnel too. Choose this once Cloudflare Access is in front, unless everyone may see them.
- **Hidden**

Being away is recognised by the headers Cloudflare adds. Another kind of tunnel or proxy doesn't add them, so there everyone counts as being at home. The weather is shown to everyone, but the town's name only at home.

## Arranging the cards

On the admin page, drag the apps and services into the order you want, and choose how wide each card is: normal (three in a row), half a row, two thirds or a full row. Each row is then stretched to fill the page, so there's never a gap. On a tablet there are at most two in a row, and on a phone one.

## Services that run elsewhere

Things you already run, such as Mealie, can have a card between the apps. **Link a service** on the admin page:

| Kind | What its card shows | Key |
|---|---|---|
| **Mealie** | Today's meals, how much is left to buy, recipes, and new recipes under "Lately" | An API token, from your profile in Mealie |
| **Audiobookshelf** | Who's listening, time listened in the past 7 days, books and podcasts, and what was played lately | An API key that acts for an admin account |
| **Just a link** | Whether it's online | None |

- **Two addresses:** the one its card opens, and if you like another one that dash-manager reads. With a public address for the first and a home address for the second, the numbers don't depend on the internet.
- **Away from home** a card opens only once there's [a login](#opening-the-apps-away-from-home), and only with a public address. The service's own login still applies. Its numbers follow the same choice as [an app's](#who-sees-the-numbers).
- **The key** is kept in dash-manager's database, and isn't sent to a browser or written to the log. Services are only read, every minute.
- **The logo** is the one the service gives browsers. To use your own, upload a picture in its **Settings**, or in an app's.
- **The color** its card glows in starts as the service's own. Change it in its **Settings**, or in an app's, where it otherwise comes from the logo.
- **Another kind** is one function in [`services.py`](backend/app/services.py) that turns the service's answers into the same summary the apps give.

## Calendar

Link a calendar on the admin page, and it shows up on the dashboards page. Give each person's its own name and color. An appointment that's in several of them is shown once, with everyone's name.

| From | Where to find the link |
|---|---|
| Google Calendar | On a computer: Settings, the calendar's name on the left under **Settings for my calendars**, **Integrate calendar**, then **Secret address in iCal format** |
| iCloud | Share the calendar as a **Public Calendar** and copy its link |
| Outlook.com | Settings, Calendar, Shared calendars, **Publish a calendar**, then the ICS link |

- **Events of your own:** **Add event** on the dashboards page opens the form on the admin page, so it needs the admin password. They can repeat, and be someone's or the whole household's. They're kept in dash-manager only, and aren't added to Google or any other calendar.
- **Looking around:** the arrows and the month and year menus go from 3 years back to 5 years ahead.
- **The link is a key:** whoever has it can read that calendar. It's kept in dash-manager's database, and isn't sent to a browser or written to the log. If it ever gets out, reset it in the calendar's own settings and paste the new one.
- **Who sees it:** only at home, unless you choose **Everywhere** or **Off** on the admin page. Everywhere leaves out locations.
- **In each browser** someone's calendar can be left out, or the whole thing hidden.
- **New events take a while:** links are read every 15 minutes, but Google can take hours to put a change in them.
- **Left out:** Google Tasks, which aren't in the link, and invitations you declined, where that can be told. Events marked private only say "Busy".

## Run it

On a Linux server:

```sh
cp .env.example .env   # set ADMIN_PASSWORD
docker compose up -d
```

Open `http://<your-server>:7401`, log in, and add an app.

Docker Desktop on a Mac handles `network_mode: host` differently. There, replace it with `ports:` for 7400, 7401 and each app's port. Bambu printers then aren't found automatically, so enter their IP addresses by hand.

| Variable | Default | |
|---|---|---|
| `ADMIN_PASSWORD` | *(required)* | Password for the admin port |
| `PORT` | `7400` | The page with the dashboards |
| `ADMIN_PORT` | `7401` | The admin page |
| `ALLOWED_OWNERS` | `sparkison` | GitHub accounts apps may be installed from, separated by commas |
| `TZ` | UTC | Time zone, passed on to the apps |
| `UPDATE_CHECK_INTERVAL` | `21600` | Seconds between checks for new releases |
| `GITHUB_TOKEN` | *(none)* | Only for apps in private repositories |

To update dash-manager itself, run `docker compose pull && docker compose up -d`. The apps stop while it restarts.

### Through a Cloudflare tunnel

Add this under `services` in `docker-compose.yml`, with `CF_TOKEN` in `.env`:

```yaml
  cloudflared:
    image: cloudflare/cloudflared:latest
    command: tunnel --no-autoupdate run
    environment:
      TUNNEL_TOKEN: ${CF_TOKEN}
    network_mode: host
    restart: unless-stopped
```

In Cloudflare, point the hostname at `http://localhost:7400`. The container's name doesn't work there, because dash-manager uses the server's own network. Never add a hostname for `7401`.

### Opening the apps away from home

Every app opens under the dashboards' own address, such as `https://home.example.com/jarvis/`, so the tunnel needs no more hostnames. dash-manager only allows that for people who logged in with [Cloudflare Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/), and checks that login itself on every request:

1. Give every app a password for making changes, in its settings on the admin page. Without one, it only opens at home.
2. In Cloudflare's Zero Trust, add **One-time PIN** as an identity provider, if it isn't there.
3. Create a self-hosted Access application for the dashboards' hostname, with an **Allow** policy for the email addresses that may come in.
4. Copy that application's **Application Audience (AUD) Tag**, and enter it with your team name on the admin page, under **Away from home**.
5. Open the address in a private window. It has to show Cloudflare's login.

From then on, anything that comes through the tunnel without that login is refused, the dashboards page included. After that it's safe to share the apps' numbers and the calendar **Everywhere**.

## Moving an app here

1. Stop the app's own container, so its port is free and its database is complete.
2. Copy its data folder: `cp -R jarvis/data dash-manager/data/apps/jarvis`. The last part is the app's `id`.
3. Install it on the admin page. It starts with that data.
4. Set its password again, since that used to be in its `docker-compose.yml`.

Keep the old folder until you've seen everything is there.

## What's in `data`

| | |
|---|---|
| `apps/<id>/` | Each app's own data. **Back this up**, along with `manager.db`. Uninstalling an app leaves it. |
| `manager.db` | Which apps are installed, and their settings and passwords. The services' keys and the calendar links too. |
| `icons/` | Logos you uploaded |
| `backups/<id>/` | The app's data from before its last three updates |
| `code/`, `cache/`, `service-icons/` | Downloaded again if needed |

## Making an app installable

Start from [dashboard-template](https://github.com/sparkison/dashboard-template), or add this to an existing app:

1. **`dash-app.json`** in the root:

   ```json
   {
     "schema": 1,
     "id": "jarvis",
     "name": "Jarvis",
     "description": "What the household costs to run",
     "version": "dev",
     "port": 7220,
     "private": true,
     "settings": [{ "key": "SHEET_URL", "label": "Google Sheet link", "type": "text", "help": "" }]
   }
   ```

   | Field | |
   |---|---|
   | `private` | Whether the app knows `PRIVATE`, which locks viewing as well as editing |
   | `settings` | Its other environment variables, shown as fields. One left empty isn't set at all. `type` is `text`, `password`, `number` or `boolean`. |
   | `command` | How to start it, if that isn't uvicorn with `app.main:app`. `{port}` is filled in. |
   | `health` | Address that answers when it's up. Default `/api/health`. |
   | `backup_exclude` | Names in its data folder too big to copy before each update |

   Set `"relative": true` when the page works under a path, like `/jarvis/`. That takes relative links everywhere: `base: "./"` in its Vite config, and `api/…` instead of `/api/…`. Without it, the app only opens at home, on its own port.

2. **A bundle** on each release: a file ending in `-bundle.tar.gz` with `dash-app.json`, `requirements.txt`, `app/` and `static/`. Jarvis's `scripts/bundle.sh` and the `release` job in its workflow make one whenever a version tag is pushed. The version in the bundle has to match the tag.

3. **`/api/summary`** (optional), for the dashboards page. Every list can be left out:

   ```json
   {
     "stats": [{ "label": "November", "value": "$412", "hidden": true }],
     "notices": [{ "id": "3-missing", "level": "info", "text": "Water: November isn’t entered yet" }],
     "recent": [{ "at": 1798480000, "text": "Gas for November: $61" }]
   }
   ```

   It's asked for once a minute, with `Authorization: Bearer <SUMMARY_TOKEN>`, so a private app can let only dash-manager in. `level` is `info` or `warning`, and `at` is in seconds since 1970. Someone can dismiss a notice, which hides it in their browser until its `id` changes.

The app gets `PORT`, `DATA_DIR`, `STATIC_DIR`, `ADMIN_PASSWORD`, `PRIVATE`, `SUMMARY_TOKEN` and `TZ`, and Python 3.12. System programs it runs, such as `curl`, have to be in dash-manager's [Dockerfile](Dockerfile).

**Security:** apps run as the same user, so one could read another's data. That's why only accounts in `ALLOWED_OWNERS` are accepted.

## Development

```sh
cd backend && uv venv --seed --python 3.12 .venv && .venv/bin/pip install -r requirements-dev.txt
ADMIN_PASSWORD=dev DATA_DIR=../data .venv/bin/python -m app.main   # :7400 and :7401

cd frontend && npm install && npm run dev                          # the admin page, on :7411
npm run dev:public                                                 # the public page, on :7410
```

To see the weather panel in other weather, add `?weather=cycle` to the public page's address, which goes through all of it. For just one, use `?weather=snow`: `clear`, `partly`, `overcast`, `fog`, `drizzle`, `rain`, `snow` or `storm`, with `-night` for after dark, or a WMO code such as `75` for heavy snow. This only works in development.

To install apps straight from their project folders, with the data they already have there:

```sh
scripts/dev_install.py ../jarvis ../mooncat-dashboard ../bambu-dashboard
```

Run it again after changing one. It links the project's `data` folder instead of copying it, so don't run the app by itself at the same time. To disconnect one, uninstall it on the admin page and remove the link `data/apps/<id>`, without a slash at the end.

Checks: `ruff check` in the root, `pytest` in `backend`, and `npm run lint` and `npm run build` in `frontend`.

### Releases

Every push to `main` is tested, checked for known vulnerabilities, and published as the `latest` Docker image. The version in the footer comes from the last version tag:

```sh
git tag v1.2.3 && git push origin v1.2.3
```

## License

[MIT](LICENSE) © 2026 [sparkison](https://github.com/sparkison). The weather comes from [Open-Meteo](https://open-meteo.com/) and its icons are [Meteocons](https://github.com/basmilius/weather-icons) by Bas Milius (MIT).
