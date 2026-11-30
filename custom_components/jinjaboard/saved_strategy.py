"""Resolve a render request to a strategy config an admin actually saved.

`jinjaboard/render` is callable by any authenticated user, so nothing in the
request may decide *what* gets rendered: `template`, `globals`, `macros`, and
`debug` are only ever read from the dashboard's saved Lovelace config
(`lovelace/config/save` is admin-only; YAML-mode dashboards are files on
disk). The request's `strategy` is used purely as a lookup key, because
Lovelace calls a strategy's `generate(config, hass)` with nothing that says
which view/section `config` sits at — so the frontend can't send a position,
only the config itself. It must equal one of the `custom:jinjaboard`
strategies in that dashboard's saved config, and the saved copy is what's
used. `client` (`jjb.client`) is the only request field a template sees.

Consequence: unsaved edits in the dashboard editor don't render until saved,
and a `custom:jinjaboard` strategy emitted *by* a render (rather than written
in the saved dashboard) is rejected.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import voluptuous as vol
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant

from .errors import JinjaboardError

STRATEGY_TYPE = "custom:jinjaboard"
# The frontend's panel URL for the default dashboard. Older HA keys that
# dashboard as `None` in `LovelaceData.dashboards`; newer HA can migrate it
# to a real storage dashboard keyed `"lovelace"`.
DEFAULT_PANEL = "lovelace"

SAVED_STRATEGY_SCHEMA = vol.Schema(
    {
        vol.Required("type"): STRATEGY_TYPE,
        vol.Required("template"): vol.All(str, vol.Length(min=1)),
        vol.Optional("globals"): vol.Any(dict, str),
        vol.Optional("macros"): [str],
        vol.Optional("debug"): vol.Any(bool, str, [str]),
        # Re-render when an entity the template read changes (opt-in).
        vol.Optional("live_update", default=False): bool,
    },
    extra=vol.ALLOW_EXTRA,
)


class JinjaboardStrategyNotFoundError(JinjaboardError):
    """The request doesn't correspond to a saved, viewable jinjaboard strategy."""


class JinjaboardInvalidStrategyError(JinjaboardError):
    """The saved strategy config itself is malformed (e.g. no `template`)."""


def normalize_strategy(config: Any) -> Any:
    """Flatten a `{type, options}`-shaped config like the frontend's
    `cleanLegacyStrategyConfig` does before calling `generate()`, so a saved
    `options:`-wrapped strategy matches what the frontend received."""
    if (
        isinstance(config, dict)
        and set(config) == {"type", "options"}
        and isinstance(config["options"], dict)
    ):
        return {"type": config["type"], **config["options"]}
    return config


def _canonical(value: Any) -> str:
    # Compare as JSON: the request came over the wire as JSON, and the saved
    # config reached the frontend through HA's JSON encoder too. `default=str`
    # covers YAML-mode values JSON can't encode natively (dates).
    return json.dumps(value, sort_keys=True, default=str)


def iter_saved_strategies(dashboard_config: Any) -> Iterator[dict[str, Any]]:
    """Every `custom:jinjaboard` strategy in a saved dashboard config:
    dashboard-level, per view, and per section of a view."""
    if not isinstance(dashboard_config, dict):
        return
    candidates: list[Any] = [dashboard_config.get("strategy")]
    for view in dashboard_config.get("views") or []:
        if not isinstance(view, dict):
            continue
        candidates.append(view.get("strategy"))
        for section in view.get("sections") or []:
            if isinstance(section, dict):
                candidates.append(section.get("strategy"))
    for candidate in candidates:
        normalized = normalize_strategy(candidate)
        if isinstance(normalized, dict) and normalized.get("type") == STRATEGY_TYPE:
            yield normalized


def _panel_requires_admin(hass: HomeAssistant, panel_url: str) -> bool:
    from homeassistant.components.frontend import DATA_PANELS

    panel = hass.data.get(DATA_PANELS, {}).get(panel_url)
    return bool(panel is not None and panel.require_admin)


async def async_resolve_saved_strategy(
    hass: HomeAssistant,
    user: User,
    dashboard: str | None,
    requested: dict[str, Any],
) -> dict[str, Any]:
    """Return the saved strategy config matching `requested`, validated.

    Raises `JinjaboardStrategyNotFoundError` if the dashboard doesn't exist,
    isn't viewable by `user`, or has no saved jinjaboard strategy equal to
    `requested`; `JinjaboardInvalidStrategyError` if the match is malformed.
    """
    from homeassistant.components.lovelace.const import LOVELACE_DATA, ConfigNotFound

    panel_url = dashboard or DEFAULT_PANEL
    dashboards = hass.data[LOVELACE_DATA].dashboards
    lovelace_config = dashboards.get(panel_url)
    if lovelace_config is None and panel_url == DEFAULT_PANEL:
        lovelace_config = dashboards.get(None)
    if lovelace_config is None:
        raise JinjaboardStrategyNotFoundError(f"Dashboard {panel_url!r} not found")

    if not user.is_admin and _panel_requires_admin(hass, panel_url):
        # Same message as a missing dashboard: don't confirm it exists.
        raise JinjaboardStrategyNotFoundError(f"Dashboard {panel_url!r} not found")

    try:
        saved_config = await lovelace_config.async_load(False)
    except ConfigNotFound:
        saved_config = None

    wanted = _canonical(normalize_strategy(requested))
    for saved in iter_saved_strategies(saved_config):
        if _canonical(saved) == wanted:
            try:
                return SAVED_STRATEGY_SCHEMA(saved)
            except vol.Invalid as err:
                raise JinjaboardInvalidStrategyError(
                    f"Invalid jinjaboard strategy config: {err}"
                ) from err

    raise JinjaboardStrategyNotFoundError(
        f"This jinjaboard strategy isn't in dashboard {panel_url!r}'s saved "
        "config. If you're editing the dashboard, save it first — JinjaBoard "
        "only renders strategy configs saved by an admin."
    )
