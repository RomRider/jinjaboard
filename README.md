# JinjaBoard <!-- omit from toc -->

Author Home Assistant Lovelace dashboards as **YAML files with embedded
Jinja2**, rendered live by Home Assistant's own template engine — the same
one used by automations (`states()`, `areas()`, `devices()`, `labels()`, and
everything else) — and displayed through a custom Lovelace dashboard
strategy.

It's similar in spirit to
[`hass-lovelace_gen`](https://github.com/thomasloven/hass-lovelace_gen), but
differs in these key ways:

- **Home Assistant's template engine.** JinjaBoard renders templates through
  Home Assistant's own
  [template engine](https://www.home-assistant.io/docs/templating/), so
  anything you can do in an automation template works here too.
- **Template-driven dashboard generation.** Your dashboard is rendered from
  YAML + Jinja templates through Home Assistant, so you can build dynamic
  dashboards from your existing entities, areas, devices, and labels.
- **Dashboard, view, and section strategies.** JinjaBoard supports Lovelace
  dashboard, view, and section strategies.

A dashboard is just a loop over whatever Home Assistant already knows about
your house, so it stops needing maintenance every time you add a device.
A few things people build with it (full versions in
[Real-world examples](#real-world-examples)):

- A room-by-room view that grows on its own — add a light, it appears next
  time you open the dashboard.
- A "needs attention" view collecting every low battery and unavailable
  entity in one place.
- A curated view driven by entity labels, re-organized from Home Assistant's
  UI instead of hand-edited YAML.

## TOC <!-- omit from toc -->

- [Installation](#installation)
- [Usage](#usage)
  - [Authorizing template files](#authorizing-template-files)
  - [1. Write a template](#1-write-a-template)
  - [2. Create a dashboard that uses it](#2-create-a-dashboard-that-uses-it)
  - [3. Use it as a view strategy](#3-use-it-as-a-view-strategy)
  - [4. Use it as a section strategy](#4-use-it-as-a-section-strategy)
  - [Keeping a card's own live templating](#keeping-a-cards-own-live-templating)
  - [Splitting a dashboard across files](#splitting-a-dashboard-across-files)
  - [Macros](#macros)
  - [Who's viewing: `jjb.user` and `jjb.client`](#whos-viewing-jjbuser-and-jjbclient)
  - [Debugging a template: `debug:`](#debugging-a-template-debug)
- [Real-world examples](#real-world-examples)
- [Migrating from lovelace\_gen](#migrating-from-lovelace_gen)
- [Error handling](#error-handling)
- [Development](#development)
  - [Tests](#tests)
  - [Releases](#releases)

## Installation

Via [HACS](https://hacs.xyz/): add this repository as a custom repository
(category: Integration), then install "JinjaBoard".

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RomRider&repository=jinjaboard&category=integration)

After installing, go to **Settings → Devices & Services → Add Integration**
and add **JinjaBoard**. Only one instance is needed per Home Assistant
install. Before any dashboard will render, an admin needs to authorize its
template file — see [Authorizing template files](#authorizing-template-files)
below.

## Usage

### Authorizing template files

An admin must explicitly authorize every file that's allowed to be used as
a top-level `template:` (a dashboard, view, or section strategy's entry
point), a `globals:` file path, or a `macros:` entry — nothing renders until
it's on this list, including right after installing or upgrading. Manage it
from **Settings → Devices & Services → JinjaBoard → Configure**:

- **Add a file or folder** — path is relative to the Home Assistant config
  directory, same as `template:` itself. Toggle "Folder" to authorize every
  file recursively under that directory instead of a single file.
- **Remove a file or folder**
- **View authorized files**

Using an unauthorized file as a `template:`, `globals:`, or `macros:` entry
shows a `template_not_authorized` error card instead of rendering (see
[Error handling](#error-handling)).

This only applies to those three dashboard-author-controlled entry points.
Files they reach through `!include`/`!include_dir_*` are **not** checked
separately against this list — once a template is authorized, its includes
continue to work normally and remain confined to the config directory.

### 1. Write a template

Templates are plain YAML files with Jinja mixed in, living anywhere under
your Home Assistant config directory (`/config`). For example,
`/config/jinjaboard/home.yaml`:

```yaml
views:
  - title: Home
    cards:
      {% for a in areas() %}
      - type: heading
        heading: {{ area_name(a) }}
      {% for entity_id in area_entities(a) if entity_id.startswith("light.") %}
      - type: tile
        entity: {{ entity_id }}
      {% endfor %}
      {% endfor %}
```

The rendered output is parsed as YAML, so ordinary YAML indentation rules
apply around any `{% for %}` / `{% if %}` blocks. The
[`yaml-jinja-highlight`](https://marketplace.visualstudio.com/items?itemName=samuelcolvin.jinjahtml)
VS Code extension is a good companion for editing these.

> [!NOTE]
> This README names templates `.yaml` throughout for readability, but the
> extension is just a convention — any path works as a `template:`,
> `!include`, or `macros:` target. Naming a file `.yaml.j2` (or `.yml.j2`)
> instead works identically, and has the extra benefit that editors like VS
> Code recognize the `.j2` suffix automatically and apply Jinja+YAML syntax
> highlighting without extra per-project configuration.

A whole-line comment (`#` as the first non-whitespace character) is safe to
use for commenting out Jinja you don't want evaluated, e.g.
`# - !include cards/lights.yaml` or `# {{ some_var }}`. This doesn't apply
to a trailing `key: value  # comment`, and it never touches a markdown card's
`content: |` block, so a literal `# Heading` there is left alone.

### 2. Create a dashboard that uses it

Go to **Settings → Dashboards → Add Dashboard**, give it a name, then open it
and switch to **Edit in YAML** (top-right pencil menu). Replace the content
with:

```yaml
strategy:
  type: custom:jinjaboard
  template: jinjaboard/home.yaml
  globals:
    some_var: 123
```

- `template` is a path to your file, relative to the Home Assistant config
  directory (`/config`).
- `globals` (optional) are made available in the template under
  `jjb.globals` — `some_var` above is read as `{{ jjb.globals.some_var }}`,
  not `{{ some_var }}`. This keeps your variables from accidentally clashing
  with Home Assistant's own built-in template variables (`states`, `now`,
  `area_id`, ...).

  A global's _value_ can itself contain Jinja (`{{ }}` / `{% %}`) — e.g.
  `some_var: "{{ 1 + 2 }}"` — which is rendered before it's exposed as
  `jjb.globals.some_var`. Inside that Jinja you get `jjb.user`/`jjb.client`
  (see below) and Home Assistant's own built-in template functions
  (`states()`, `now()`, `area_id()`, ...), but not `jjb.globals` itself (a
  value can't reference the very globals mapping it's part of — this
  raises `template_error`) and not `jjb.inc`/`jjb.macros` (neither exists
  yet at this point in rendering). This applies identically whether
  `globals` is written inline here or loaded from a separate file, below.

  Instead of a mapping, `globals` can also be a string — a path to a
  separate YAML file (relative to the config directory), which is convenient
  if several dashboards should share the same globals, or if you'd rather
  not keep them inline in a UI-created dashboard's raw config editor:

  ```yaml
  strategy:
    type: custom:jinjaboard
    template: jinjaboard/home.yaml
    globals: jinjaboard/globals.yaml
  ```

  The globals file's own _structure_ is plain YAML — parsed as-is, never
  run through Jinja as a whole, so it can't use `!include`/`!include_dir_*`
  and its top level must be a mapping. Its _values_, however, are
  Jinja-rendered exactly like inline `globals:` values are (see above).
  Like `template` and `macros:`, a globals file path is checked against
  JinjaBoard's [authorized files list](#authorizing-template-files) before
  it's read.

Save, and the dashboard renders your template's output. Re-opening the
dashboard (or reloading the page) re-renders it — JinjaBoard doesn't
re-render on every entity state change, only on demand.

> [!TIP]
> If you manage dashboards as files (`mode: yaml` in `configuration.yaml`'s
> `lovelace: dashboards:` block) instead of through the UI, the dashboard
> file itself is just the same `strategy:` block above — the whole file's
> content, not wrapped in anything else:
>
> ```yaml
> # configuration.yaml
> lovelace:
>   dashboards:
>     my-dashboard:
>       mode: yaml
>       filename: dashboards/my-dashboard.yaml
>       title: My Dashboard
> ```
>
> ```yaml
> # dashboards/my-dashboard.yaml
> strategy:
>   type: custom:jinjaboard
>   template: jinjaboard/home.yaml
>   globals:
>     some_var: 123
> ```

### 3. Use it as a view strategy

A `strategy:` can also be attached to a single view instead of the whole
dashboard — useful when only one view in an otherwise hand-authored
dashboard needs templating:

```yaml
views:
  - title: Lights
    strategy:
      type: custom:jinjaboard
      template: jinjaboard/lights_view.yaml
      globals:
        some_var: 123
  - title: A normal, non-templated view
    cards:
      - type: markdown
        content: Nothing fancy here.
```

The template's rendered output replaces the view's own content (typically a
`cards:` list). Other view-level keys (`title`, `path`, `icon`, ...) are kept
unless your render's output sets them too. If this one view fails to render,
only that view shows an error — the rest of the dashboard is unaffected.

### 4. Use it as a section strategy

Inside a `type: sections` view, an individual section can likewise be
templated instead of the whole view:

```yaml
views:
  - title: Home
    type: sections
    sections:
      - type: grid
        cards:
          - type: markdown
            content: A normal, non-templated section.
      - column_span: 2
        strategy:
          type: custom:jinjaboard
          template: jinjaboard/climate_section.yaml
          globals:
            some_var: 123
```

Same behavior as the view strategy, one level down: a render failure only
shows an error card in that one section.

### Keeping a card's own live templating

Cards with native runtime templating — the markdown card's `content`, the
template card, tile card features — should have their Jinja stay _live_,
evaluated by the card itself rather than baked in when JinjaBoard renders.
Wrap those blocks in Jinja's own `{% raw %}...{% endraw %}` tag so JinjaBoard
leaves them untouched:

```yaml
- type: markdown
  content: >
    {% raw %}
    The kitchen light is {{ states('light.kitchen') }}.
    {% endraw %}
```

The literal `{{ }}` text ends up in the rendered dashboard config, and the
markdown card evaluates it live itself.

### Splitting a dashboard across files

JinjaBoard supports the same five tags as [Home Assistant's own config
splitting](https://www.home-assistant.io/docs/configuration/splitting_configuration/):
`!include`, `!include_dir_list`, `!include_dir_named`,
`!include_dir_merge_list`, `!include_dir_merge_named`. Unlike a plain HA
config file, an included file can itself contain Jinja, and includes can
nest arbitrarily deep.

```yaml
views:
  - title: Home
    cards:
      - !include cards/header.yaml
      - !include_dir_list cards/lights
  - title: Named example
    cards: !include_dir_merge_list cards/climate
```

A few things worth knowing:

- **Paths are relative to the including file**, not the root template —
  `cards/header.yaml` inside `home.yaml` resolves next to `home.yaml`
  itself, matching real HA's `!include`.
- **`vars:` are inherited separately from `globals:`.** An included file
  automatically sees whatever `vars:` the file that included it can see,
  exposed under `jjb.inc` (not `jjb.globals`). To pass something extra (or
  override a value for just that one include and everything nested under
  it), use the mapping form instead of a bare path:

  ```yaml
  - !include { path: cards/light.yaml, vars: { area_id: kitchen } }
  ```

  Or if you prefer the block style:

  ```yaml
  - !include
    path: cards/light.yaml
    vars:
      area_id: kitchen
  ```

  `cards/light.yaml` reads this as `{{ jjb.inc.area_id }}` — the
  dashboard's own `globals:` (`jjb.globals`) stay visible alongside it.

- **Directory includes are recursive** and match `*.yaml`, `*.yml`,
  `*.yaml.j2`, and `*.yml.j2` (dotfiles and dot-directories are skipped). A
  plain `.yaml` file with no Jinja in it just renders unchanged, so static
  and templated snippets can live side by side.
- **`!include_dir_named`'s key** is the filename with its template extension
  stripped, e.g. `kitchen.yaml.j2` → `kitchen`.
- Circular includes and excessively deep include chains fail with a clear
  error naming the chain, rather than hanging or crashing.
- **Home Assistant caps a single template's rendered output at 256 KiB**
  (`homeassistant.helpers.template.MAX_TEMPLATE_OUTPUT`) — exceeding it
  raises a `template_error`. This applies per file, not per dashboard: the
  root template and every `!include`d file are rendered independently, so
  a large dashboard built from many smaller included files has no overall
  size limit. If you hit this, it usually means one file has an inline
  `{% for %}` loop generating too much — split that loop's output across
  multiple files with `!include_dir_list`/`!include_dir_merge_list`
  instead of generating it all inline in one place.

### Macros

Jinja's own `{% macro %}...{% endmacro %}` works out of the box, within a
single file — root template or one `!include`d file:

```yaml
{% macro light_tile(entity_id) %}
type: tile
entity: {{ entity_id }}
{% endmacro %}
views:
  - title: Home
    cards:
      {{ light_tile('light.kitchen') }}
```

To reuse a macro **across files**, declare it under the strategy's `macros:`
key — a list of files and/or directories, resolved relative to the Home
Assistant config directory (like `template`, not like `!include`):

```yaml
strategy:
  type: custom:jinjaboard
  template: jinjaboard/home.yaml
  macros:
    - jinjaboard/macros/common.yaml # a single file
    - jinjaboard/macros/kitchen/ # or a whole directory
```

Every macro from every declared file is callable directly as
`jjb.macros.<macro>(...)` — flattened across files, so which file a macro
happens to live in doesn't matter to how it's called; a directory entry is
walked recursively (same as `!include_dir_named`), and every macro from
every matched file lands in the same flat `jjb.macros`. Given
`jinjaboard/macros/common.yaml`:

```yaml
{% macro light_tile(entity_id) %}
type: tile
entity: {{ entity_id }}
{% endmacro %}
```

any file in the render tree — the root template or any `!include`d file —
can call it:

```yaml
views:
  - title: Home
    cards: { { jjb.macros.light_tile('light.kitchen') } }
```

A few things worth knowing:

- **A macro's multi-line output is automatically reindented to its call
  site.** A macro body is always written starting at column 0 — it has no
  call site of its own — but when a standalone `{{ ... }}` line like the
  ones above calls it, every line of the result after the first is
  reindented to line up under that call site, so it nests into the
  surrounding YAML correctly regardless of how deep `cards:` happens to be
  at the call site. This only applies to a line that's _entirely_ one
  expression (an optional prefix like `- `, then `{{ ... }}`, then nothing
  but whitespace) — a line mixing literal text and expressions, e.g.
  `content: "Room: {{ a }}, {{ b }}"`, is unaffected, same as always.
- **A macro file only sees `jjb.globals`, never `jjb.inc`.** Macro files are
  compiled once, up front, before any `!include` is walked, so there's no
  tree position to give it an `jjb.inc` value for — referencing
  `jjb.inc.<name>` inside a macro body raises `template_error`.
- **Two declared files defining a macro of the same name is an error**, not
  a silent shadow — rename one of the macros rather than relying on entry
  order. Filenames themselves never collide (they're not part of
  `jjb.macros`'s namespace), only the macro names inside them.
- A missing macro file or directory surfaces the same `include_not_found`
  error as a missing `!include` target.
- Each declared `macros:` entry must be on the [authorized files
  list](#authorizing-template-files), same as `template:` — an unauthorized
  entry shows `template_not_authorized`. Files discovered inside an
  authorized _directory_ entry aren't separately checked.

### Who's viewing: `jjb.user` and `jjb.client`

Every render also gets two more sub-namespaces, both constant across the
whole render tree (like `jjb.globals`/`jjb.macros` — not per-`!include` like
`jjb.inc`), available in the root template, every `!include`d file, and
every macro body. Nothing needs to be declared in `strategy:` to use them.

- **`jjb.user`** — the identity of whoever is viewing the dashboard, as
  Home Assistant's own authentication already knows it:
  `jjb.user.name`, `jjb.user.id`, `jjb.user.is_admin`,
  `jjb.user.is_owner`. This comes entirely from the authenticated
  WebSocket connection the render request arrived on — there's nothing to
  configure, and no way for the frontend to override it. Trustworthy
  enough to gate content on, e.g.:

  ```yaml
  {% if jjb.user.is_admin %}
  - type: tile
    entity: update.home_assistant_core_update
  {% endif %}
  ```

- **`jjb.client`** — best-effort information about the browser rendering
  the dashboard, gathered by the frontend itself and sent along with the
  render request: `jjb.client.user_agent`, `jjb.client.viewport.width` /
  `jjb.client.viewport.height`, `jjb.client.language`,
  `jjb.client.is_dark_theme`, and `jjb.client.browser_mod_id` (only present
  if the [`browser_mod`](https://github.com/thomasloven/hass-browser_mod)
  custom integration is installed in the browser viewing the dashboard).
  **Unlike `jjb.user`, none of this is verified** — it's exactly what the
  browser reported at the moment it asked for the render, so treat it as a
  layout hint, not an authorization check:

  ```yaml
  {% if jjb.client.viewport.width | default(1024) < 600 %}
  - type: grid
    columns: 1
    cards: {{ light_tiles }}
  {% else %}
  - type: grid
    columns: 3
    cards: {{ light_tiles }}
  {% endif %}
  ```

  Any field can be missing (e.g. no `browser_mod` installed, or a very old
  frontend build) — use Jinja's `| default(...)` filter, same as any other
  optional value, rather than assuming it's always set.

### Debugging a template: `debug:`

Add `debug: true` to any dashboard/view/section's `strategy:` stanza and,
the next time that strategy renders, the browser's JS console logs the
render result in a collapsed group prefixed `Jinjaboard:` — the parsed
config, the render duration, and the raw (post-Jinja, pre-YAML) output of
every file the render touched, root **and** every `!include`/
`!include_dir_*` it pulled in, each in its own nested collapsed group.

```yaml
strategy:
  type: custom:jinjaboard
  template: dashboards/home.yaml.j2
  debug: true
```

Set `debug` to a dot-separated path instead of `true` to narrow the logged
_parsed result_ to one subtree, **and** narrow the raw output shown to just
the file that subtree actually came from — useful once a dashboard has
grown large enough, or split across enough included files, that dumping
everything is unwieldy. Numeric segments index into a list, and a list of
paths logs each one separately:

```yaml
strategy:
  type: custom:jinjaboard
  template: dashboards/home.yaml.j2
  debug:
    - "views.2.cards.0" # only this one card's config + source file is logged
    - "views.0.cards.1"
```

If a selected path's content lives directly in the root template rather
than an `!include`d file, the root's raw output is shown instead — there's
always a fallback, never an empty result.

**Debugging a specific included file directly.** Finding a dot-path just
to look at one `!include`d file's raw output is often more work than
necessary — `debug` also accepts one of the exact file-path labels already
shown as `Raw template output: <path>` in a `debug: true` run (or a list of
several, to inspect more than one at once), letting you jump straight to
that file's raw output (and its `Vars:`, if it has any) by name, without
ever looking at the parsed result's structure:

```yaml
strategy:
  type: custom:jinjaboard
  template: dashboards/home.yaml.j2
  debug:
    - "cards_dir/kitchen.yaml.j2"
    - "cards_dir/living.yaml.j2"
```

In this mode the parsed `Result` is shown **in full, unfiltered** — a file
selector doesn't narrow it, since a file's content doesn't always
correspond to one single subtree of the output (it might appear more than
once, or not be separately identifiable at all past an
`!include_dir_merge_*` boundary). A `debug` list can freely mix file
selectors with dot-path selectors; `Result` narrows using only whichever
dot-paths are present, while raw output is shown for every file either
kind of entry resolves to.

If an `!include`d file's raw output group is shown and that include used
`vars:` (`!include {path: ..., vars: {...}}`), a `Vars:` entry is logged
right alongside its raw text — the _effective_ vars, i.e. exactly what
`jjb.inc` resolves to inside that file, including anything inherited from
an ancestor include's own `vars:` if this one didn't set its own. The root
never has one, since it never has `!include ... vars:` of its own.

Two edge cases are worth knowing about:

- A file `!include`d whose entire content is a single bare value (e.g. just
  a string or number, not a mapping/list) can't be matched back to a
  specific path in the parsed result, so a `debug` path pointing at it
  falls back to showing the root's raw output instead of that file's.
- If the exact same file is `!include`d more than once (e.g. with different
  `vars:` producing different rendered output each time), only the last
  occurrence's raw output is kept — there's no way to distinguish between
  repeated inclusions of one file in the console output.

> [!NOTE]
> `debug:` only takes effect for an **admin** user viewing the dashboard —
> a non-admin's `debug: true` is silently ignored (the dashboard renders
> normally, with nothing extra logged to the console). This is enforced
> on the backend, not just hidden in the UI, so it can't be worked around
> from the browser.

## Real-world examples

**Every light, grouped by room, with zero upkeep.** The example under
[Write a template](#1-write-a-template) above is this in its simplest form —
loop over `areas()`, and a card appears for every light in every room. Add a
light, or a whole new room, in Home Assistant and it shows up next time you
open the dashboard; nothing to edit.

**A "needs attention" view.** Home Assistant already tracks battery levels
and availability for every entity — this just puts what it knows somewhere
you'll actually see it, instead of buried in Settings → Devices & Services.

```yaml
views:
  - title: Needs attention
    cards:
      - type: heading
        heading: Low battery
      {% for state in states.sensor
         if state.attributes.get('device_class') == 'battery'
         and state.state not in ('unknown', 'unavailable')
         and state.state | int(100) < 20 %}
      - type: tile
        entity: {{ state.entity_id }}
      {% endfor %}
      - type: heading
        heading: Unavailable
      {% for state in states if state.state == 'unavailable' %}
      - type: tile
        entity: {{ state.entity_id }}
      {% endfor %}
```

> [!IMPORTANT]
> This reflects state as of the last render, not live — open or refresh the
> dashboard to pick up a battery that dropped or a device that went
> unavailable since (see [Status](#status)).

**A curated view driven by labels, not YAML.** Tag entities with a label
from Home Assistant's own UI (**Settings → Areas, labels & zones →
Labels**), and this card renders whatever currently carries it — re-curate
the dashboard by relabeling entities in the UI instead of hand-editing
cards.

```yaml
views:
  - title: Favorites
    cards:
      {% for entity_id in label_entities('favorite') %}
      - type: tile
        entity: {{ entity_id }}
      {% endfor %}
```

## Migrating from lovelace_gen

If you're coming from `hass-lovelace_gen`, two things work differently:

- **`!include` args are a mapping, not a following array.** `lovelace_gen`
  passes template args to an include as a YAML sequence right after the tag.
  JinjaBoard instead uses the mapping form shown above, with an explicit
  `vars:` key:

  ```yaml
  # lovelace_gen
  - !include
    - cards/light.yaml
    - area_id: kitchen

  # JinjaBoard
  - !include
    path: cards/light.yaml
    vars:
      area_id: kitchen
  ```

  Inside the included file, read the value as `{{ jjb.inc.area_id }}` rather
  than a bare `{{ area_id }}`.

- **Global variables move from `configuration.yaml` into the dashboard
  file, and `_global` becomes `jjb.globals`.** `lovelace_gen` defines global
  vars once under its own key in `configuration.yaml`, available everywhere
  as `_global.some_var`. JinjaBoard has no equivalent global config — instead,
  put them under `globals:` in each dashboard's `strategy:` block (see
  [Usage](#2-create-a-dashboard-that-uses-it) above) and read them as
  `jjb.globals.some_var`:

  ```yaml
  # lovelace_gen (configuration.yaml)
  lovelace_gen:
    vars:
      some_var: 123
  # template
  {{ _global.some_var }}

  # JinjaBoard (dashboard strategy)
  strategy:
    type: custom:jinjaboard
    template: jinjaboard/home.yaml
    globals:
      some_var: 123
  # template
  {{ jjb.globals.some_var }}
  ```

  If several dashboards need the same variables, repeat the `globals:`
  block in each one, or have each dashboard `!include` a shared file and pass
  the values down via `vars:`.

## Error handling

If a template fails to render or produces invalid YAML, the affected
dashboard, view, or section shows a markdown card with the error instead of
a blank screen. Error codes:

| Code                      | Meaning                                                                                                                                                                          |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `path_missing`            | The root template file doesn't exist or can't be read                                                                                                                            |
| `path_traversal`          | A template or include path resolves outside the Home Assistant config directory                                                                                                  |
| `template_not_authorized` | The `template:` path, a `globals:` file path, or a `macros:` entry isn't on JinjaBoard's admin-managed allowlist — see [Authorizing template files](#authorizing-template-files) |
| `include_not_found`       | An `!include`d file, `macros:` entry, or `globals:` file doesn't exist                                                                                                           |
| `template_error`          | Jinja itself failed (syntax error, undefined variable/function, etc.), or an include problem was detected                                                                        |
| `yaml_parse_error`        | The template rendered, but the result isn't valid YAML — usually an indentation issue around a `{% for %}`/`{% if %}` block                                                      |
| `globals_error`           | A `globals:` file was found and authorized, but isn't valid YAML, or its top level isn't a mapping                                                                               |
| `render_timeout`          | (planned) rendering took too long                                                                                                                                                |

## Development

This repo includes a devcontainer
(`romrider/hass-custom-devcontainer`) that runs a real Home Assistant
instance with this integration mounted at
`/config/custom_components/jinjaboard`, plus HACS and a demo platform for
test entities. `.devcontainer/test/jinjaboard/` holds example/fixture
templates used during development.

A `Makefile` at the repo root wraps the common commands — run `make help` to
list all targets.

```bash
make install       # install backend + frontend dependencies
make build          # bundle src/ into custom_components/jinjaboard/www/
make run            # start a real HA instance against /config (devcontainer only)
```

The built frontend bundle is `.gitignore`d and rebuilt as part of the release
workflow — don't commit it.

### Tests

```bash
make test            # backend + frontend
make test-backend    # pytest
make test-frontend   # vitest
make typecheck        # tsc --noEmit
```

Both suites also run in CI on every push and pull request.

### Releases

Releases are automated from [Conventional Commits](https://www.conventionalcommits.org/)
(`feat:`, `fix:`, ...), so please use that format for commit messages and PR
titles. Open pull requests against the `dev` branch.
