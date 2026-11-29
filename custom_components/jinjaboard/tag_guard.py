"""Only honor `!include*` tags the template author actually wrote.

The render pipeline splices Jinja expression output into YAML text and only
then parses it, so any value an expression emits is free to *become* YAML
syntax — including a tag. Before this module existed, a non-admin user could
send `globals: {title: "!include ../.storage/auth"}` (or the same string as
`client.user_agent`, or get it into an entity's state/attribute) to an
authorized template containing an innocent `title: {{ jjb.globals.title }}`,
and the loader would dutifully resolve that `!include` and return HA's auth
store, refresh tokens included, in the render result.

Escaping expression output in general isn't an option — templates
deliberately emit YAML structure through `{{ }}` (macro calls, loops). Tags
are different: there's no legitimate reason for an `!include` to originate
from a *value* rather than from literal template text. So, per render, every
include tag written literally in a template or macro file is rewritten to a
private form carrying a random nonce (`!include` -> `!jjb-<nonce>-include`)
*before* Jinja runs, and the YAML loader only resolves that private form. A
plain `!include` that still reaches the loader can only have been produced by
an expression, and is rejected. The nonce is fresh for every render, so
seeing it (in an error preview, say) is useless for a later request.

Text inside `{{ }}`/`{% %}`/`{# #}` delimiters is left alone so a template
comparing against the literal string (`{% if x == "!include" %}`) keeps
working; anything the author wrote in an expression's string literal is no
more trusted than any other expression output anyway.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

INCLUDE_TAGS = (
    "include",
    "include_dir_list",
    "include_dir_named",
    "include_dir_merge_list",
    "include_dir_merge_named",
)

PRIVATE_TAG_PREFIX = "!jjb-"

_nonce: ContextVar[str | None] = ContextVar("jinjaboard_tag_nonce", default=None)

_TAG_ALTERNATION = "|".join(sorted(INCLUDE_TAGS, key=len, reverse=True))
# Group 1: a Jinja delimiter span (kept verbatim). Group 2: an include tag
# name in literal text. A tag must not be glued to a preceding word/`!`
# (`foo!include`, `!!include`) or continue into more tag characters.
_REWRITE_RE = re.compile(
    r"(\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\})"
    rf"|(?<![\w!])!({_TAG_ALTERNATION})(?![\w\-.:/])",
    re.DOTALL,
)
_PRIVATE_TAG_RE = re.compile(
    rf"!jjb-[0-9a-f]+-({_TAG_ALTERNATION})(?![\w\-.:/])"
)


@contextmanager
def render_scope() -> Iterator[str]:
    """Establish a fresh nonce for one whole render tree (root template,
    every `!include`d file, every `macros:` file), so a macro body's literal
    `!include` is honored where its output is spliced, same as before."""
    token = _nonce.set(secrets.token_hex(8))
    try:
        yield _current()
    finally:
        _nonce.reset(token)


def _current() -> str:
    nonce = _nonce.get()
    if nonce is None:
        raise RuntimeError("tag_guard used outside render_scope()")
    return nonce


def protect_literal_tags(source: str) -> str:
    """Rewrite include tags in `source`'s literal text to the private form.

    Line count is unchanged (the regex never touches a newline outside a
    delimiter span, and keeps those spans verbatim), so Jinja's own error
    line numbers and `source_lines.py`'s map stay valid.
    """
    nonce = _current()

    def _sub(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        return f"{PRIVATE_TAG_PREFIX}{nonce}-{match.group(2)}"

    return _REWRITE_RE.sub(_sub, source)


def split_private_tag(suffix: str) -> tuple[str, str]:
    """Split a multi-constructor tag suffix (`<nonce>-<name>`)."""
    nonce, _, name = suffix.partition("-")
    return nonce, name


def is_current_nonce(nonce: str) -> bool:
    current = _nonce.get()
    return current is not None and secrets.compare_digest(nonce, current)


def restore_tags(text: str) -> str:
    """Undo `protect_literal_tags` for anything shown to a human or returned
    as content (a literal `!include` inside a markdown block scalar, the
    `debug:` raw text, a YAML-error preview)."""
    return _PRIVATE_TAG_RE.sub(r"!\1", text)
