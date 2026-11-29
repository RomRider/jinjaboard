"""Map lines of a template's *rendered* output back to its *source* lines.

Why this exists: Jinja's own errors (undefined variable, syntax error) carry
a correct source line, recovered from Jinja's traceback rewriting. But every
error raised *after* Jinja has run — a YAML parse error, a bad/missing/cyclic
`!include` — only knows a position in the rendered text (PyYAML's
`node.start_mark`/`problem_mark`). As soon as a `{% for %}` loop above that
point emits more (or fewer) lines than its own source spans, or a macro call
expands to several lines, that rendered line number no longer corresponds to
anything the author can find in their file.

How: before rendering, an invisible marker carrying the source line number
is inserted right before every newline that sits in *literal template text*
(a lexer `data` token). Jinja copies literal text through verbatim, once per
loop iteration, so each rendered newline that came from template text still
carries the number of the source line it was written on. After rendering,
`strip_line_markers` removes every marker and returns, per rendered line,
the source line it came from. A rendered line with no marker of its own (one
of the inner lines of a multi-line `{{ }}` result, e.g. a macro call) takes
the next marker found below it — the end of the source line its expression
was written on.

Markers are only inserted at the template's top level — never inside a
`{% macro %}`, `{% call %}`, `{% filter %}` or block-form `{% set %}` body,
whose output is a value that may be post-processed (`| trim`, `| length`,
`| from_json`, compared against a string, ...) before it reaches the
output, so a marker in there could change the result instead of just
annotating it. Output produced by such a body is attributed to its call site
instead, via the "next marker below" rule above.

The source's line count is preserved exactly (markers are inserted *before*
existing newlines, never replacing one), so Jinja's own line numbers for
its own errors are unaffected. If anything about the source can't be lexed
or walked cleanly, marking is skipped entirely and rendering proceeds
exactly as before, with no line map — this is an error-reporting aid and
must never be the reason a render fails.
"""

from __future__ import annotations

import re

import jinja2

# Unicode private-use code points: never legitimate dashboard content (a
# source that already contains one is simply left unmarked).
_MARK_START = "\ue000"
_MARK_END = "\ue001"
_MARKER_RE = re.compile(f"{_MARK_START}(\\d+){_MARK_END}")

# Tags whose body is captured as a value rather than written to the output.
_CAPTURING_TAGS = {"macro", "call", "filter", "set"}
_CAPTURING_END_TAGS = {f"end{tag}" for tag in _CAPTURING_TAGS}

# Lexing only needs the delimiters, which Home Assistant leaves at Jinja's
# defaults; extensions/globals don't affect tokenization.
_LEX_ENV = jinja2.Environment()


def _marker(line: int) -> str:
    return f"{_MARK_START}{line}{_MARK_END}"


def mark_source_lines(source: str) -> str | None:
    """Return `source` with source-line markers inserted, or `None` if it
    can't be marked safely (the caller then renders `source` unmarked)."""
    if _MARK_START in source or _MARK_END in source:
        return None
    try:
        tokens = list(_LEX_ENV.lex(source))
    except jinja2.TemplateSyntaxError:
        return None

    out: list[str] = []
    cursor = 0
    depth = 0  # nesting level of capturing tags
    # Block-tag state: the tag name, and whether an `=` was seen (inline
    # `{% set x = ... %}` captures nothing, unlike block-form `{% set x %}`).
    in_block = False
    tag_name: str | None = None
    saw_assign = False

    for lineno, token_type, value in tokens:
        if not source.startswith(value, cursor):
            # Whitespace-control (`{%-`/`-%}`) makes the lexer drop the
            # adjacent whitespace from the neighbouring `data` token; copy
            # that dropped whitespace through unmarked (Jinja strips it from
            # the output anyway) and resync on the token's real position.
            skipped = cursor
            while skipped < len(source) and source[skipped].isspace():
                skipped += 1
            if not source.startswith(value, skipped):
                return None
            out.append(source[cursor:skipped])
            cursor = skipped

        if token_type == "data" and depth == 0:
            line = lineno
            parts = value.split("\n")
            for index, part in enumerate(parts):
                out.append(part)
                if index < len(parts) - 1:
                    out.append(_marker(line))
                    out.append("\n")
                    line += 1
        else:
            out.append(value)
        cursor += len(value)

        if token_type == "block_begin":
            in_block, tag_name, saw_assign = True, None, False
        elif in_block and token_type == "name" and tag_name is None:
            tag_name = value
        elif in_block and token_type == "operator" and value == "=":
            saw_assign = True
        elif token_type == "block_end" and in_block:
            if tag_name in _CAPTURING_TAGS and not (tag_name == "set" and saw_assign):
                depth += 1
            elif tag_name in _CAPTURING_END_TAGS and depth > 0:
                depth -= 1
            in_block = False

    if cursor != len(source):
        out.append(source[cursor:])
    return "".join(out)


def strip_line_markers(rendered: str, source_line_count: int) -> tuple[str, list[int]]:
    """Remove markers from `rendered`; return the clean text and, for each of
    its lines (0-based index), the 1-based source line it came from.

    Lines past the last marker map to `source_line_count` (the number of
    source lines, *not* counting the empty "line" after a final newline):
    they come from the source's last line, which never carries a marker —
    either it has no newline at all, or Jinja's lexer drops a single
    trailing newline (`keep_trailing_newline=False`) before tokenizing.
    """
    lines = rendered.split("\n")
    line_map: list[int] = [0] * len(lines)
    next_line = source_line_count
    for index in range(len(lines) - 1, -1, -1):
        found = _MARKER_RE.findall(lines[index])
        if found:
            next_line = int(found[-1])
        line_map[index] = next_line
    return _MARKER_RE.sub("", rendered), line_map


def source_line_for(line_map: list[int] | None, rendered_line: int) -> int:
    """1-based source line for a 0-based rendered line (a PyYAML `Mark.line`).

    Falls back to the rendered line itself (1-based) when there's no map —
    marking was skipped — which is exactly the pre-mapping behavior.
    """
    if line_map and 0 <= rendered_line < len(line_map):
        return line_map[rendered_line]
    return rendered_line + 1
