"""Resolve `!include`/`!include_dir_*` YAML tags in JinjaBoard templates.

Mirrors Home Assistant's own `!include` family (see
https://www.home-assistant.io/docs/configuration/splitting_configuration/),
but each included file is its own Jinja template, not static YAML: it gets
rendered (with `strict=True` undefined-variable checking, same as the root
template) before being parsed, and the tags in *its* rendered output are
resolved recursively.

Security note — why this is a private loader, not `homeassistant.util.yaml.
loader.parse_yaml`: that function delegates to `annotatedyaml`, whose real
`!include`/`!include_dir_*`/`!secret`/`!env_var` constructors are registered
**globally** on the `FastSafeLoader`/`PythonSafeLoader` classes it also uses
internally for loading HA's own `configuration.yaml`. Parsing our *rendered*
template output with that function would let a bare `!include ../../../etc/
hostname` in a template's output silently read arbitrary files relative to
the process's CWD (confirmed live) — `path_guard`, `strict` Jinja, none of it
would ever run. `_JinjaboardYamlLoader` below is a standalone `yaml.SafeLoader`
subclass with its own five constructors registered only on itself, so parsing
our own rendered output can never trigger HA's real (unguarded,
non-Jinja-aware) include machinery, and any *other* stray tag (e.g. a `!secret`
pasted from a real HA config) falls through to PyYAML's normal
"could not determine a constructor" error instead of doing something silently
wrong.
"""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from homeassistant.core import HomeAssistant

from .errors import (
    JinjaboardIncludeError,
    JinjaboardIncludeNotFoundError,
    JinjaboardNotAuthorizedError,
    JinjaboardTemplateError,
    JinjaboardYamlError,
)
from .path_guard import (
    JinjaboardPathError,
    config_relative_display_path,
    is_sensitive_path,
    resolve_config_path,
)
from .source_lines import source_line_for
from .tag_guard import (
    INCLUDE_TAGS,
    PRIVATE_TAG_PREFIX,
    is_current_nonce,
    restore_tags,
    split_private_tag,
)
from .template_allowlist import is_path_authorized

# Coarse backstop against runaway/cyclic includes. Not a resource-limit story
# (there's no render-timeout guard yet either — see template_engine.py) —
# just enough to turn an infinite loop into a legible error.
MAX_INCLUDE_DEPTH = 20

# Real HA's directory includes match only "*.yaml". JinjaBoard adds the
# double-extension Jinja-template convention alongside it; every matched file
# is rendered through Jinja uniformly regardless of which pattern matched it
# (a file with no `{{ }}`/`{% %}` just renders unchanged).
_DIR_INCLUDE_PATTERNS = ("*.yaml", "*.yml", "*.yaml.j2", "*.yml.j2")

# Longest-first so `!include_dir_named` strips the *whole* recognized
# extension (`foo.yaml.j2` -> `foo`), not just the last dot-segment like real
# HA's single `os.path.splitext` (which would leave `foo.yaml`).
_TEMPLATE_EXTENSIONS = (".yaml.j2", ".yml.j2", ".yaml", ".yml", ".j2")

# (hass, path, source, global_vars, inc_vars, macro_vars, user_vars,
# client_vars, include_stack, debug_trace) -> parsed result. Injected
# rather than imported from template_engine.py to avoid a circular import:
# template_engine.py imports parse_with_includes() from this module.
RenderAndParse = Callable[
    [
        HomeAssistant,
        Path,
        str,
        "dict[str, Any] | None",
        "dict[str, Any] | None",
        "dict[str, Any] | None",
        "dict[str, Any] | None",
        "dict[str, Any] | None",
        "list[Path]",
        "dict[str, Any] | None",
    ],
    Any,
]


def _is_visible(name: str) -> bool:
    return not name.startswith(".")


