"""Tests for async_setup_entry/async_unload_entry wiring.

Asserted end-to-end (does the WS command actually work after setup) rather
than by inspecting internals — that's what these functions are for.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from tests.render_helpers import send_render


async def test_setup_entry_registers_working_ws_command(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    assert config_entry.state is ConfigEntryState.LOADED

    write_template("home.yaml.j2", "ok: true\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, 
        {"type": "jinjaboard/render", "template": "home.yaml.j2"}
    )
    response = await client.receive_json()
    assert response["success"] is True
    assert response["result"] == {"ok": True}


async def test_unload_entry_succeeds(hass: HomeAssistant, config_entry) -> None:
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_reload_entry_keeps_working(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    """Reloading used to fail setup: the static route was registered again."""
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    write_template("home.yaml.j2", "ok: true\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, {"type": "jinjaboard/render", "template": "home.yaml.j2"})
    response = await client.receive_json()
    assert response["success"] is True
