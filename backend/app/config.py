import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "./data")).resolve()
STATIC_DIR = Path(os.environ.get("STATIC_DIR", Path(__file__).resolve().parent.parent / "static"))
# The page with the dashboards on it: the only port a tunnel should point at
PORT = int(os.environ.get("PORT", "7400"))
# Installing, updating and passwords: for the home network only
ADMIN_PORT = int(os.environ.get("ADMIN_PORT", "7401"))
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
# Installing an app runs its code, so only these GitHub accounts are accepted
ALLOWED_OWNERS = {o.strip().lower() for o in os.environ.get("ALLOWED_OWNERS", "sparkison").split(",") if o.strip()}
GITHUB_API = os.environ.get("GITHUB_API", "https://api.github.com").rstrip("/")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")  # only for private repositories
UPDATE_CHECK_INTERVAL = max(600, int(os.environ.get("UPDATE_CHECK_INTERVAL", "21600")))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
