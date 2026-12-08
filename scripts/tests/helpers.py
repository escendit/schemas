"""Shared fixtures for script tests."""

import json
import sys
import tempfile
from pathlib import Path

# Make the scripts under test importable (scripts/ is not a package).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE_URL = "https://schemas.escendit.com/"
DIALECT = "https://json-schema.org/draft/2020-12/schema"


def schema(rel, **extra):
    """A minimal valid schema document whose $id matches `rel`."""
    doc = {
        "$schema": DIALECT,
        "$id": BASE_URL + rel,
        "title": "Test",
        "description": "Test schema",
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
    }
    doc.update(extra)
    return doc


class TreeMixin:
    """Gives each test a temporary `public/` root and a `write` helper."""

    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.workdir = Path(self._tmp.name)
        self.root = self.workdir / "public"
        self.root.mkdir()

    def write(self, rel, doc=None, raw=None):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if raw is not None:
            path.write_text(raw)
        else:
            path.write_text(json.dumps(doc if doc is not None else schema(rel), indent=2) + "\n")
        return path
