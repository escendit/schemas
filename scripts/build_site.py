#!/usr/bin/env python3
"""Build the static site for https://schemas.escendit.com/ into _site/.

* Copies every exact version from public/ byte for byte.
* Generates v<MAJOR>.json aliases: a `$ref` wrapper pointing at the latest
  minor of that major (GitHub Pages can't redirect).
* Generates index.html (human-readable) and index.json (catalog for tooling).
* Writes .nojekyll so Pages serves files as-is.

Generated files are never committed. The build refuses to run if the
layout/$id check fails.
"""

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

import check_ids
import schemalib


MARKER = ".nojekyll"


class BuildError(Exception):
    pass


def alias_document(latest):
    return {
        "$schema": schemalib.DIALECT,
        "$id": latest.alias_url,
        "$ref": latest.url,
    }


def catalog(files):
    events = []
    for event_path, majors in schemalib.group_by_event(files).items():
        first = next(iter(majors.values()))[0]
        events.append(
            {
                "path": event_path,
                "domain": first.domain,
                "entity": first.entity,
                "event": first.event,
                "temporary": first.is_temporary,
                "majors": [
                    {
                        "major": major,
                        "alias": versions[-1].alias_url,
                        "latest": versions[-1].url,
                        "versions": [v.url for v in versions],
                    }
                    for major, versions in sorted(majors.items())
                ],
            }
        )
    return {"baseUrl": schemalib.BASE_URL, "events": events}


def _link(url):
    path = "/" + url[len(schemalib.BASE_URL):]
    name = path.rsplit("/", 1)[-1].removesuffix(".json")
    return f'<a href="{html.escape(path)}">{html.escape(name)}</a>'


def render_html(cat):
    rows = []
    for event in cat["events"]:
        for major in event["majors"]:
            versions = " ".join(_link(v) for v in major["versions"])
            note = ' <span class="tag">temporary</span>' if event["temporary"] else ""
            rows.append(
                "      <tr>"
                f"<td>{html.escape(event['domain'])}</td>"
                f"<td>{html.escape(event['entity'])}</td>"
                f"<td>{html.escape(event['event'])}{note}</td>"
                f"<td>{_link(major['alias'])}</td>"
                f"<td>{versions}</td>"
                "</tr>"
            )
    body = "\n".join(rows) if rows else '      <tr><td colspan="5">No schemas published yet.</td></tr>'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Escendit schemas</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 60rem; padding: 0 1rem; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border-bottom: 1px solid #ddd; padding: .4rem .6rem; text-align: left; }}
    .tag {{ font-size: .75em; background: #fff3cd; padding: 0 .3em; border-radius: .2em; }}
  </style>
</head>
<body>
  <h1>Escendit schemas</h1>
  <p>JSON Schema (2020-12) definitions for Escendit event payloads.
  Exact versions (<code>v&lt;MAJOR&gt;.&lt;MINOR&gt;.json</code>) never change.
  Major aliases (<code>v&lt;MAJOR&gt;.json</code>) reference the latest compatible minor.
  Schemas under <code>temporary/</code> are trials and may change or disappear.
  Machine-readable catalog: <a href="/index.json">index.json</a>.</p>
  <table>
    <thead><tr><th>Domain</th><th>Entity</th><th>Event</th><th>Latest major</th><th>Versions</th></tr></thead>
    <tbody>
{body}
    </tbody>
  </table>
</body>
</html>
"""


def _write_json(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def build(src, out):
    src, out = Path(src).resolve(), Path(out).resolve()
    if out == src or out in src.parents or src in out.parents:
        raise BuildError(f"output {out} must not overlap source {src}")

    errors = check_ids.check(src)
    if errors:
        raise BuildError("invalid schema tree:\n" + "\n".join(errors))

    files = schemalib.schema_files(src)
    if out.exists():
        # Only ever wipe an empty directory or a previous build (marked by
        # .nojekyll), never an arbitrary directory passed by mistake.
        if not out.is_dir() or (any(out.iterdir()) and not (out / MARKER).is_file()):
            raise BuildError(f"output {out} exists and is not a previous site build; refusing to delete it")
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for f in files:
        target = out / f.rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / f.rel, target)

    for majors in schemalib.group_by_event(files).values():
        for versions in majors.values():
            latest = versions[-1]
            _write_json(out / latest.alias_rel, alias_document(latest))

    cat = catalog(files)
    _write_json(out / "index.json", cat)
    (out / "index.html").write_text(render_html(cat), encoding="utf-8")
    (out / MARKER).write_text("")
    return cat


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the schema site.")
    parser.add_argument("--out", default=str(schemalib.REPO_ROOT / "_site"), help="output directory (default: _site)")
    args = parser.parse_args(argv)
    try:
        cat = build(schemalib.PUBLIC_DIR, args.out)
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    count = sum(len(m["versions"]) for e in cat["events"] for m in e["majors"])
    print(f"ok: built {count} schema(s) across {len(cat['events'])} event(s) into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
