# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

JinjaBoard is a Home Assistant custom_component (HACS-distributable) that
lets users author Lovelace dashboards as YAML files with embedded Jinja2,
rendered live through HA's own template engine (`homeassistant.helpers.
template.Template`) and displayed via a custom Lovelace dashboard strategy.
Spiritual successor to `hass-lovelace_gen`, but rendered on demand through an
authenticated WebSocket API instead of pre-generated to a static file. See
README.md for the user-facing docs and usage examples. README is written for
end users and kept short; design rationale and internals belong here, not
there.

## Commands

A `Makefile` at the repo root wraps the commands below (`make help` lists
targets: `install`, `test`, `test-backend`, `test-frontend`, `typecheck`,
`build`, `run`, `clean`, `ci`). It's the same thing `.devcontainer/
install-deps.sh` and this section invoke — prefer it over retyping the raw
commands, but the raw commands are documented below since the Makefile is
just a thin wrapper and the rationale matters more than the invocation.

Backend tests (pytest + `pytest-homeassistant-custom-component`), run against
the devcontainer's own live HA venv rather than a separate one — `uv pip
install -p <python>` installs into whatever interpreter you point it at
without needing `pip` present in the target venv, so there's no real
isolation benefit to a second venv, and using the same one means test runs
exercise the exact `homeassistant`/`home-assistant-frontend` versions the
manually-verified instance runs too:
```bash
make install-backend PYTHON=/home/vscode/.local/ha-venv/bin/python
/home/vscode/.local/ha-venv/bin/python -m pytest
```
`.devcontainer/install-deps.sh` runs `make install` on every container
start, so it normally doesn't need to be run by hand. `pyproject.toml` pins
`pythonpath = ["."]` — `custom_components/jinjaboard` is imported as a plain
`import custom_components` by HA's loader (see `homeassistant/loader.py`'s
`_get_custom_components`), resolved via `sys.path`, not `hass.config.
config_dir` — this is unrelated to which directory `hass_config_dir` points
at. `tests/conftest.py` overrides `hass_config_dir` to a fresh `tmp_path` per
test (via the `hass_tmp_config_dir` fixture) rather than the shared package
directory, since tests write their own template fixtures into it via the
`write_template` fixture.

**Keeping HA-version-dependent pins in sync**: `requirements-test.txt` pins
only `pytest-homeassistant-custom-component`, which transitively pins the
exact `homeassistant` version it was built against — bump this one line to
move to a newer HA release (check PyPI for a release whose own pin matches
the target). `home-assistant-frontend` is a second, independent requirement
(the `frontend` component, a manifest dependency, fails to set up without
it) but is **not** hand-pinned — `homeassistant`'s PyPI package doesn't
declare it as an install dependency at all (HA's own requirements-installer
resolves it lazily at runtime from `homeassistant/components/frontend/
manifest.json`'s `requirements` field), so the Makefile's `install-backend`
target reads that manifest from whatever `homeassistant` version just got
installed and installs exactly what it asks for. This used to be a second
hand-copied version pin in this file, and it silently drifted out of sync
with the first once already (broke CI while local devcontainer runs kept
passing, because `/home/vscode/.local/ha-venv` already had a copy baked in
from the base image) — deriving it avoids that failure mode recurring. CI
(see below) installs into its own fresh, disposable runner venv, so it goes
through the same derivation on every run, with nothing pre-baked to mask a
missing pin.

Frontend (`src/`):
```bash
cd src
npm install
npm run typecheck   # tsc --noEmit
npm run test         # vitest run
npm run build        # bundles to ../custom_components/jinjaboard/www/jinjaboard-strategy.js
```
Vitest runs in `happy-dom` (see `vitest.config.mts`) since `strategy-
dashboard.ts` calls `customElements.define` and extends `HTMLElement` at
import time. Both suites run in CI on every push/PR via
`.github/workflows/test.yml` — separate from `validate.yml`'s
hassfest/HACS jobs, which stay on their existing weekly schedule.

### Running a real Home Assistant instance to test against

The devcontainer (`romrider/hass-custom-devcontainer`) runs actual HA with
this integration bind-mounted at `/config/custom_components/jinjaboard` and
`.devcontainer/test/` bind-mounted at `/config/test/`. Inside the
devcontainer:

```bash
/home/vscode/.local/ha-venv/bin/hass -c /config
```

HA listens on `:8123` (forwarded per `HA_PORT`, default 8123). After editing
any Python file, HA must be restarted to pick up the change (no hot reload).
After editing `src/*.ts`, run `npm run build` and then either restart HA or
just reload the browser page — the built JS is served from disk on every
request, no restart needed for frontend-only changes.

Two dashboards are pre-configured via `configuration.yaml`'s `lovelace:
dashboards:` block (YAML mode, `.devcontainer/test/dashboards/*.yaml`) —
`/jinjaboard-test` and `/jinjaboard-includes-test` — so manual verification
needs zero setup; no more hand-creating a dashboard through the UI or
scripting `lovelace/config/save` WS calls. **Caveat**: `configuration.yaml`
itself is mounted as a single-*file* bind
(`devcontainer.json`'s `mounts`), which is fragile — an atomic-write
save (rename-over-target, which many editors including this one's own file
tools default to) can silently disconnect it from the host file, after which
further edits stop propagating into the container until it's re-synced
(`cp .devcontainer/test/configuration.yaml /config/configuration.yaml`) or
the container is recreated. The dashboard *content* files under
`.devcontainer/test/dashboards/` don't have this problem — they're covered
by the existing directory-level bind of `.devcontainer/test` → `/config/test`.

Login for the devcontainer's test user: `test` / `test` (see
`.devcontainer/test/.env`).

There is no browser automation tool pre-installed; `npx playwright install
chromium firefox` (plus `sudo apt-get install -y libgtk-3-0t64` for Firefox's
missing deps in this container) works for driving a real page if you need to
verify a frontend change end-to-end. Test **both** Chromium and Firefox for
any change touching frontend resource loading — see the Firefox gotcha
below, which was only caught by cross-browser testing.

## Architecture

### Split between two independently-built halves

- `custom_components/jinjaboard/` — the Python integration. No build step;
  edited files take effect on HA restart.
- `src/` — TypeScript frontend, bundled by esbuild into a single file at
  `custom_components/jinjaboard/www/jinjaboard-strategy.js` (gitignored,
  built by CI at release time).
  Releases: python-semantic-release via the manual `.github/workflows/
  release.yml` (config in `pyproject.toml`) — don't hand-edit
  `manifest.json`'s `version` or `CHANGELOG.md`. Work lands on `dev` (dev
  pre-releases); a release from `main` fast-forwards main to dev and back,
  keeping history linear — never commit to `main` directly.

The only contract between them is the `jinjaboard/render` WebSocket command
(schema in `custom_components/jinjaboard/websocket.py`, mirrored by hand in
`src/types.ts`). There is no code generation keeping these in sync — if you
change one side's request/response/error-code shape, update the other
manually.

### Render pipeline (`template_engine.py`)

Templates are plain YAML with embedded Jinja (`{{ }}` / `{% %}`) — **not** a
template whose body constructs a JSON structure via `| to_json`. The
pipeline is: render the raw file text through
`Template(source, hass).async_render({"jjb": Namespace(globals=Namespace(global_vars or {}), inc=Namespace(inc_vars or {}))}, parse_result=False, strict=True)`
to get a plain string, then parse *that string* as YAML through
`includes.py`'s private loader (`includes.parse_with_includes` — **not**
`homeassistant.util.yaml.loader.parse_yaml`; see "Includes" below for why).
`strict=True` turns HA's default undefined-variable behavior (log a warning,
render as empty) into a raised `TemplateError`, so a typo'd variable name
surfaces as a `template_error` instead of a silently broken dashboard.
Three more deliberate departures from the obvious approach, all load-bearing:

- Dashboard-declared globals (the strategy's own `globals:`, threaded
  through as `global_vars`) are only reachable as `jjb.globals.<name>`, and
  `!include ... vars:` (threaded through as `inc_vars`, inherited/layered by
  `includes.py`'s `_render_included_file` as the include tree is walked) only
  as `jjb.inc.<name>` — never as a bare top-level name, and never merged
  into a single namespace with each other. Passing either straight through
  as a bare render-context name would let it silently shadow one of HA's own
  template globals (`states`, `now`, `area_id`, ...); merging the two into
  one `jjb.<name>` (the original design) would instead let a per-`!include`
  `vars:` override silently shadow a dashboard-level `globals:` entry of
  the same name — keeping `globals`/`inc` as separate sub-namespaces avoids
  that. `jinja2.utils.Namespace` (not a plain `dict`) is used for `jjb`,
  `jjb.globals`, and `jjb.inc` specifically so a variable named e.g. `items`
  can't be shadowed by `dict.items` itself — attribute access on a
  `Namespace` always resolves to the stored value, and still raises correctly
  under `strict=True` for a genuinely-undefined one (confirmed: Jinja's
  attribute-getter converts the resulting `AttributeError` into its own
  `Undefined`/`UndefinedError`, the same as any other undefined access, so
  `| default(...)`/`is defined` guards work identically through `jjb`).

- Two more sub-namespaces exist for the same reason `globals`/`inc` are
  split apart: `jjb.user` (`name`/`id`/`is_admin`/`is_owner`) is derived by
  `websocket.py::handle_render` from the WebSocket connection's own
  authenticated `connection.user` — trustworthy, and there is deliberately
  no `user` field in the request schema at all, so the frontend has no way
  to override it. `jjb.client` (`user_agent`/`viewport`/`browser_mod_id`/
  `language`/`is_dark_theme`) is the opposite: entirely frontend-supplied,
  via an explicit voluptuous sub-schema on the `client` request field (not
  a free `dict` like `globals` — this is protocol-level context, not
  user-authored data), and unverifiable — useful for cosmetic/conditional
  layout, never for anything security-sensitive. Both live on the
  `RenderContext` alongside `global_vars`/`macro_vars` (constant for the
  whole render tree, including inside macro bodies — see `macros.py`),
  never per-include like `inc_vars`.

- **`RenderContext` (`render_context.py`)**: one frozen dataclass carrying
  everything constant across a render tree — `hass`, `global_vars`,
  `macro_vars`, `user_vars`, `client_vars`, `debug_trace` — passed as a
  single `ctx` through `_render_and_parse`, `includes.parse_with_includes`,
  the YAML loader, and `macros.build_macro_namespace`. Only `inc_vars` and
  the include stack, which change per `!include`, stay separate arguments.
  `ctx.jjb(inc_vars)` builds the `jjb` namespace. `render_template` builds
  it in stages with `dataclasses.replace`: `globals:` values are rendered
  with a context that has no `global_vars` yet (no self-reference), and
  `macros:` files are compiled before `macro_vars` exists. Add a new
  render-wide `jjb.*` namespace by adding one field here, not a parameter
  to every function.

- `parse_result=False` is required. `Template.async_render`'s own default
  result-parsing uses `ast.literal_eval`, not `json.loads`/YAML — it doesn't
  matter for this project since we don't use it, but don't be tempted to rely
  on `parse_result=True` if refactoring this.
- `Template.async_render` is a `@callback` — synchronous, and its own
  docstring states it "must be run in the event loop"; it can never move to
  a worker thread. Large templates with heavy loops over `states()`/
  `areas()`/`devices()` will still block the loop for their render duration;
  there's no timeout guard yet (planned: mirror
  `Template.async_render_will_timeout`).

  `render_template` itself (and everything it calls — `_render_and_parse`,
  `includes.parse_with_includes` and its `!include`/`!include_dir_*`
  constructors) stays a plain **synchronous** function, unchanged in shape,
  but `websocket.py` invokes it via
  `await hass.async_add_executor_job(render_template, ...)` rather than
  calling it directly — because `includes.py`'s constructors do blocking
  file reads and `os.walk` directory scans (see "Includes" below), and
  those must not run on the loop. This means the *whole* render tree
  (including nested `!include`d files' own Jinja renders) executes on a
  worker thread by the time `websocket.py` is involved — except the actual
  render (`Template.async_render`, or `make_module` for a macro file), which
  still can't. `_call_on_loop` in `template_engine.py` resolves this by
  checking `threading.get_ident() == hass.loop_thread_id` — the same idiom
  `homeassistant/core.py` itself uses for dual-mode functions like
  `StateMachine.entity_ids`/`async_entity_ids` — and, only when actually off
  the loop, hops back via
  `homeassistant.util.async_.run_callback_threadsafe(hass.loop, ...)
  .result()` for just that one call. **Compiling stays on the worker**
  (`_compile`: `Template.ensure_valid()`, which only parses/compiles and is
  what HA's own `cv.template` validator calls): it's the slow step
  (measured ~140 ms of loop time per render for a 500-line template, vs
  ~1 ms for the render itself) and used to run on the loop on every render
  — HA's compile cache never hits for us, since `tag_guard`'s per-render
  nonce changes the source each time. `tests/test_template_engine.py::
  test_compiles_off_loop_and_renders_on_loop` guards the split. Tests call
  `render_template` directly on the loop thread (no executor job), so they
  exercise the direct branch, unchanged — this dual-mode dispatch is
  invisible to them.

- Whole-line YAML comments are blanked out of `source` (see
  `_blank_out_comment_lines`) before it ever reaches `Template(...)`, at the
  single choke point `_render_jinja` — root template and every
  `!include`d file alike. Without this, `#` (meaningless to Jinja) let a
  commented-out line's `{{ }}`/`{% %}` still raise, e.g. `# {{
  some_undefined }}` or `# - !include broken.yaml.j2`, surprising for code
  the author meant to disable. Lines are blanked, not deleted, so the line
  count of `source` — and therefore every existing line-number-recovery path
  (`_extract_lineno`, YAML-parse-error reporting) — needs no separate
  remapping/counting logic. This is a line-based heuristic, not a real YAML
  parse — this project's own `{% for %}`-generated entries mean the
  pre-render source is routinely not valid, tokenizable YAML at all, so a
  real comment-aware scan isn't available before Jinja has already run — but
  it does track block scalars (`key: |`/`key: >`, incl. their `- |`/`- >`
  sequence-entry form) well enough to leave a markdown card's literal `#
  Heading` inside `content: |` untouched, since that's an extremely common
  pattern in this project's domain and blanking it would corrupt real card
  content, not just suppress a comment. Only a whole-line comment (`#` is
  the line's first non-whitespace character) is recognized — a trailing
  `key: value  # comment` is deliberately left alone, since telling that `#`
  apart from one inside a quoted scalar (`key: "a # b"`) needs real YAML
  parsing.

- A standalone `{{ expr }}` line (an arbitrary prefix like a YAML `- `
  marker or plain whitespace, exactly one expression, then nothing but
  trailing whitespace — see `_STANDALONE_EXPR_RE`) has its expression
  rewritten to `{{ (expr) | string | indent(N) }}` before Jinja renders it,
  where `N` is the column `{{` starts at (`_reindent_standalone_expressions`,
  applied at the same choke point as comment-blanking, right after it).
  Jinja itself never reindents a multi-line expression result to match its
  call site — only the *first* line inherits the raw prefix already on that
  source line; every later line keeps whatever literal indentation was
  written inside the expression's own source (a `{% macro %}` body has no
  call site of its own, so it's always written starting at column 0).
  Splicing that unmodified into an indented YAML structure produces lines
  that no longer nest under their intended parent: this broke YAML parsing
  outright for a real macro call (`hello.yaml.j2`'s `test(...)` card) and,
  less obviously, silently produced a *wrong but still parseable* result for
  this project's own once-shipped `light_tile` README example, which had
  been suffering from exactly this the whole time it was documented as
  working "out of the box". `indent`'s own defaults (`first=False`,
  `blank=False`) are exactly what's needed — the first line already gets
  its prefix for free from the surrounding template text, and blank lines
  shouldn't gain trailing whitespace. `| string` is required, not cosmetic:
  `indent`'s implementation does `s += "\n"` internally, which raises for
  anything that isn't already a `str`, whereas an ordinary `{{ expr }}` (no
  `indent` involved) never required `expr` to be a string — Jinja's output
  writer stringifies implicitly. Without it, a standalone
  `{{ jjb.user.is_admin }}` (a bare `bool`) would have newly broken. The
  whole rewrite is a no-op for a single-line result, so it's safe to apply
  unconditionally to every matching line rather than only ones known in
  advance to be macro calls. Lines inside a `{% raw %}...{% endraw %}` block
  are tracked and skipped entirely (same line-scanning approach comment-
  blanking uses for block-scalar state) — `{{ x }}` in there is literal
  output text Jinja itself never evaluates, and rewriting it before Jinja
  even sees `source` would corrupt exactly the content `raw` exists to
  protect.

- Errors detected only *after* Jinja has run — YAML parse errors and every
  `!include` error's `included at line N` — would otherwise carry a line
  number into the *rendered* text (PyYAML's marks), which drifts from the
  source as soon as a `{% for %}` loop or multi-line macro call precedes
  it. `source_lines.py` fixes this: right after comment-blanking and
  reindenting, an invisible private-use-codepoint marker carrying the
  source line is inserted before each newline in top-level literal text
  (Jinja lexer `data` tokens, walked against the original source so the
  line count — and therefore Jinja's own error lines — is unchanged), then
  stripped from the output while building a rendered-line → source-line map
  that `_render_and_parse` threads into `includes.py`'s loader
  (`loader.source_line(node)`). Never inserted inside `{% macro %}`/
  `{% call %}`/`{% filter %}`/block-`{% set %}` bodies, since their output
  is a value that may be post-processed (`| trim`, `| length`, ...) —
  lines produced there map to their call site instead. Any source it can't
  lex/walk cleanly is rendered unmarked (old behavior), never failed.

### Path resolution (`path_guard.py`)

Every template/include path is relative to `hass.config.config_dir` (the
whole `/config` tree, not a fixed subdirectory) and is resolved + confined to
that directory on **every** render call, not just once at setup — there is
no config-entry-level path validation, because config entries don't carry a
path at all (see below).

### Config entries carry no data

The config flow (`config_flow.py`) is single-instance and field-less —
`single_config_entry: true` in the manifest enforces exactly one entry. It
holds the allowlist (in `options`) and makes `async_setup_entry` add the
Lovelace resource. The WS command and the static route for the JS bundle are
registered in `async_setup` instead, once per HA run: neither can be
unregistered, and re-registering the route on an entry reload made aiohttp
raise "method GET is already registered", failing setup (`tests/
test_init.py` reloads to guard this). The template path and
`globals` live entirely in the *dashboard's own YAML*
(`strategy.template`, `strategy.globals`) — and the backend reads them
from the dashboard's **saved** config, never from the WS request (see
"Request trust boundary" below). This was a deliberate
simplification decided mid-project — earlier design notes (in the project
plan file, not checked into this repo) explored one-config-entry-per-
dashboard with auto-provisioned Lovelace dashboards; that was dropped in
favor of the user hand-pasting a small `strategy:` stub into a dashboard they
create themselves.

### Request trust boundary (`saved_strategy.py`) — security-critical

`jinjaboard/render` is callable by any authenticated user, so the request
must not decide what gets rendered. It carries only `dashboard` (the panel
URL, from `hass.panelUrl`; `"lovelace"`/absent = default dashboard),
`strategy`, and `client`. `strategy` is a **lookup key**, not input:
Lovelace calls `generate(config, hass)` without saying which view/section
`config` came from, so the config itself is the only possible identifier.
The backend loads that dashboard's saved config
(`hass.data[LOVELACE_DATA].dashboards`, tried as `"lovelace"` then `None`
for the default one — newer HA can migrate it to a real `"lovelace"`
storage dashboard), collects every `custom:jinjaboard` strategy (dashboard,
`views[]`, `views[].sections[]`; `{type, options}` flattened like the
frontend's `cleanLegacyStrategyConfig`), and renders only an exact match
(compared as canonical JSON), using the *saved* copy's `template`/`globals`/
`macros`/`debug`. A `require_admin` panel rejects non-admins with the same
`strategy_not_found` as a missing dashboard. `client` (`jjb.client`) is the
only request field a template ever sees. Accepted consequences: unsaved
editor changes don't render until saved, and a jinjaboard strategy emitted
*by* a render isn't in any saved config, so it's rejected. Verified live
(Playwright, real HA) for dashboard, view and section strategies.

### Strategy config shape: flat, not `options`-wrapped

`src/strategy-dashboard.ts` reads `config.template` / `config.globals`
directly off the strategy config — **not** `config.options.template`. This
is not a stylistic choice: home-assistant-frontend's
`cleanLegacyStrategyConfig` (in `strategies/legacy-strategy.ts`) treats any
strategy config shaped as exactly `{type, options}` as a "legacy" config and
silently flattens `options` onto the top level before calling `generate()`.
Since our dashboard YAML is always `{type: custom:jinjaboard, options: {...}}`
when authored the "obvious" way, it always matches that legacy shape.
Writing an `options`-nested reader here is a real bug, not just noise —
it happened once already and produced a confusing "always falls into the
missing-template error path" failure with no exception thrown.

### Frontend resource registration: not `add_extra_js_url`

`frontend.py` registers the built JS bundle as a **Lovelace resource**
(reaching into `hass.data[LOVELACE_DATA].resources`, a
`ResourceStorageCollection`) rather than via the more commonly-documented
`homeassistant.components.frontend.add_extra_js_url`. This was a deliberate,
tested fix, not an oversight: `add_extra_js_url` embeds a classic
`<script>import(url)</script>` tag in server-rendered HTML, and that dynamic
import is **unreliable in Firefox** — reproduced deterministically with
Playwright, root-caused against home-assistant-frontend's actual source
(`strategies/get-strategy.ts`'s `MAX_WAIT_STRATEGY_LOAD = 5000` /
`customElements.whenDefined` race, `common/dom/load_resource.ts`'s
`loadModule()`), and confirmed fixed by switching to the Lovelace-resources
path in both Chrome and Firefox, fresh-tab and same-tab-renavigation. If
`add_extra_js_url` ever looks like a tempting simplification here, it isn't
— the reasoning above is the whole record, so read it before changing this.

Reaching into `hass.data[LOVELACE_DATA]` is not a published third-party
integration API (confirmed: no other core component touches it) — this is a
known, accepted risk, wrapped in a broad try/except that logs actionable
manual-fallback instructions rather than crashing `async_setup_entry` if the
internal shape ever changes on a core upgrade. `manifest.json` depends on
`lovelace` specifically so this data structure exists by the time our
`async_setup_entry` runs.

### Includes (`includes.py`)

`!include`/`!include_dir_list`/`!include_dir_named`/`!include_dir_merge_list`/
`!include_dir_merge_named` mirror Home Assistant's own config-splitting tags,
but each included file is its own Jinja template (rendered with `strict=True`
like the root), not static YAML — resolved recursively, not via text
splicing, so each file's own line numbers stay meaningful in error messages.

**Why a private `yaml.SafeLoader` subclass, never
`homeassistant.util.yaml.loader.parse_yaml`:** that function delegates to
`annotatedyaml`, whose real `!include`/`!include_dir_*`/`!secret`/`!env_var`
constructors are registered **globally** on the `FastSafeLoader`/
`PythonSafeLoader` classes it also uses internally for HA's own
`configuration.yaml`. Parsing our *rendered* template output with it — the
obvious thing to do, and what this project did before includes existed — let
a bare `!include ../../../../../../etc/hostname` in a template's rendered
output silently read arbitrary files outside `config_dir` (confirmed live;
`path_guard` never even ran). `includes._JinjaboardYamlLoader` registers its
own five constructors on a standalone subclass instead, so parsing our
rendered output can never trigger HA's real include machinery; any other
stray `!tag` falls through to PyYAML's normal "could not determine a
constructor" error (`yaml_parse_error`) rather than doing something silently
wrong.

**Path resolution**: relative to the *including file's own directory*
(`path_guard.resolve_config_path`'s `base_dir` param), matching real HA's
`!include` — not always relative to `config_dir` root like the top-level
`strategy.template` path is. Still always re-confined to stay under
`config_dir` regardless of `base_dir`.

**Tag provenance (`tag_guard.py`) — security-critical:** only include tags
written *literally* in a template/macro file are honored. Rendered text is
YAML-parsed *after* Jinja splices expression output in, so without this any
user (`jinjaboard/render` isn't admin-gated, and `globals`/`client` are
request-supplied) could turn `title: {{ jjb.globals.title }}` into
`title: !include ../.storage/auth` and read HA's refresh tokens. Per render
(`render_scope()` in `render_template`), literal `!include*` in file sources
is rewritten to `!jjb-<nonce>-include*` before Jinja runs
(`_render_and_parse`, `_compile_macro_module` — never `_render_jinja`, which
also renders untrusted `globals:` values); the loader resolves only that
form, and a plain `!include` reaching it is rejected as `template_error`.
`restore_tags` undoes the rewrite for scalars, `debug:` raw text, and YAML
error previews. Defense in depth: include targets may never be
`secrets.yaml` or under a dot-path (`path_guard.is_sensitive_path`), since
an include's *path* may still legitimately come from an expression. Checked
per file in `includes._render_included_file` (the choke point all five tags
go through, so folder includes can't skip it — they once could), and
applied even inside an authorized folder, including a whole-config-dir
entry.

**Alias expansion (`_check_expanded_size`) — security-critical:** expression
output can also carry YAML anchors/aliases, which parse to *shared* objects
and only blow up when JSON-encoded ("billion laughs": ~300 chars of
`jjb.client.user_agent` → millions of items). `render_template` counts the
fully expanded result (memoized by `id()`, linear) and raises
`template_error` above `MAX_RESULT_NODES` or on a recursive alias.

**Variables**: an included file automatically inherits whatever `jjb.inc`
vars the file that included it had (like Jinja's own `{% include %}` "with
context"), with an optional mapping form —
`!include {path: x.yaml.j2, vars: {area_id: kitchen}}` — to layer on
extra/overriding vars for that one include and everything nested under it.
The dashboard's own top-level `globals:` (`jjb.globals`) reach every
included file unchanged regardless of nesting depth — they're threaded
through as a separate value from `jjb.inc` and never merged with it, so a
`vars:` override can never shadow a `jjb.globals` entry of the same name.

**Cycle/depth guard**: `includes.py` threads a list of resolved absolute
paths through every recursive call; a path already on the list raises
`template_error` with the full chain, as does exceeding `MAX_INCLUDE_DEPTH`
(20) — a coarse backstop, not a resource-limit story, consistent with there
being no render-timeout guard yet either.

**Directory includes are recursive** (`os.walk`, dotfiles/dot-dirs skipped)
and match `*.yaml`/`*.yml`/`*.yaml.j2`/`*.yml.j2` — real HA's directory
includes only match `*.yaml`; the two Jinja-extension patterns were added to
fit this project's convention. `!include_dir_named`'s dict key strips the
*full* recognized template extension (`kitchen.yaml.j2` → `kitchen`), not
just the last `.`-segment like real HA's single `os.path.splitext`.

### Error codes

WS errors use a fixed set of codes (`strategy_not_found`,
`invalid_strategy`, `path_missing`, `path_traversal`,
`template_not_authorized`, `include_not_found`, `globals_error`,
`template_error`, `yaml_parse_error`), sent via `connection.send_error`, so
the frontend can branch and show a specific message instead of a blank
dashboard. Keep `websocket.py`'s `send_error` calls and `src/types.ts`'s
`JinjaboardErrorCode` union in sync by hand. Any other code (HA's own
`unknown_error`, or `timeout` for a `TimeoutError` escaping the handler —
see `websocket_api/connection.py`'s `async_handle_exception`) gets the
frontend's generic error card. There's no render-timeout guard yet; when one
is added, give it a code here and an entry in `ERROR_PRESENTATIONS`.

### Debug envelope: a conditional response shape

The saved strategy config accepts one more optional flat field, `debug:
boolean | str | [str]` (validated by `saved_strategy.SAVED_STRATEGY_SCHEMA`,
mirrored in `src/types.ts`'s `StrategyConfig`). Unlike the others, it changes the **response** shape
conditionally: `connection.send_result` sends the bare parsed config
exactly as before when `debug` is absent/falsy, but `{"config": <parsed
config>, "debug": {duration_ms, root_path, raw_texts, include_vars,
origins}}` when it
was honored — so `src/strategy-common.ts`'s `createStrategyGenerate` must
runtime-check the actual response shape (`isDebugEnvelope`) rather than
assume the wrapped shape just because it asked for one. That's necessary
because `debug` only actually activates for an **admin** connection
(`connection.user.is_admin`, the same field already used for
`jjb.user.is_admin` — checked directly in `websocket.py`, not threaded
through template rendering) — a non-admin's truthy `debug` is treated as
absent end-to-end: the bare shape is returned, and the backend skips
collecting the raw text/timing/origin data entirely for that request
rather than only skipping sending it. The frontend never enforces this
itself (it can't reliably know the current user's admin status up front,
and the backend is the only real enforcement boundary either way) — it
just logs whenever the backend's response comes back wrapped.

`root_path`/`raw_texts` are collected by an optional
`debug_trace: dict | None` mutable accumulator on the `RenderContext`,
carried through the existing recursive render chain (`render_template` → `_render_and_parse` →
`includes.parse_with_includes` → `_JinjaboardYamlLoader` →
`_render_included_file`, and back into `_render_and_parse` for each
nested `!include`) rather than changing any function's return type —
`None` (the default) collects nothing, at zero cost to the many existing
direct callers of `render_template` in `tests/` that don't pass it.
`raw_texts` keys **every** touched file's raw (post-Jinja, pre-YAML-parse)
text by its config-dir-relative display path, root included — not just
the root's, unlike the feature's first iteration — since `_render_and_parse`
computes this `raw` text on every recursive call already, root and every
nested include alike; only discarding it for non-root calls was ever a
choice, not a limitation. The root call is told apart from a nested one by
checking whether `"root_path"` is already present in the trace dict at
entry, since the root always sets it (once) before any nested include gets
parsed.

`include_vars` is collected at the same point as `raw_texts` (same
`_render_and_parse` call, keyed the same way) — it's the *effective*
`inc_vars` param already threaded through every call for `jjb.inc`, kept
in the trace whenever it's non-empty. "Effective" matters here: `inc_vars`
is whatever `_render_included_file` layered on top of what it itself
inherited (see the "Includes" section below), so a grandchild `!include`
with no `vars:` of its own still shows its ancestor's — this is exactly
what `jjb.inc` resolves to inside that file, not just what was written at
that one include line, which is the more useful thing to show alongside
that file's raw text in the `debug:` console output. Root is never a key
here since `render_template` always calls `_render_and_parse` with
`inc_vars=None` for the root.

**`origins`: attributing a parsed-result path back to its source file.**
The parsed result and the raw text serve different purposes — the parsed
result is the *final* structure after every `!include` is resolved and
spliced in, so a `debug` output path like `"views.2.cards.0"` only tells
you which file to show raw text for if something maps that path back to a
source file. `websocket.py`'s `_walk_origins` builds that map by walking
the final `result` (still live Python objects, before JSON serialization —
this only works pre-serialization, since it depends on object identity)
and checking, at every dict/list node, whether `id(node)` is a key in
`debug_trace["origin_by_id"]`. That map is populated in
`includes.py::_render_included_file` — the single choke point all five
`!include*` tag constructors funnel through — tagging each include's
resolved `dict`/`list` value (scalars are skipped: CPython interns small
ints/bools/short strings, so tagging one by `id()` risks a false-positive
match against an unrelated equal value elsewhere in the tree) with its own
display path. Object identity survives being placed into a new outer
container (`!include_dir_list`/`_named` build a new list/dict around each
file's already-tagged return value without copying it), so this one tagging
point covers every include form; `!include_dir_merge_list`/`_merge_named`
intentionally break identity at the "whole file" level (multiple files'
content is deliberately flattened into one new container) but nested
values one level down keep their own tagged identity, so lookups still
resolve correctly at that depth. Critically, `_render_included_file` tags
with a config-dir-relative display path recomputed the same way
`_render_and_parse`'s `raw_texts` key is (a small duplicated helper,
`includes._display_path` — not imported from `template_engine.py`, to
avoid a circular import, since that module already imports from this one)
— **not** the raw `!include` tag argument, which is relative to the
*including* file's own directory (matching real HA `!include` semantics)
and can differ from the config-dir-relative path once nesting is involved.
Tagging with the wrong one would silently break every `origins` lookup,
since `src/strategy-common.ts`'s `resolveOrigin` (walks a requested path's
prefixes from longest to shortest against `origins`, falling back to
`root_path` if nothing matches) needs an `origins` value that's a real key
into `raw_texts`.

**Debugging a specific file directly, without a dot-path.** `debug`'s
string/list entries are classified purely client-side, in `src/strategy-
common.ts`'s `splitDebugOption`: an entry that's an *exact key* in the
response's own `raw_texts` is a "file selector" (shown directly, no path
resolution), anything else is a "path selector" (resolved via
`resolveOrigin` like before). This needed **no backend or wire-format
change at all** — the backend has never interpreted `debug`'s string
content, only its truthiness (`bool(msg.get("debug"))`), so every field a
file selector needs (`raw_texts`, `include_vars`) was already being sent.
A `debug` value made entirely of file selectors leaves the parsed `Result`
unfiltered (same as `debug: true`'s), rather than attempting to narrow it
to some subtree — a file's content isn't guaranteed to correspond to
exactly one subtree of the result (it might appear more than once, or lose
separate identity past an `!include_dir_merge_*` boundary, per the
`origins` limitations above), so there's nothing more specific to show
that's guaranteed correct. `Result` only narrows using whichever path
selectors are present in a (possibly mixed) `debug` list; raw output is
shown for the union of both kinds.

### Template allowlist (`template_allowlist.py`)

`path_guard.py` (above) is a traversal *guard* — it confines paths to
`config_dir`, but doesn't say which of those paths an admin actually
trusts. `template_allowlist.py` adds that layer: an admin-managed list,
stored in the (single) config entry's `options` under
`CONF_ALLOWED_TEMPLATES` and edited via `config_flow.py`'s
`JinjaboardOptionsFlowHandler` (Settings → Devices & Services → JinjaBoard
→ Configure → Add/Remove/View), of files and directory-prefixes JinjaBoard
may read — **every** file: the top-level `template:`, a `globals:` file
path (`globals_file.py`), each `macros:` entry (`macros.py`), and every
file an `!include`/`!include_dir_*` reaches (`includes.py`). The check itself (`is_path_authorized`, resolved-`Path`-based, not
string-based, so `.`/`..` and directory-prefix matching via
`Path.is_relative_to` — not a string `startswith`, so a `dashboards` entry
must not match `dashboards-backup/...` — are handled consistently with the
rest of the path-resolution code) is a single function shared by every
call site. For `template:` it's called directly in
`websocket.py::handle_render` right after `resolve_config_path`, before the
file is read — a boolean check with an early `connection.send_error`. For
`globals:`/`macros:`/includes it's called deeper in the render pipeline,
off the event loop (`globals_file.resolve_global_vars` /
`macros.build_macro_namespace` / `includes._render_included_file`), so a
failed check there raises
`JinjaboardNotAuthorizedError` instead, caught by `websocket.py` and mapped
to the same `template_not_authorized` WS error code — `str(err)` names
which kind of path failed.

**Deliberately secure-by-default**: an empty allowlist rejects every
render, including immediately after a fresh install or upgrade — this is a
breaking-by-design choice (confirmed with the requester), not an oversight;
the admin must populate the list before any dashboard using this
integration will render.

**Includes are checked too** (earlier versions only checked
`template:`/`globals:`/`macros:` and left everything `!include`d
unrestricted). One rule — "every file read is on the list" — instead of a
top-level-only exception, and it confines an include whose path comes from
an expression (`!include {{ ... }}`) to what the admin chose. A folder entry
covers everything under it, so a template's helper files living next to it
need no extra entries. `macros:`'s directory form needs no per-file check
for the same reason: every file `find_template_files` finds is under the
already-authorized folder.

**Whole-config-dir entry → Repairs warning, not a block.** A folder entry
resolving to `config_dir` itself (`""`, `"."`, ...) works but lets any
template read any YAML in the config, so
`template_allowlist.async_update_allowlist_issue` keeps a non-fixable
`WARNING` issue (`whole_config_dir_authorized`, text in
`translations/en.json`'s `issues`) in the issue registry while one exists.
Re-evaluated in `async_setup_entry` and by an options update listener;
deleted on unload. `secrets.yaml`/dot-paths stay blocked regardless (see
"Tag provenance" above).

**Add-time validation is path-confinement only** (reuses
`resolve_config_path`, same as the render-time check) — deliberately *not*
also requiring the file to exist on disk, so an admin can pre-declare a
path for a template they'll create afterward, matching the file-doesn't-
need-to-exist-yet nature of admin-driven config in general.

Because enforcement is secure-by-default, `tests/conftest.py`'s shared
`config_entry` fixture authorizes the whole config directory (a single
`{"path": "", "is_dir": True}` entry — `resolve_config_path(hass, "")`
resolves to `config_dir` itself) so the large majority of tests that exist
to test rendering/includes/macros/globals, not the allowlist itself, don't
each need their own allowlist wiring — this also covers `globals:`,
`macros:` and `!include`d files (`tests/test_includes.py` applies it to
every test via `pytestmark`). It does raise the Repairs warning, harmlessly.
Tests that exercise the allowlist directly (`tests/test_template_
allowlist.py`, the allowlist-specific cases in `tests/test_websocket.py`
and `tests/test_macros.py`, `tests/test_globals_file.py`, and `tests/
test_config_flow.py`'s options-flow tests) build their own narrower
`MockConfigEntry` instead of using that fixture.
