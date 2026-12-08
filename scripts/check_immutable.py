#!/usr/bin/env python3
"""Check 5b: published exact versions are immutable.

Every file under public/ that exists at the baseline commit must still exist
and be byte-identical in the working tree. Deletions and renames fail. New
files are allowed. public/temporary/ is exempt.

The baseline is the merge-base of HEAD and --base (default: origin/main):
  * pull_request: --base origin/main (the PR target branch)
  * push to main: --base <github.event.before>; all zeros means there is no
    previous commit, so the check is skipped.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import schemalib

PUBLIC = "public"
EXEMPT_PREFIX = f"{PUBLIC}/{schemalib.TEMPORARY_DOMAIN}/"


class BaseError(Exception):
    pass


def _git(repo, *args, text=True):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=text
    ).stdout


def resolve_base(repo, ref):
    """Return the baseline commit SHA, or None if there is no baseline."""
    if not ref.strip("0"):
        return None
    try:
        commit = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()
    except subprocess.CalledProcessError:
        raise BaseError(f"base ref {ref!r} not found; fetch it (CI uses fetch-depth: 0)") from None
    try:
        return _git(repo, "merge-base", "HEAD", commit).strip()
    except subprocess.CalledProcessError:
        raise BaseError(f"HEAD and {ref!r} have no common ancestor") from None


def check(repo, base):
    """Return immutability violations of the working tree against `base`."""
    if base is None:
        return []
    repo = Path(repo)
    listing = _git(repo, "ls-tree", "-r", "-z", "--name-only", base, "--", f"{PUBLIC}/")
    errors = []
    for path in sorted(p for p in listing.split("\0") if p):
        if path.startswith(EXEMPT_PREFIX):
            continue
        current = repo / path
        if not current.is_file():
            errors.append(f"{path}: published schema was deleted or renamed; published versions are immutable")
            continue
        published = _git(repo, "cat-file", "blob", f"{base}:{path}", text=False)
        if current.read_bytes() != published:
            errors.append(
                f"{path}: published schema was modified; publish a new minor or major version instead"
            )
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main", help="baseline ref (default: origin/main)")
    args = parser.parse_args(argv)

    try:
        base = resolve_base(schemalib.REPO_ROOT, args.base)
    except BaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if base is None:
        print(f"notice: no baseline for {args.base!r}; immutability check skipped")
        return 0

    errors = check(schemalib.REPO_ROOT, base)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    print(f"ok: published schemas unchanged since {base[:12]} (temporary/ exempt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