def find_template_files(directory: Path) -> list[Path]:
    """Recursively list matching files under `directory`.

    Mirrors `annotatedyaml.loader._find_files`: recursive `os.walk`,
    dotfiles/dot-directories skipped, files sorted alphabetically within each
    directory level (subdirectory traversal order is `os.walk`'s own, not
    additionally sorted — same as real HA).

    Shared with `macros.py`'s directory-of-macro-files resolution, not just
    `!include_dir_*` — same file-discovery rules apply to both.
    """
    found: list[Path] = []
    for root, dirs, files in os.walk(directory, topdown=True):
        dirs[:] = [d for d in dirs if _is_visible(d)]
        for basename in sorted(files):
            if _is_visible(basename) and any(
                fnmatch.fnmatch(basename, pattern) for pattern in _DIR_INCLUDE_PATTERNS
            ):
                found.append(Path(root) / basename)
    return found


def template_file_key(path: Path) -> str:
    """Derive the `!include_dir_named` dict key for a matched file.

    Shared with `macros.py`'s directory-of-macro-files resolution, not just
    `!include_dir_named`.
    """
    name = path.name
    for ext in _TEMPLATE_EXTENSIONS:
        if name.endswith(ext):
            return name[: -len(ext)]
    return path.stem


class _JinjaboardYamlLoader(yaml.SafeLoader):
    """Private per-call YAML loader carrying include-resolution context.

    A fresh instance is created for every parse (root or included file) via
    `parse_with_includes`'s `Loader=` factory — see the module docstring for
    why this must never be HA's global `FastSafeLoader`/`PythonSafeLoader`.
    """

    def __init__(
        self,
        stream: Any,
        *,
        hass: HomeAssistant,
        current_dir: Path,
        global_vars: dict[str, Any] | None,
        inc_vars: dict[str, Any] | None,
        macro_vars: dict[str, Any] | None,
        user_vars: dict[str, Any] | None,
        client_vars: dict[str, Any] | None,
        include_stack: list[Path],
        render_and_parse: RenderAndParse,
        debug_trace: dict[str, Any] | None,
        line_map: list[int] | None,
    ) -> None:
        super().__init__(stream)
        self.hass = hass
        self.current_dir = current_dir
        self.global_vars = global_vars
        self.inc_vars = inc_vars
        self.macro_vars = macro_vars
        self.user_vars = user_vars
        self.client_vars = client_vars
        self.include_stack = include_stack
        self.render_and_parse = render_and_parse
        self.debug_trace = debug_trace
        self.line_map = line_map

    def construct_scalar(self, node: yaml.ScalarNode) -> Any:  # type: ignore[override]
        # Literal include tags were rewritten to their private form in the
        # whole source (see tag_guard.py), including ones that end up as
        # plain text, e.g. inside a markdown card's `content: |`.
        value = super().construct_scalar(node)
        return restore_tags(value) if isinstance(value, str) else value

    def source_line(self, node: yaml.Node) -> int:
        """The *source* line `node` was rendered from — `node.start_mark` is
        a position in the rendered text, which drifts from the source as soon
        as a loop or multi-line macro call precedes it."""
        return source_line_for(self.line_map, node.start_mark.line)


