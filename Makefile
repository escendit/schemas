# Run the same checks locally that CI runs. `make tools` installs the pinned
# jsonschema CLI into .tools/ (Linux x86_64); elsewhere, put jsonschema on PATH.

export PATH := $(CURDIR)/.tools/jsonschema/bin:$(PATH)

JSONSCHEMA ?= jsonschema
PYTHON ?= python3
# Baseline for the immutability check (a ref or commit SHA).
BASE ?= origin/main

.PHONY: check tools fmt fmt-fix metaschema lint personal-data test compat ids immutable unit site site-check clean

check: fmt metaschema lint personal-data test compat ids immutable unit site-check

tools:
	scripts/install-jsonschema.sh .tools/jsonschema

fmt:
	$(JSONSCHEMA) fmt --check public/ tests/ lint/

fmt-fix:
	$(JSONSCHEMA) fmt public/ tests/ lint/

metaschema:
	$(JSONSCHEMA) metaschema --verbose public/

lint:
	$(JSONSCHEMA) lint --verbose public/

personal-data:
	$(PYTHON) scripts/check_personal_data.py

test:
	$(JSONSCHEMA) test --verbose --resolve public/ tests/

compat:
	$(PYTHON) scripts/check_compat.py

ids:
	$(PYTHON) scripts/check_ids.py

immutable:
	$(PYTHON) scripts/check_immutable.py --base "$(BASE)"

unit:
	$(PYTHON) -m unittest discover --start-directory scripts/tests

site:
	$(PYTHON) scripts/build_site.py --out _site

site-check: site
	$(JSONSCHEMA) metaschema --verbose _site/ --ignore _site/index.json

clean:
	rm -rf _site
