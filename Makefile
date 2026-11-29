PYTHON ?= /home/vscode/.local/ha-venv/bin/python
HASS ?= /home/vscode/.local/ha-venv/bin/hass
# Keep the version in sync with .github/workflows/release.yml.
SEMANTIC_RELEASE ?= uvx --from python-semantic-release==10.7.0 semantic-release

.PHONY: help install install-backend install-frontend install-dev \
        test test-backend test-frontend typecheck lint lint-backend \
        lint-frontend build run clean ci release-preview

help:
	@echo "install           - install backend + frontend dependencies"
	@echo "install-backend   - pip-install requirements-test.txt into \$$PYTHON"
	@echo "install-frontend  - npm install in src/"
	@echo "install-dev       - pip-install requirements-dev.txt into \$$PYTHON"
	@echo "test              - run backend + frontend test suites"
	@echo "test-backend      - pytest"
	@echo "test-frontend     - vitest"
	@echo "typecheck         - tsc --noEmit"
	@echo "lint              - lint-backend + lint-frontend"
	@echo "lint-backend      - ruff check + mypy"
	@echo "lint-frontend     - eslint"
	@echo "build             - bundle src/ into custom_components/jinjaboard/www/"
	@echo "run               - start a real HA instance against /config (devcontainer only)"
	@echo "clean             - remove build artifacts and caches"
	@echo "ci                - everything CI runs: typecheck, lint, test-backend, test-frontend"
	@echo "release-preview   - print the next version the Release workflow would cut from dev and main"

install: install-backend install-frontend

install-backend:
	# --system: PYTHON may point at a bare interpreter that isn't itself a
	# venv (e.g. CI's actions/setup-python one) — uv otherwise refuses to
	# install into it. Harmless when PYTHON is a real venv (e.g. the
	# devcontainer's ha-venv): the explicit -p path is still what's targeted,
	# --system only relaxes the "is this a venv" safety check.
	uv pip install --system -r requirements-test.txt -p $(PYTHON)
	# home-assistant-frontend isn't a pip dependency of the `homeassistant`
	# package itself (HA's own requirements-installer resolves it lazily at
	# runtime from the `frontend` component's manifest.json) but our tests
	# need it present up front. Read the exact version HA's own manifest
	# wants for whichever `homeassistant` version just got installed above,
	# rather than hand-pinning a second version number that can silently
	# drift out of sync with the first (as happened once already).
	uv pip install --system "$$($(PYTHON) -c 'import json, pathlib, homeassistant.components.frontend as f; print(json.loads(pathlib.Path(f.__file__).with_name("manifest.json").read_text())["requirements"][0])')" -p $(PYTHON)

install-frontend:
	cd src && npm install

install-dev:
	uv pip install --system -r requirements-dev.txt -p $(PYTHON)

test: test-backend test-frontend

test-backend:
	$(PYTHON) -m pytest

test-frontend:
	cd src && npm run test

typecheck:
	cd src && npm run typecheck

lint: lint-backend lint-frontend

lint-backend:
	$(PYTHON) -m ruff check custom_components/jinjaboard
	$(PYTHON) -m mypy

lint-frontend:
	cd src && npm run lint

build:
	cd src && npm run build

run:
	container start-debug

clean:
	find . -name '__pycache__' -not -path './src/node_modules/*' -exec rm -rf {} +
	rm -rf .pytest_cache
	rm -rf custom_components/jinjaboard/www

ci: typecheck lint test-backend test-frontend

# Previews what the Release workflow would cut from the *committed* state of
# the local `dev` and `main` branches (uncommitted changes are ignored). PSR
# versions whichever branch is checked out, so this runs in a throwaway local
# clone instead of touching the working copy. `main` is previewed the way the
# workflow releases it: fast-forwarded to `dev` first.
release-preview:
	@set -e; \
	for b in dev main; do \
		git rev-parse --verify -q "refs/heads/$$b" >/dev/null || { echo "No local '$$b' branch."; exit 1; }; \
	done; \
	tmp=$$(mktemp -d); \
	trap 'rm -rf -- "$${tmp:?}"' EXIT; \
	git clone -q . "$$tmp"; \
	git -C "$$tmp" remote set-url origin "$$(git remote get-url origin)"; \
	for branch in dev main; do \
		printf '%-5s -> ' "$$branch"; \
		if [ "$$branch" = main ] && ! git merge-base --is-ancestor main dev; then \
			echo "blocked: main has commits dev doesn't (rebase dev onto main)"; continue; \
		fi; \
		git -C "$$tmp" checkout -q -B "$$branch" refs/remotes/origin/dev; \
		if ! grep -q '^\[tool\.semantic_release\]' "$$tmp/pyproject.toml"; then \
			echo "no [tool.semantic_release] config committed on dev (PSR defaults would apply)"; continue; \
		fi; \
		last=$$(cd "$$tmp" && $(SEMANTIC_RELEASE) --noop version --print-last-released 2>/dev/null | tail -n 1); \
		if ! next=$$(cd "$$tmp" && $(SEMANTIC_RELEASE) --noop version --print 2>"$$tmp/.err"); then \
			echo "error:"; sed 's/^/    /' "$$tmp/.err"; continue; \
		fi; \
		next=$$(printf '%s\n' "$$next" | tail -n 1); \
		if [ "$$next" = "$$last" ]; then echo "nothing to release (last: $$last)"; else echo "$$next (last: $$last)"; fi; \
	done
