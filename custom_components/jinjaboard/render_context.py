"""What stays constant across one render tree (root, includes, macros).

Its own module so `template_engine.py`, `includes.py` and `macros.py` can all
import it without the circular imports their injected callbacks
(`RenderAndParse`, `CompileMacroModule`) exist to avoid.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant
from jinja2.utils import Namespace


@dataclass(frozen=True)
class RenderContext:
    """Built once per `render_template` call, in stages: `global_vars` and
    `macro_vars` are filled in (via `dataclasses.replace`) only after the
    `globals:` values and `macros:` files have themselves been rendered with
    an earlier, emptier context — so a global's value can't see `jjb.globals`
    (it would be a self-reference) and a macro file can't see `jjb.macros`.

    Only `inc_vars` (`jjb.inc`, layered per `!include ... vars:`) and the
    include stack vary inside the tree; those stay separate arguments.
    """

    hass: HomeAssistant
    # `jjb.globals`: the dashboard's `globals:`, already rendered.
    global_vars: dict[str, Any] | None = None
    # `jjb.macros`: `{name: Macro}` flattened across every `macros:` file.
    macro_vars: dict[str, Any] | None = None
    # `jjb.user`: from the authenticated WS connection — trustworthy.
    user_vars: dict[str, Any] | None = None
    # `jjb.client`: browser-supplied, unverifiable — layout only.
    client_vars: dict[str, Any] | None = None
    # Mutable accumulator for the admin-only `debug:` envelope, or `None`
    # to collect nothing (see `websocket.py`).
    debug_trace: dict[str, Any] | None = None

    def jjb(self, inc_vars: dict[str, Any] | None = None) -> Namespace:
        """The `jjb` template variable.

        `Namespace`, not `dict`, at every level so a variable named e.g.
        `items` can't be shadowed by `dict.items`; a missing attribute still
        raises under `strict=True`.
        """
        return Namespace(
            globals=Namespace(self.global_vars or {}),
            inc=Namespace(inc_vars or {}),
            macros=Namespace(self.macro_vars or {}),
            user=Namespace(self.user_vars or {}),
            client=Namespace(self.client_vars or {}),
        )