def parse_with_includes(
    hass: HomeAssistant,
    text: str,
    current_dir: Path,
    global_vars: dict[str, Any] | None,
    inc_vars: dict[str, Any] | None,
    macro_vars: dict[str, Any] | None,
    user_vars: dict[str, Any] | None,
    client_vars: dict[str, Any] | None,
    include_stack: list[Path],
    render_and_parse: RenderAndParse,
    debug_trace: dict[str, Any] | None,
    line_map: list[int] | None = None,
) -> Any:
    """Parse `text` (already Jinja-rendered), resolving include tags.

    `current_dir` is the directory of the file `text` came from — `!include`
    targets inside it resolve relative to this directory, matching real HA.
    `global_vars` (the dashboard's `globals:`, exposed as `jjb.globals`),
    `macro_vars` (the dashboard's `macros:`, exposed as `jjb.macros`),
    `user_vars` (`jjb.user`), and `client_vars` (`jjb.client`) are all
    carried through unchanged; `inc_vars` (exposed as `jjb.inc`) is what a
    nested `!include ... vars:` layers on top of, in `_render_included_file`
    below.
    """

    def _make_loader(stream: Any) -> _JinjaboardYamlLoader:
        return _JinjaboardYamlLoader(
            stream,
            hass=hass,
            current_dir=current_dir,
            global_vars=global_vars,
            inc_vars=inc_vars,
            macro_vars=macro_vars,
            user_vars=user_vars,
            client_vars=client_vars,
            include_stack=include_stack,
            render_and_parse=render_and_parse,
            debug_trace=debug_trace,
            line_map=line_map,
        )

    # PyYAML's own runtime accepts any callable(stream) -> Loader here (it
    # just calls `Loader(stream)`); typeshed's stub is narrower, requiring an
    # actual Loader subclass, so it can't express this factory-closure
    # pattern used to thread per-call context into the loader.
    return yaml.load(text, Loader=_make_loader)  # type: ignore[arg-type]


def _parse_include_args(
    loader: _JinjaboardYamlLoader, node: yaml.Node
) -> tuple[str, dict[str, Any] | None]:
    """Extract `(path, extra_vars)` from either tag form.

    `!include some/file.yaml.j2` (scalar) or
    `!include {path: some/file.yaml.j2, vars: {area_id: kitchen}}` (mapping).
    """
    tag = _display_tag(node)
    if isinstance(node, yaml.ScalarNode):
        path = loader.construct_scalar(node)
        if not path:
            raise JinjaboardTemplateError(
                f"{tag} needs an argument", line=loader.source_line(node)
            )
        return path, None
    if isinstance(node, yaml.MappingNode):
        mapping = loader.construct_mapping(node, deep=True)
        raw_path = mapping.get("path")
        if not isinstance(raw_path, str) or not raw_path:
            raise JinjaboardTemplateError(
                f"{tag} mapping form requires a non-empty 'path' key "
                f"(got keys {sorted(str(key) for key in mapping)!r})",
                line=loader.source_line(node),
            )
        extra_vars = mapping.get("vars")
        if extra_vars is not None and not isinstance(extra_vars, dict):
            raise JinjaboardTemplateError(
                f"{tag}'s 'vars' key must be a mapping, got {type(extra_vars).__name__}",
                line=loader.source_line(node),
            )
        return raw_path, extra_vars
    raise JinjaboardTemplateError(
        f"{tag} needs a scalar path or a {{path, vars}} mapping",
        line=loader.source_line(node),
    )


def _check_cycle_and_depth(
    target: Path, include_stack: list[Path], relative_path: str, node_line: int
) -> None:
    if target in include_stack:
        chain = " -> ".join(str(p) for p in (*include_stack, target))
        raise JinjaboardTemplateError(
            f"Include cycle detected: {chain}", line=node_line
        )
    if len(include_stack) >= MAX_INCLUDE_DEPTH:
        raise JinjaboardTemplateError(
            f"Maximum include depth ({MAX_INCLUDE_DEPTH}) exceeded while "
            f"including {relative_path!r}",
            line=node_line,
        )


