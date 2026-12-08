#!/usr/bin/env python3
"""Check 5a: file layout, `$id` == public URL, and contiguous versions.

Every file under public/ must be <domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json
(lowercase kebab-case segments, no leading zeros). `v<MAJOR>.json` aliases are
generated at build time and must not be committed. Per event, majors start at 1
and minors at 0, without gaps.
"""

import sys
from pathlib import Path

import schemalib


def check(root):
    root = Path(root)
    errors = []
    files = []
    for rel in schemalib.list_files(root):
        where = f"public/{rel}"
        parsed = schemalib.parse(rel)
        if parsed is None:
            if schemalib.ALIAS_RE.match(rel):
                errors.append(f"{where}: v<MAJOR>.json aliases are generated at build time; do not commit them")
            else:
                errors.append(
                    f"{where}: does not match the layout "
                    "<domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json (lowercase kebab-case)"
                )
            continue
        files.append(parsed)
        try:
            doc = schemalib.load_json(root / rel)
        except (ValueError, UnicodeDecodeError) as exc:
            errors.append(f"{where}: invalid JSON: {exc}")
            continue
        actual = doc.get("$id") if isinstance(doc, dict) else None
        if actual != parsed.url:
            errors.append(f"{where}: $id must be {parsed.url!r}, found {actual!r}")

    for event_path, majors in schemalib.group_by_event(files).items():
        expected_major = 1
        for major in sorted(majors):
            if major != expected_major:
                errors.append(
                    f"public/{event_path}: found v{major} but v{expected_major} is missing (majors start at 1, no gaps)"
                )
                break
            expected_major += 1
        for major, versions in sorted(majors.items()):
            for expected_minor, f in enumerate(versions):
                if f.minor != expected_minor:
                    errors.append(
                        f"public/{f.rel}: v{major}.{expected_minor} is missing (minors start at 0, no gaps)"
                    )
                    break
    return errors


def main():
    errors = check(schemalib.PUBLIC_DIR)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    print(f"ok: {len(schemalib.schema_files(schemalib.PUBLIC_DIR))} schema(s) have valid paths and $id")
    return 0


if __name__ == "__main__":
    sys.exit(main())
