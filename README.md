# schemas

Public data schemas for Escendit event payloads (JSON Schema 2020-12), served at
<https://schemas.escendit.com/>.

## Layout

```
public/<domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json   # published schemas (source of truth)
tests/<domain>/<entity>/<event>/v<MAJOR>.<MINOR>.json    # example tests for that schema
lint/                                                    # house lint rules
scripts/                                                 # checks and site build
```

`public/` maps 1:1 to the site root:
`public/temporary/order/placed/v1.0.json` is served at
`https://schemas.escendit.com/temporary/order/placed/v1.0.json`, and every
schema's `$id` must equal that URL. Path segments are lowercase kebab-case.
Only exact-version schemas belong in `public/`.

These files are generated at deploy time and must **not** be committed:

- `v<MAJOR>.json`: an alias that `$ref`s the latest minor of that major
  (GitHub Pages can't redirect).
- `index.html` and `index.json`: the human- and machine-readable catalog.

## Versioning rules

- **Exact versions are immutable.** Once a file is on `main`, it must not
  change, move or disappear. Publish a new version instead. Schemas under
  `temporary/` are exempt: they are trials and may change or be removed at any
  time.
- **Minor versions** (`v1.0` → `v1.1`) may only add optional properties,
  including nested ones, those in array items, and those in `$defs`. Every
  other change, even one that only loosens validation, needs a new major.
  Annotations (`title`, `description`, `examples`, `$comment`, `deprecated`)
  may differ.
- **Major versions** (`v1` → `v2`) may change anything.
- Versions are contiguous: majors start at `v1`, minors at `.0`.
- Schemas stay open: `additionalProperties: false` and
  `unevaluatedProperties: false` are not allowed, so consumers tolerate newer
  minors.

## Adding a schema or version

1. Add `public/<domain>/<entity>/<event>/v<M>.<m>.json` with `$schema`
   (2020-12), `$id`, `title`, `description`, `examples` and `type: object`.
   For a new minor, copy the previous minor and only add optional properties.
2. Add `tests/<domain>/<entity>/<event>/v<M>.<m>.json` with valid and invalid
   instances. Its `target` is the schema's `$id`. See the
   [test format](https://github.com/sourcemeta/jsonschema/blob/main/docs/test.markdown).
3. Run `make fmt-fix` and then `make check`.

## Checks

CI runs on every pull request (`.github/workflows/ci.yml`), and the same
commands run locally through `make`:

| Check | Command | What it does |
|---|---|---|
| Format | `make fmt` | `jsonschema fmt --check` (fix with `make fmt-fix`) |
| 1. Metaschema | `make metaschema` | Validates every schema against 2020-12 |
| 2. Lint | `make lint` | Built-in rules plus the house rules in `lint/`, configured in `jsonschema.json` |
| 3. Tests | `make test` | Runs the example tests in `tests/` |
| 4. Compatibility | `make compat` | Each minor may only add optional properties to its predecessor |
| 5a. Paths | `make ids` | Layout, `$id` == URL, contiguous versions, no committed aliases |
| 5b. Immutability | `make immutable [BASE=<ref>]` | Published files are byte-identical to the merge-base with `BASE` (default `origin/main`) |
| Scripts | `make unit` | Unit tests for `scripts/` |
| Site | `make site-check` | Builds `_site/` and validates the generated aliases |

`make check` runs all of them. The scripts need Python 3.12+ and only the
standard library. `make tools` installs the pinned `jsonschema` CLI into
`.tools/` on Linux x86_64.

### The jsonschema CLI

Checks use the [Sourcemeta JSON Schema CLI](https://github.com/sourcemeta/jsonschema).
It is pinned by version and SHA-256 in `scripts/install-jsonschema.sh`; to
bump it, update `VERSION` and `SHA256` there. The CLI is AGPL-3.0 and is
approved for **CI-only use**: it runs unmodified and is never linked,
distributed or offered as a service.

## Deployment

`.github/workflows/pages.yml` runs on every push to `main`. It reruns all
checks, builds `_site/` and deploys it to GitHub Pages. All actions are pinned
by commit SHA. Renovate keeps them current through the org-wide inherited config
(`escendit/renovate-config`), so this repo needs no Renovate file. The
`jsonschema` CLI pin in `scripts/install-jsonschema.sh` is bumped by hand.

### One-time maintainer setup

1. **Settings → Pages:** set Source to *GitHub Actions*, set the custom domain
   to `schemas.escendit.com`, and tick *Enforce HTTPS*.
2. **DNS:** add `CNAME schemas.escendit.com → escendit.github.io`. Optionally,
   verify the domain in the organization's Pages settings.
3. **Rulesets → `main`:** require the `checks` status check (from `ci`) and
   pull requests before merging. This is what makes failing checks block
   merges.
4. Optionally, restrict the `github-pages` environment to the `main` branch.
