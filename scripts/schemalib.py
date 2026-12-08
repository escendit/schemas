"""Shared helpers for the schema repository scripts.

Source layout: public/<domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json,
published 1:1 at BASE_URL + <domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = REPO_ROOT / "public"
BASE_URL = "https://schemas.escendit.com/"
DIALECT = "https://json-schema.org/draft/2020-12/schema"
# Exempt from immutability: trial schemas that may still change in place.
TEMPORARY_DOMAIN = "temporary"

_SEGMENT = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_NUMBER = r"0|[1-9][0-9]*"
EXACT_RE = re.compile(
    rf"^(?P<domain>{_SEGMENT})/(?P<entity>{_SEGMENT})/(?P<event>{_SEGMENT})"
    rf"/v(?P<major>{_NUMBER})\.(?P<minor>{_NUMBER})\.json$"
)
ALIAS_RE = re.compile(rf"^{_SEGMENT}/{_SEGMENT}/{_SEGMENT}/v(?:{_NUMBER})\.json$")


@dataclass(frozen=True, order=True)
class SchemaFile:
    domain: str
    entity: str
    event: str
    major: int
    minor: int

    @property
    def event_path(self):
        return f"{self.domain}/{self.entity}/{self.event}"

    @property
    def rel(self):
        return f"{self.event_path}/v{self.major}.{self.minor}.json"

    @property
    def url(self):
        return BASE_URL + self.rel

    @property
    def alias_rel(self):
        return f"{self.event_path}/v{self.major}.json"

    @property
    def alias_url(self):
        return BASE_URL + self.alias_rel

    @property
    def is_temporary(self):
        return self.domain == TEMPORARY_DOMAIN


def parse(rel):
    """Parse a path relative to public/ (POSIX string), or return None."""
    m = EXACT_RE.match(rel)
    if not m:
        return None
    return SchemaFile(
        m["domain"], m["entity"], m["event"], int(m["major"]), int(m["minor"])
    )


def list_files(root):
    """All files under `root` as sorted POSIX paths relative to it."""
    root = Path(root)
    if not root.is_dir():
        return []
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def schema_files(root):
    """Sorted SchemaFile entries for every file matching the exact layout."""
    return sorted(f for f in map(parse, list_files(root)) if f is not None)


def group_by_event(files):
    """{event_path: {major: [SchemaFile sorted by minor]}}"""
    grouped = {}
    for f in sorted(files):
        grouped.setdefault(f.event_path, {}).setdefault(f.major, []).append(f)
    return grouped


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