def _render_included_file(
    loader: _JinjaboardYamlLoader,
    node: yaml.Node,
    target: Path,
    relative_path: str,
    extra_vars: dict[str, Any] | None,
) -> Any:
    """Read, render, and recursively parse `target`, wrapping errors with
    the file and line that referenced it so a deeply nested failure still
    reads as a legible chain rather than an anonymous line number."""
    node_line = loader.source_line(node)
    _check_cycle_and_depth(target, loader.include_stack, relative_path, node_line)
    # Checked here, per file, so folder includes can't skip it. Sensitive
    # paths are refused even inside an authorized folder: an include's path
    # may come from an expression, and no dashboard needs HA's credential
    # stores (see tag_guard.py).
    display_path = config_relative_display_path(loader.hass, target)
    if is_sensitive_path(loader.hass, target):
        raise JinjaboardPathError(
            f"Line {node_line}: included file '{display_path}' can't be read: "
            "includes never reach secrets.yaml or hidden files/folders "
            "(e.g. .storage), even inside an authorized folder"
        )
    if not is_path_authorized(loader.hass, target):
        raise JinjaboardNotAuthorizedError(
            f"Line {node_line}: included file '{display_path}' is not on "
            "JinjaBoard's authorized files list. Add it (or its folder) in "
            "Settings → Devices & Services → JinjaBoard → Configure."
        )

    try:
        source = target.read_text()
    except OSError as err:
        raise JinjaboardIncludeNotFoundError(
            f"Included file {relative_path!r} not found"
        ) from err

    inc_vars = loader.inc_vars
    if extra_vars:
        inc_vars = {**(inc_vars or {}), **extra_vars}

    try:
        value = loader.render_and_parse(
            loader.hass,
            target,
            source,
            loader.global_vars,
            inc_vars,
            loader.macro_vars,
            loader.user_vars,
            loader.client_vars,
            [*loader.include_stack, target],
            loader.debug_trace,
        )
    except (
        JinjaboardTemplateError,
        JinjaboardYamlError,
        JinjaboardIncludeError,
        JinjaboardNotAuthorizedError,
        JinjaboardPathError,
    ) as err:
        err.args = (
            f"in included file {relative_path!r} (included at line {node_line}): {err}",
        ) + err.args[1:]
        raise

    if loader.debug_trace is not None and isinstance(value, (dict, list)):
        # Tags this include's resolved value by Python object identity so
        # `websocket.py` can later attribute a dot-path in the *final*
        # parsed result back to the file it came from — object identity
        # survives being placed into a new outer dict/list (by
        # `!include_dir_list`/`_named`), so this single choke point (every
        # include constructor funnels through `_render_included_file`)
        # covers all five tag types. Scalars are skipped: CPython interns
        # small ints/bools/short strings, so `id()` on one could collide
        # with an unrelated equal value elsewhere in the tree.
        #
        # Tagged with `config_relative_display_path(target)`, *not*
        # `relative_path` — the
        # latter is relative to the *including* file's own directory
        # (matching real HA's `!include` resolution), which can differ
        # from `target`'s config-dir-relative path (e.g. a root at
        # `dashboards/home.yaml.j2` including `cards/light.yaml.j2`
        # resolves to `dashboards/cards/light.yaml.j2`). `raw_texts` in
        # `template_engine._render_and_parse` keys every file by that same
        # config-dir-relative path, so `origin_by_id`'s values must match
        # it exactly for `websocket.py`'s `origins` map to ever correlate
        # with a `raw_texts` entry.
        loader.debug_trace.setdefault("origin_by_id", {})[id(value)] = display_path

    return value


def _resolve_dir(
    loader: _JinjaboardYamlLoader, node: yaml.Node
) -> tuple[Path, dict[str, Any] | None]:
    relative_path, extra_vars = _parse_include_args(loader, node)
    target = resolve_config_path(loader.hass, relative_path, base_dir=loader.current_dir)
    return target, extra_vars


def _include_dir_files(
    loader: _JinjaboardYamlLoader,
    node: yaml.Node,
    target_dir: Path,
    extra_vars: dict[str, Any] | None,
) -> list[Any]:
    """Render+parse every matched file under `target_dir`, in walk order."""
    return [
        _render_included_file(
            loader, node, file_path, str(file_path.relative_to(target_dir)), extra_vars
        )
        for file_path in find_template_files(target_dir)
    ]


