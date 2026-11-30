# JinjaBoard <!-- omit from toc -->

Write Home Assistant dashboards as **YAML files with Jinja2** in them.
They're rendered by Home Assistant's own
[template engine](https://www.home-assistant.io/docs/templating/), so
everything you can use in an automation template (`states()`, `areas()`,
`devices()`, `labels()`, ...) works here too.

A dashboard becomes a loop over what Home Assistant already knows about
your home, so it keeps itself up to date: add a light and it shows up the
next time you open the dashboard. JinjaBoard is similar in spirit to
[`hass-lovelace_gen`](https://github.com/thomasloven/hass-lovelace_gen), and
works for whole dashboards, single views, or single sections.

- [Installation](#installation)
- [Quick start](#quick-start)
- [Templated views and sections](#templated-views-and-sections)
- [Variables](#variables)
- [Splitting across files](#splitting-across-files)
- [Macros](#macros)
- [Live updates](#live-updates)
- [Keeping a card's own live templates](#keeping-a-cards-own-live-templates)
- [Debugging](#debugging)
- [Examples](#examples)
- [Migrating from lovelace\_gen](#migrating-from-lovelace_gen)
- [Errors](#errors)
- [Contributing](#contributing)

## Installation

1. In [HACS](https://hacs.xyz/), add this repository as a custom repository
   (category: Integration) and install **JinjaBoard**.

   [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RomRider&repository=jinjaboard&category=integration)

2. Restart Home Assistant, then go to **Settings → Devices & Services → Add
   Integration** and add **JinjaBoard**.
3. **Authorize your template files.** Nothing renders until an admin allows
   it. Go to **Settings → Devices & Services → JinjaBoard → Configure** and
   add a file or a folder (paths are relative to your config directory,
   e.g. `jinjaboard`). This list applies to every `template:`, `globals:`
   file and `macros:` entry; files those pull in with `!include` don't need
   their own entry.

## Quick start

**1. Write a template**, anywhere under your config directory, e.g.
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

The output is read as YAML, so keep the indentation consistent around
`{% for %}`/`{% if %}` blocks.

**2. Create a dashboard.** In **Settings → Dashboards → Add Dashboard**,
create a dashboard, open it, choose **Edit → Raw configuration editor**,
replace everything with the following, and save:

```yaml
type: custom:jinjaboard
template: jinjaboard/home.yaml
```

That editor edits the dashboard's strategy directly, so **don't** put
`strategy:` above these lines. If you do, the dashboard shows "No strategy type
found". Every strategy example below uses this same format. In a YAML-mode
dashboard file, or on a view or section, the same keys go under `strategy:`.

The dashboard is rendered each time you open or reload it. To also
re-render when an entity state changes, see [Live updates](#live-updates).

> [!TIP]
> The extension doesn't matter. Naming files `.yaml.j2` makes editors like
> VS Code highlight both the Jinja and the YAML automatically.

> [!NOTE]
> Changes to the strategy config only take effect **after you save** the
> dashboard. Until then you'll see a `strategy_not_found` card.

<details>
<summary>Using a YAML-mode dashboard instead</summary>

```yaml
# configuration.yaml
lovelace:
  dashboards:
    my-dashboard:
      mode: yaml
      filename: dashboards/my-dashboard.yaml
      title: My Dashboard
```

```yaml
# dashboards/my-dashboard.yaml
strategy:
  type: custom:jinjaboard
  template: jinjaboard/home.yaml
```

</details>

## Templated views and sections

The same `strategy:` block works on a single view or a single section, so
the rest of a hand-written dashboard can stay as it is. The template's output
replaces that view's or section's content (usually a `cards:` list). Keys you
set yourself, like `title` or `column_span`, are kept. If a templated view or
section fails to render, only that view or section shows an error.

```yaml
views:
  - title: Lights
    strategy:
      type: custom:jinjaboard
      template: jinjaboard/lights_view.yaml
  - title: Home
    type: sections
    sections:
      - column_span: 2
        strategy:
          type: custom:jinjaboard
          template: jinjaboard/climate_section.yaml
```

## Variables

All of JinjaBoard's own variables are under `jjb.`, so they can never clash
with Home Assistant's built-in ones:

| Variable      | What it is                                                                                                                                                      |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `jjb.globals` | The `globals:` from the strategy config                                                                                                                         |
| `jjb.inc`     | The `vars:` passed to an `!include` (see [Splitting across files](#splitting-across-files))                                                                    |
| `jjb.macros`  | Shared macros (see [Macros](#macros))                                                                                                                           |
| `jjb.user`    | Who is viewing: `name`, `id`, `is_admin`, `is_owner`. This comes from Home Assistant's login, so you can rely on it                                           |
| `jjb.client`  | What the browser reports: `user_agent`, `viewport.width`/`.height`, `language`, `is_dark_theme`, `browser_mod_id` (with [browser_mod](https://github.com/thomasloven/hass-browser_mod)). Not verified, so only use it for layout |

```yaml
type: custom:jinjaboard
template: jinjaboard/home.yaml
globals:
  greeting: "Hello, {{ jjb.user.name }}!" # values can contain Jinja too
  rooms: [kitchen, living_room]
```

`globals:` can also be a path to a YAML file (`globals: jinjaboard/globals.yaml`),
which makes it easy to share the same variables between dashboards. That file
has to be authorized like a template.

```yaml
{% if jjb.user.is_admin %}
- type: tile
  entity: update.home_assistant_core_update
{% endif %}
```

Any `jjb.client` field can be missing. Add a fallback with `default`:
`(jjb.client.viewport | default({})).width | default(1024)`.

## Splitting across files

JinjaBoard supports the same tags as
[Home Assistant's config splitting](https://www.home-assistant.io/docs/configuration/splitting_configuration/):
`!include`, `!include_dir_list`, `!include_dir_named`,
`!include_dir_merge_list` and `!include_dir_merge_named`. Included files can
contain Jinja and include other files.

```yaml
views:
  - title: Home
    cards:
      - !include cards/header.yaml
      - !include_dir_list cards/lights
      - !include
        path: cards/light.yaml
        vars:
          area_id: kitchen # read it as {{ jjb.inc.area_id }}
```

- Paths are relative to the file that contains the `!include`.
- `vars:` are passed down to nested includes too, and an include can
  override them.
- Folder includes are recursive and pick up `.yaml`, `.yml`, `.yaml.j2` and
  `.yml.j2` files. Hidden files are skipped.
- Includes can't reach outside your config directory, `secrets.yaml`, or
  hidden folders like `.storage`.
- `!include` tags must be written in the template itself. An `!include`
  that comes out of a variable or entity state is rejected.
- Each file's output is limited to 256 KiB. If a large loop hits that limit,
  spread it over several included files.

## Macros

A `{% macro %}` works within the file that defines it. To share macros
between files, list them under `macros:` (files or folders, relative to the
config directory, and authorized like templates):

```yaml
type: custom:jinjaboard
template: jinjaboard/home.yaml
macros:
  - jinjaboard/macros/
```

```yaml
# jinjaboard/macros/tiles.yaml
{% macro light_tile(entity_id) %}
type: tile
entity: {{ entity_id }}
{% endmacro %}
```

```yaml
# jinjaboard/home.yaml
views:
  - title: Home
    cards:
      - {{ jjb.macros.light_tile('light.kitchen') }}
```

If a line contains nothing but the macro call (like the one above),
multi-line output is indented to match automatically. Every macro name must
be unique across all your macro files. Macros can use `jjb.globals`,
`jjb.user` and `jjb.client`, but not `jjb.inc`.

## Live updates

Add `live_update: true` next to `template:` and the dashboard re-renders by
itself, with no page reload, whenever a state your template reads changes:

```yaml
strategy:
  type: custom:jinjaboard
  template: jinjaboard/home.yaml
  live_update: true
```

```yaml
# jinjaboard/home.yaml
{% if is_state('binary_sensor.door', 'on') %}
- type: tile
  entity: binary_sensor.door
{% endif %}
```

Only the strategy that read the state is re-rendered, so put frequently
changing parts in a [templated section](#templated-views-and-sections)
rather than the whole dashboard. A template that loops over every state
(`states | ...`) re-renders at most once a minute; `now()` alone never
triggers a re-render.

## Keeping a card's own live templates

Some cards evaluate templates themselves, live (markdown, template cards).
Wrap that Jinja in `{% raw %}...{% endraw %}` so JinjaBoard passes it through
unchanged:

```yaml
- type: markdown
  content: >
    {% raw %}The kitchen light is {{ states('light.kitchen') }}.{% endraw %}
```

A line that starts with `#` is a comment, and any Jinja on it is ignored, so
you can comment out a line like `# - !include broken.yaml`.

## Debugging

Add `debug: true` to the strategy config, next to `template:`, then open
your browser's developer console. Each render logs its result, how long it
took, and the rendered text of every file it used, before that text is read
as YAML. This only works when an admin is viewing the dashboard.

To show less, pass a list instead of `true`. An entry can be a path into the
result, like `views.0.cards.2`, or a file name exactly as it appears in the
`debug: true` output:

```yaml
debug:
  - views.0.cards.2
  - jinjaboard/cards/kitchen.yaml
```

## Examples

**Everything that needs attention.** Low batteries and unavailable entities,
all in one place:

```yaml
views:
  - title: Needs attention
    cards:
      - type: heading
        heading: Low battery
      {% for s in states.sensor
         if s.attributes.get('device_class') == 'battery'
         and s.state | int(100) < 20 %}
      - type: tile
        entity: {{ s.entity_id }}
      {% endfor %}
      - type: heading
        heading: Unavailable
      {% for s in states if s.state == 'unavailable' %}
      - type: tile
        entity: {{ s.entity_id }}
      {% endfor %}
```

**A view driven by labels.** Add or remove the `favorite` label on entities
in the Home Assistant UI to change what this view shows:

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

- **Include arguments go under `vars:`**, and you read them as `jjb.inc.<name>`:

  ```yaml
  # lovelace_gen              # JinjaBoard
  - !include                  - !include
    - cards/light.yaml          path: cards/light.yaml
    - area_id: kitchen          vars: { area_id: kitchen }
  ```

- **Global variables** move from `configuration.yaml` to the dashboard's
  `globals:`, and `_global.x` becomes `jjb.globals.x`.

## Errors

When something goes wrong, the dashboard, view or section shows an error
card instead of going blank:

| Code                      | Meaning                                                                                       |
| ------------------------- | --------------------------------------------------------------------------------------------- |
| `template_not_authorized` | The file isn't on the authorized list (see [Installation](#installation), step 3)             |
| `strategy_not_found`      | The strategy config hasn't been saved yet, or you can't view this dashboard                  |
| `invalid_strategy`        | The strategy config is invalid, e.g. `template:` is missing                                  |
| `path_missing`            | The template file doesn't exist                                                               |
| `include_not_found`       | An `!include`, `macros:` or `globals:` file doesn't exist                                     |
| `path_traversal`          | A path points outside the config directory, or at `secrets.yaml` or a hidden folder          |
| `template_error`          | A Jinja error, such as a typo or an undefined variable. The message gives the line number     |
| `yaml_parse_error`        | The output isn't valid YAML, usually because of indentation around `{% for %}`/`{% if %}`     |
| `globals_error`           | The `globals:` file isn't valid YAML, or doesn't contain a mapping                            |

## Contributing

The repository includes a devcontainer that runs a real Home Assistant
instance. Run `make help` to see the available commands (`make test`,
`make build`, `make run`, ...). Commit messages use
[Conventional Commits](https://www.conventionalcommits.org/), and pull
requests should target the `dev` branch.
