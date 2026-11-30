"""Send `jinjaboard/render` the way the real frontend does.

The backend only renders strategy configs saved in a dashboard (see
`saved_strategy.py`), so tests written as "render this template with these
globals" save that strategy into the default dashboard first, then send the
request as the frontend would: dashboard + strategy (lookup key) + client.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant

_STRATEGY_KEYS = ("template", "globals", "macros", "debug", "live_update")


def default_dashboard(hass: HomeAssistant):
    dashboards = hass.data[LOVELACE_DATA].dashboards
    return dashboards.get("lovelace") or dashboards[None]


async def send_render(hass: HomeAssistant, client: Any, request: dict[str, Any]) -> None:
    strategy = {"type": "custom:jinjaboard"}
    strategy.update({k: request[k] for k in _STRATEGY_KEYS if k in request})
    await default_dashboard(hass).async_save({"strategy": strategy})
    message: dict[str, Any] = {"type": "jinjaboard/render", "strategy": strategy}
    if "client" in request:
        message["client"] = request["client"]
    await client.send_json_auto_id(message)