def _construct_include(loader: _JinjaboardYamlLoader, node: yaml.Node) -> Any:
    relative_path, extra_vars = _parse_include_args(loader, node)
    target = resolve_config_path(loader.hass, relative_path, base_dir=loader.current_dir)
    return _render_included_file(loader, node, target, relative_path, extra_vars)


def _construct_include_dir_list(loader: _JinjaboardYamlLoader, node: yaml.Node) -> list[Any]:
    target_dir, extra_vars = _resolve_dir(loader, node)
    return [
        value
        for value in _include_dir_files(loader, node, target_dir, extra_vars)
        if value is not None
    ]


def _construct_include_dir_named(
    loader: _JinjaboardYamlLoader, node: yaml.Node
) -> dict[str, Any]:
    target_dir, extra_vars = _resolve_dir(loader, node)
    mapping: dict[str, Any] = {}
    for file_path in find_template_files(target_dir):
        value = _render_included_file(
            loader, node, file_path, str(file_path.relative_to(target_dir)), extra_vars
        )
        mapping[template_file_key(file_path)] = {} if value is None else value
    return mapping


def _construct_include_dir_merge_list(
    loader: _JinjaboardYamlLoader, node: yaml.Node
) -> list[Any]:
    target_dir, extra_vars = _resolve_dir(loader, node)
    merged: list[Any] = []
    for value in _include_dir_files(loader, node, target_dir, extra_vars):
        if isinstance(value, list):
            merged.extend(value)
    return merged


def _construct_include_dir_merge_named(
    loader: _JinjaboardYamlLoader, node: yaml.Node
) -> dict[str, Any]:
    target_dir, extra_vars = _resolve_dir(loader, node)
    merged: dict[str, Any] = {}
    for value in _include_dir_files(loader, node, target_dir, extra_vars):
        if isinstance(value, dict):
            merged.update(value)
    return merged


_CONSTRUCTORS: dict[str, Callable[[_JinjaboardYamlLoader, yaml.Node], Any]] = {
    "include": _construct_include,
    "include_dir_list": _construct_include_dir_list,
    "include_dir_named": _construct_include_dir_named,
    "include_dir_merge_list": _construct_include_dir_merge_list,
    "include_dir_merge_named": _construct_include_dir_merge_named,
}
assert set(_CONSTRUCTORS) == set(INCLUDE_TAGS)


def _display_tag(node: yaml.Node) -> str:
    """`node.tag` with the private nonce form (see tag_guard.py) undone."""
    return restore_tags(node.tag)


def _reject_untrusted(name: str, loader: _JinjaboardYamlLoader, node: yaml.Node) -> Any:
    raise JinjaboardTemplateError(
        f"!{name} was produced by a {{{{ }}}} expression (e.g. a globals, "
        "client, or entity-state value), not written literally in a template "
        "file, so it was not honored. Write include tags directly in the "
        "template text; only their path or vars may come from expressions",
        line=loader.source_line(node),
    )


def _construct_private_tag(
    loader: _JinjaboardYamlLoader, suffix: str, node: yaml.Node
) -> Any:
    nonce, name = split_private_tag(suffix)
    constructor = _CONSTRUCTORS.get(name)
    if constructor is None or not is_current_nonce(nonce):
        # Someone's expression emitted text shaped like a private tag but
        # without this render's nonce — treat exactly like a plain one.
        return _reject_untrusted(name or "include", loader, node)
    return constructor(loader, node)


def _make_untrusted_rejector(
    name: str,
) -> Callable[[_JinjaboardYamlLoader, yaml.Node], Any]:
    def _reject(loader: _JinjaboardYamlLoader, node: yaml.Node) -> Any:
        return _reject_untrusted(name, loader, node)

    return _reject


_JinjaboardYamlLoader.add_multi_constructor(PRIVATE_TAG_PREFIX, _construct_private_tag)
for _name in INCLUDE_TAGS:
    _JinjaboardYamlLoader.add_constructor(f"!{_name}", _make_untrusted_rejector(_name))
