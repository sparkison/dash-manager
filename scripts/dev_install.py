#!/usr/bin/env python3
"""Installs apps from their project folders into a dash-manager running on this computer, using the projects' own data.

    ADMIN_PASSWORD=... scripts/dev_install.py ../jarvis ../mooncat-dashboard

Run it again after changing an app. An app's data folder is linked, not copied, so changes made in dash-manager are
made to the project's data. Don't run the app by itself at the same time.
"""
import argparse
import getpass
import http.cookiejar
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
browser = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                      urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def ask(url: str, body: bytes | None = None, kind: str = "application/json") -> dict:
    try:
        with browser.open(urllib.request.Request(url, body, {"Content-Type": kind}), timeout=60) as res:  # noqa: S310
            return json.load(res)
    except urllib.error.HTTPError as e:
        try:
            sys.exit(f"dash-manager said: {json.load(e)['detail']}")
        except (ValueError, KeyError):
            sys.exit(f"dash-manager answered {e.code}")
    except urllib.error.URLError:
        sys.exit(f"Nothing answers at {url}. Start dash-manager first.")


def link_data(project: Path, app_id: str, data_dir: Path) -> None:
    source, target = project / "data", data_dir / "apps" / app_id
    if target.is_symlink() and target.resolve() == source.resolve():
        print(f"  Using {source}")
    elif target.exists() or target.is_symlink():
        print(f"  Keeping the data already in {target}")
    elif not source.is_dir():
        print("  The project has no data folder, so it starts empty")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(source.resolve())
        print(f"  Linked {source}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("projects", nargs="+", type=Path)
    parser.add_argument("--url", default="http://localhost:7401", help="the admin page")
    parser.add_argument("--data", type=Path, default=HERE / "data", help="dash-manager's DATA_DIR")
    parser.add_argument("--no-build", action="store_true", help="use the frontend as it was last built")
    args = parser.parse_args()
    projects = [p.resolve() for p in args.projects]
    for project in projects:
        if not (project / "dash-app.json").is_file():
            sys.exit(f"{project} has no dash-app.json")
    if not (args.data / "manager.db").is_file():
        sys.exit(f"{args.data} isn't dash-manager's data folder. Start it first, or give the right one with --data.")
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("dash-manager password: ")
    ask(f"{args.url}/api/session", json.dumps({"password": password}).encode())

    for project in projects:
        app_id = json.loads((project / "dash-app.json").read_text())["id"]
        print(app_id)
        if not args.no_build:
            npm = shutil.which("npm") or sys.exit("npm isn't installed")
            built = subprocess.run([npm, "run", "build"], cwd=project / "frontend", capture_output=True,  # noqa: S603
                                   text=True)
            if built.returncode:
                sys.exit(f"  The frontend didn't build:\n{built.stdout}{built.stderr}")
        subprocess.run([project / "scripts/bundle.sh"], check=True, stdout=subprocess.DEVNULL)  # noqa: S603
        link_data(project, app_id, args.data.resolve())
        ask(f"{args.url}/api/apps/file", (project / f"{app_id}-bundle.tar.gz").read_bytes(), "application/gzip")
        while (state := ask(f"{args.url}/api/manager"))["job"]["running"]:
            time.sleep(0.5)
        if state["job"]["error"]:
            sys.exit(f"  {state['job']['error']}")
        app = next(a for a in state["apps"] if a["id"] == app_id)
        print(f"  Running at http://localhost:{app['port']}")


if __name__ == "__main__":
    main()
