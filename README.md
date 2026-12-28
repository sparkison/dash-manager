<h1><img src="frontend/public/favicon.svg" alt="" width="40" align="top"> dash-manager</h1>

Runs several self-hosted dashboards in one Docker container. It installs them from GitHub, updates them, sets their ports and passwords, and shows them all on one page.

- **Install:** paste a GitHub link. The app's latest release is downloaded, checked and started.
- **Update:** new releases show up as a button. The app's data is backed up first. If the new version doesn't start, the old one and its data are put back.
- **Configure:** port, password (none, shared or its own) and each app's own settings.
- **Keep running:** an app that stops by itself is restarted. Each has its log on the admin page.

## Two ports

| Port | What it's for |
|---|---|
| `7400` | The dashboards: names, whether they're online, and links. Nothing can be changed here. |
| `7401` | Admin: installing, updating, passwords and logs. Always asks for `ADMIN_PASSWORD`. |

**Only ever point a tunnel at `7400`.** The admin port turns away requests that come through Cloudflare, but don't rely on that alone. The links go to the server's address at home, so they don't open from elsewhere. That address and the apps' names are visible to anyone who can open the page; put [Cloudflare Access](https://developers.cloudflare.com/cloudflare-one/) in front to keep it to yourself.

The apps have 7200 to 7399 to themselves. By default:

| App | Port |
|---|---|
| bambu-dashboard | `7200` |
| mooncat-dashboard | `7210` |
| jarvis | `7220` |
| The next one | `7230`, and so on |

If an app's usual port already belongs to another app, it gets the next free one. Any of them can be changed on the admin page.

## Run it

On a Linux server:

```sh
cp .env.example .env   # set ADMIN_PASSWORD
docker compose up -d --build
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

Updating dash-manager itself is still `docker compose up -d --build` (or `pull`). The apps stop while it restarts.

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
| `manager.db` | Which apps are installed, and their settings and passwords |
| `backups/<id>/` | The app's data from before its last three updates |
| `code/`, `cache/` | Downloaded again if needed |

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

2. **A bundle** on each release: a file ending in `-bundle.tar.gz` with `dash-app.json`, `requirements.txt`, `app/` and `static/`. Jarvis's `scripts/bundle.sh` and the `release` job in its workflow make one whenever a version tag is pushed. The version in the bundle has to match the tag.

The app gets `PORT`, `DATA_DIR`, `STATIC_DIR`, `ADMIN_PASSWORD`, `PRIVATE` and `TZ`, and Python 3.12. System programs it runs, such as `curl`, have to be in dash-manager's [Dockerfile](Dockerfile).

**Security:** apps run as the same user, so one could read another's data. That's why only accounts in `ALLOWED_OWNERS` are accepted.

## Development

```sh
cd backend && uv venv --seed --python 3.12 .venv && .venv/bin/pip install -r requirements-dev.txt
ADMIN_PASSWORD=dev DATA_DIR=../data .venv/bin/python -m app.main   # :7400 and :7401

cd frontend && npm install && npm run dev                          # the admin page, on :5173
DASH_API=http://localhost:7400 npm run dev                         # the public page
```

Checks: `ruff check` in the root, `pytest` in `backend`, and `npm run lint` and `npm run build` in `frontend`.

## License

[MIT](LICENSE)
