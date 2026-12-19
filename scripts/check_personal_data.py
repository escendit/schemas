#!/usr/bin/env python3
"""Check 2b: properties whose name suggests personal data must be marked.

Event `data` never holds personal data in plain text. A property about a person
carries `x-personal-data` ("reference" or "encrypted"); the lint rule
lint/personal_data_marker.json checks the value and the shape. This script
catches the other half: a property whose name suggests personal data (email,
phone, name, address, ...) but that has no marker at all.

The names live in scripts/personal-data-names.txt, one term per line:

    email     matches a property named exactly `email`
    *email    also matches any name ending in it, such as `customerEmail`

Names and terms are compared case-insensitively, ignoring everything but
letters and digits, so `first_name`, `firstName` and `FirstName` are the same.

A property that matches but isn't about a person (a product's `displayName`)
goes in scripts/personal-data-allowlist.txt, one entry per line:

    <schema path under public/>#<JSON pointer> -- <reason>

The reason is required. An entry covers one property in one exact version.
An entry that no longer matches a finding (the property is gone, renamed or
now marked) is stale and fails the check, so the list stays accurate.

A name list can't catch everything: reviewers still check every new property.
"""

import re
import sys
from pathlib import Path

import schemalib

NAMES_FILE = Path(__file__).resolve().parent / "personal-data-names.txt"
ALLOWLIST_FILE = Path(__file__).resolve().parent / "personal-data-allowlist.txt"
MARKER = "x-personal-data"
ALLOWLIST_FORMAT = "<schema path>#<JSON pointer> -- <reason>"
_ALLOWLIST_RE = re.compile(r"^(?P<rel>[^#\s]+)#(?P<pointer>/.*?)\s+--(?:\s+(?P<reason>.*?))?\s*$")

# Keywords whose values are maps of name -> subschema.
SCHEMA_MAPS = frozenset({"$defs", "definitions", "patternProperties", "dependentSchemas"})
# Keywords whose values are a single subschema.
SCHEMA_SINGLE = frozenset(
    {
        "items",
        "additionalItems",
        "additionalProperties",
        "unevaluatedItems",
        "unevaluatedProperties",
        "contains",
        "propertyNames",
        "not",
        "if",
        "then",
        "else",
    }
)
# Keywords whose values are arrays of subschemas.
SCHEMA_ARRAYS = frozenset({"allOf", "anyOf", "oneOf", "prefixItems"})


def normalise(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def parse_names(lines):
    """Parse the names file into (kind, term) pairs, kind being exact or suffix."""
    patterns = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("*"):
            patterns.append(("suffix", normalise(line[1:])))
        else:
            patterns.append(("exact", normalise(line)))
    return patterns


def load_names(path):
    with open(path, encoding="utf-8") as fh:
        return parse_names(fh)


def matches(name, patterns):
    """Whether a property name suggests personal data."""
    name = normalise(name)
    for kind, term in patterns:
        if name == term or (kind == "suffix" and name.endswith(term)):
            return True
    return False


def parse_allowlist(lines):
    """Parse allowlist lines into ({"<rel>#<pointer>", ...}, [errors])."""
    entries = set()
    errors = []
    for number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        where = f"scripts/{ALLOWLIST_FILE.name} line {number}"
        m = _ALLOWLIST_RE.match(line)
        if not m:
            errors.append(f"{where}: expected {ALLOWLIST_FORMAT!r}")
            continue
        if not m["reason"]:
            errors.append(f"{where}: every entry needs a reason after ' -- '")
            continue
        if schemalib.parse(m["rel"]) is None:
            errors.append(
                f"{where}: {m['rel']!r} is not a schema path "
                "<domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json"
            )
            continue
        entry = f"{m['rel']}#{m['pointer']}"
        if entry in entries:
            errors.append(f"{where}: duplicate entry {entry!r}")
            continue
        entries.add(entry)
    return entries, errors


def load_allowlist(path):
    with open(path, encoding="utf-8") as fh:
        return parse_allowlist(fh)


def _escape(token):
    return str(token).replace("~", "~0").replace("/", "~1")


def _join(pointer, *tokens):
    return pointer + "".join("/" + _escape(t) for t in tokens)


def _walk(node, pointer, patterns, findings):
    """Collect unmarked suspicious properties in a schema and its subschemas."""
    if not isinstance(node, dict):
        return
    properties = node.get("properties")
    if isinstance(properties, dict):
        for name, sub in properties.items():
            at = _join(pointer, "properties", name)
            marked = isinstance(sub, dict) and MARKER in sub
            if not marked and matches(name, patterns):
                findings.append(at)
            _walk(sub, at, patterns, findings)
    for key, value in node.items():
        if key in SCHEMA_MAPS and isinstance(value, dict):
            for name, sub in value.items():
                _walk(sub, _join(pointer, key, name), patterns, findings)
        elif key in SCHEMA_SINGLE:
            _walk(value, _join(pointer, key), patterns, findings)
        elif key in SCHEMA_ARRAYS and isinstance(value, list):
            for index, sub in enumerate(value):
                _walk(sub, _join(pointer, key, index), patterns, findings)


def check(root, patterns, allowed=frozenset()):
    root = Path(root)
    errors = []
    used = set()
    for f in schemalib.schema_files(root):
        where = f"public/{f.rel}"
        try:
            doc = schemalib.load_json(root / f.rel)
        except (ValueError, UnicodeDecodeError) as exc:
            errors.append(f"{where}: invalid JSON: {exc}")
            continue
        findings = []
        _walk(doc, "", patterns, findings)
        for at in findings:
            entry = f"{f.rel}#{at}"
            if entry in allowed:
                used.add(entry)
                continue
            errors.append(
                f"{where}#{at}: the name suggests personal data; mark it with "
                f'"{MARKER}": "reference" or "encrypted". If it isn\'t about a '
                f"person, rename it or add it to scripts/{ALLOWLIST_FILE.name} "
                "with a reason"
            )
    for entry in sorted(set(allowed) - used):
        errors.append(
            f"scripts/{ALLOWLIST_FILE.name}: stale entry {entry!r}: it no longer "
            "matches an unmarked property; remove it"
        )
    return errors


def main():
    allowed, errors = load_allowlist(ALLOWLIST_FILE)
    errors += check(schemalib.PUBLIC_DIR, load_names(NAMES_FILE), allowed)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    count = len(schemalib.schema_files(schemalib.PUBLIC_DIR))
    print(f"ok: {count} schema(s) have no unmarked personal-data property names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
