#!/usr/bin/env python3
"""Check 4: compatibility between consecutive minor versions of a major.

Strict rule: a new minor version may only add optional properties. The
comparison is structural, starting at the root and applying at every level:

* Annotation keywords are ignored: $id, title, description, $comment,
  examples, deprecated.
* `properties` may gain new entries. Existing entries are compared recursively.
  Whether a property is optional is enforced by `required`, which (like every
  other assertion keyword) must stay identical.
* Recursion also covers subschemas whose additions can only constrain the
  instances they already describe: `items`, `additionalProperties`, `allOf`
  entries, `prefixItems` entries, and `$defs` entries.
* A new property must not be covered by the predecessor's
  `additionalProperties`, `patternProperties` or `unevaluatedProperties`:
  instances could already carry it there, and the new subschema would
  reinterpret them.
* Every other keyword (type, enum, const, required, format, bounds, $ref, not,
  anyOf, oneOf, if/then/else, ...) must be deep-equal. Loosening counts as a
  change too.
"""

import re
import sys
from pathlib import Path

import schemalib

ANNOTATIONS = frozenset({"$id", "title", "description", "$comment", "examples", "deprecated"})
# Keywords whose values are maps of name -> subschema.
SCHEMA_MAPS = frozenset({"properties", "$defs"})
# Keywords whose values are a single subschema.
SCHEMA_SINGLE = frozenset({"items", "additionalProperties"})
# Keywords whose values are arrays of subschemas (lengths must match).
SCHEMA_ARRAYS = frozenset({"allOf", "prefixItems"})

HINT = "only optional property additions are allowed within a major version"


def _escape(token):
    return str(token).replace("~", "~0").replace("/", "~1")


def _join(pointer, *tokens):
    return pointer + "".join("/" + _escape(t) for t in tokens)


def _shadowed(old, name):
    """Return the keyword under which `old` already constrains property `name`."""
    for key in ("additionalProperties", "unevaluatedProperties"):
        if old.get(key, True) not in (True, {}):
            return key
    for pattern in old.get("patternProperties", {}):
        try:
            if re.search(pattern, name):
                return "patternProperties"
        except re.error:
            return "patternProperties"
    return None


def diff(old, new, pointer=""):
    """Return incompatibilities between two schemas as human-readable strings."""
    if not (isinstance(old, dict) and isinstance(new, dict)):
        return [] if old == new else [f"{pointer or '/'} changed ({HINT})"]

    errors = []
    keys = (set(old) | set(new)) - ANNOTATIONS
    for key in sorted(keys):
        at = _join(pointer, key)
        if key not in new:
            errors.append(f"{at} removed ({HINT})")
            continue
        if key not in old:
            if key in SCHEMA_MAPS:
                # Introducing `properties`/`$defs` is pure addition; any
                # newly required property shows up as a `required` change.
                continue
            errors.append(f"{at} added ({HINT})")
            continue
        a, b = old[key], new[key]
        if key in SCHEMA_MAPS and isinstance(a, dict) and isinstance(b, dict):
            for name in sorted(a):
                if name not in b:
                    errors.append(f"{_join(at, name)} removed ({HINT})")
                else:
                    errors.extend(diff(a[name], b[name], _join(at, name)))
        elif key in SCHEMA_SINGLE:
            errors.extend(diff(a, b, at))
        elif key in SCHEMA_ARRAYS and isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                errors.extend(diff(x, y, _join(at, i)))
        elif a != b:
            errors.append(f"{at} changed ({HINT})")

    old_props, new_props = old.get("properties", {}), new.get("properties", {})
    if isinstance(old_props, dict) and isinstance(new_props, dict):
        for name in sorted(set(new_props) - set(old_props)):
            shadow = _shadowed(old, name)
            if shadow:
                errors.append(
                    f"{_join(pointer, 'properties', name)} added but the previous version "
                    f"already constrains it via {shadow} ({HINT})"
                )
    return errors


def check(root):
    root = Path(root)
    errors = []
    files = schemalib.schema_files(root)
    for majors in schemalib.group_by_event(files).values():
        for versions in majors.values():
            for prev, cur in zip(versions, versions[1:]):
                try:
                    old = schemalib.load_json(root / prev.rel)
                    new = schemalib.load_json(root / cur.rel)
                except (ValueError, UnicodeDecodeError) as exc:
                    errors.append(f"public/{cur.rel}: cannot compare with v{prev.major}.{prev.minor}: {exc}")
                    continue
                for problem in diff(old, new):
                    errors.append(f"public/{cur.rel}: {problem} [vs v{prev.major}.{prev.minor}]")
    return errors


def main():
    errors = check(schemalib.PUBLIC_DIR)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    print("ok: all minor versions are compatible with their predecessors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
