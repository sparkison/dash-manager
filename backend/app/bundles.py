"""App bundles: a .tar.gz with an app's backend, its built frontend and dash-app.json, made by its scripts/bundle.sh.

    dash-app.json      what the app is and how to run it, see Manifest
    requirements.txt   installed into a virtual environment of its own
    app/               the backend
    static/            the built frontend
"""
import json
import re
import shutil
import tarfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

MANIFEST = "dash-app.json"
MAX_BUNDLE = 200 * 1024 * 1024
MAX_UNPACKED = 1024 * 1024 * 1024
# Set by dash-manager, or able to change how the app's Python runs
RESERVED = re.compile(
    r"PORT|DATA_DIR|STATIC_DIR|ADMIN_PASSWORD|PRIVATE|SUMMARY_TOKEN|PATH|HOME|(PYTHON|LD_|DYLD_|UV_).*")


class BundleError(Exception):
    pass


class Setting(BaseModel):
    """One of the app's environment variables, shown as a field."""
    key: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,60}$")]
    label: Annotated[str, Field(min_length=1, max_length=80)]
    type: Literal["text", "password", "number", "boolean"] = "text"
    default: Annotated[str, Field(max_length=2000)] = ""
    help: Annotated[str, Field(max_length=300)] = ""

    @model_validator(mode="after")
    def not_reserved(self):
        if RESERVED.fullmatch(self.key):
            raise ValueError(f"{self.key} is set by dash-manager")
        return self


class Manifest(BaseModel):
    schema_version: Literal[1] = Field(alias="schema")
    id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,40}$")]
    name: Annotated[str, Field(min_length=1, max_length=60)]
    description: Annotated[str, Field(max_length=200)] = ""
    version: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,60}$")]
    icon: str = "static/favicon.svg"
    port: Annotated[int, Field(ge=1024, le=65535)]
    # run from the bundle's folder; the first word is a program from its virtual environment
    command: Annotated[list[str], Field(min_length=1)] = [
        "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "{port}", "--proxy-headers",  # noqa: S104
    ]
    health: Annotated[str, Field(pattern=r"^/")] = "/api/health"
    private: bool = False  # whether it knows PRIVATE, which locks viewing too
    relative: bool = False  # whether its page works under a path, like /jarvis/, and not only at the top of an address
    settings: list[Setting] = []
    backup_exclude: list[str] = []  # names in the data folder too big to copy before each update


def read_manifest(folder: Path) -> dict:
    try:
        manifest = Manifest.model_validate_json((folder / MANIFEST).read_text())
    except (OSError, UnicodeDecodeError) as e:
        raise BundleError(f"That isn’t an app bundle: it has no {MANIFEST}") from e
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise BundleError(f"{MANIFEST} isn’t valid: {where}: {first['msg']}") from e
    for needed in ("requirements.txt", manifest.icon):
        file = (folder / needed).resolve()
        if folder.resolve() not in file.parents or not file.is_file():
            raise BundleError(f"The bundle has no {needed}")
    if "/" in manifest.command[0]:
        raise BundleError(f"{MANIFEST} isn’t valid: command must start with a program’s name")
    return json.loads(manifest.model_dump_json(by_alias=True))


def unpack(archive: Path, folder: Path) -> dict:
    """Unpacks into a new folder and returns the manifest. Leaves nothing behind if it's no good."""
    folder.mkdir(parents=True)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            size = 0
            for member in tar:
                size += member.size
                if size > MAX_UNPACKED:
                    raise BundleError("The bundle is too big")
                tar.extract(member, folder, filter="data")  # refuses paths outside the folder
        return read_manifest(folder)
    except BundleError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except (tarfile.TarError, OSError, EOFError) as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise BundleError(f"The bundle couldn’t be unpacked: {e}") from e
