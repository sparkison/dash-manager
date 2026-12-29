"""Logos someone uploaded, for an app or a service. They go before the one it brings itself."""
from pathlib import Path

MAX_SIZE = 1024 * 1024
TYPES = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp", "jpg": "image/jpeg"}


class IconError(Exception):
    """Something to tell the person uploading it."""


def ending(data: bytes) -> str:
    """What it really is, whatever it was called."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<") and b"<svg" in data[:4000].lower():
        return "svg"
    raise IconError("That isn’t a picture this can use. Try a PNG, JPEG, WebP or SVG")


class Icons:
    """`item_id` is always that of something there is, so never a path of someone's making."""

    def __init__(self, folder: Path):
        self.folder = folder

    def find(self, item_id: str) -> tuple[Path, str] | None:
        for end, media_type in TYPES.items():
            file = self.folder / f"{item_id}.{end}"
            if file.is_file():
                return file, media_type
        return None

    def save(self, item_id: str, data: bytes) -> None:
        end = ending(data)
        self.folder.mkdir(parents=True, exist_ok=True)
        new = self.folder / f".{item_id}.new"
        new.write_bytes(data)
        self.remove(item_id)
        new.rename(self.folder / f"{item_id}.{end}")

    def remove(self, item_id: str) -> None:
        for end in TYPES:
            (self.folder / f"{item_id}.{end}").unlink(missing_ok=True)
