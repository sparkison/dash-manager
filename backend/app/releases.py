"""Finds and downloads app bundles on GitHub: the .tar.gz named *-bundle.tar.gz on a repository's latest release."""
import hashlib
import re
from pathlib import Path

import httpx

from . import config
from .bundles import MAX_BUNDLE

SUFFIX = "-bundle.tar.gz"
TIMEOUT = 20


class ReleaseError(Exception):
    pass


def parse_repo(text: str) -> str:
    """owner/name from that or a GitHub link, if the owner is one we install from."""
    m = re.fullmatch(r"(?:https?://github\.com/)?([\w-]+)/([\w.-]+?)(?:\.git)?/?", text.strip())
    if not m or m[2] in (".", ".."):
        raise ReleaseError("Enter a GitHub link such as https://github.com/owner/app")
    if m[1].lower() not in config.ALLOWED_OWNERS:
        raise ReleaseError(f"Apps can only be installed from: {', '.join(sorted(config.ALLOWED_OWNERS))}. "
                           "Add others with ALLOWED_OWNERS.")
    return f"{m[1]}/{m[2]}"


def headers(accept: str) -> dict:
    token = {"Authorization": f"Bearer {config.GITHUB_TOKEN}"} if config.GITHUB_TOKEN else {}
    return {"Accept": accept, "User-Agent": "dash-manager", **token}


def latest(repo: str) -> dict:
    try:
        res = httpx.get(f"{config.GITHUB_API}/repos/{repo}/releases/latest", timeout=TIMEOUT, follow_redirects=True,
                        headers=headers("application/vnd.github+json"))
        if res.status_code == 404:
            raise ReleaseError(f"{repo} has no release yet. Push a version tag to make one.")
        if res.status_code in (403, 429):
            raise ReleaseError("GitHub is limiting requests. Try again in an hour.")
        res.raise_for_status()
        release = res.json()
    except (httpx.HTTPError, ValueError) as e:
        raise ReleaseError("Couldn’t reach GitHub. Try again in a minute.") from e
    asset = next((a for a in release["assets"] if a["name"].endswith(SUFFIX)), None)
    if not asset:
        raise ReleaseError(f"{repo} {release['tag_name']} has no app bundle (a file ending in {SUFFIX})")
    return {"version": release["tag_name"], "published_at": release.get("published_at"),
            "page": release.get("html_url"), "asset": asset["url"], "digest": asset.get("digest")}


def download(release: dict, to: Path) -> None:
    sha = hashlib.sha256()
    size = 0
    try:
        # httpx drops the token when GitHub redirects to its file storage
        with httpx.stream("GET", release["asset"], timeout=TIMEOUT, follow_redirects=True,
                          headers=headers("application/octet-stream")) as res, to.open("wb") as f:
            res.raise_for_status()
            for chunk in res.iter_bytes():
                size += len(chunk)
                if size > MAX_BUNDLE:
                    raise ReleaseError("The bundle is too big")
                sha.update(chunk)
                f.write(chunk)
    except httpx.HTTPError as e:
        raise ReleaseError("The download failed. Try again in a minute.") from e
    if release["digest"] and release["digest"] != f"sha256:{sha.hexdigest()}":
        raise ReleaseError("The download doesn’t match GitHub’s checksum, so it wasn’t installed")
