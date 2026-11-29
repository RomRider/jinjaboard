"""`jinjaboard/render` only renders strategy configs saved in a dashboard.

The request's `strategy` is a lookup key; `template`/`globals`/`macros`/
`debug` always come from the saved copy, so a (non-admin) user can't render
an arbitrary allowlisted template or inject their own globals.
"""

from __future__ import annotations

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.core import HomeAssistant

from tests.render_helpers import default_dashboard

STRATEGY = {"type": "custom:jinjaboard", "template": "home.yaml.j2", "globals": {"t": "hi"}}


async def _render(client, strategy, **extra):
    await client.send_json_auto_id({"type": "jinjaboard/render", "strategy": strategy, **extra})
    return await client.receive_json()


async def test_forged_globals_rejected_for_read_only_user(
    hass: HomeAssistant, config_entry, hass_ws_client, hass_read_only_access_token, write_template
) -> None:
    write_template("home.yaml.j2", "title: {{ jjb.globals.t }}\n")
    await default_dashboard(hass).async_save({"strategy": STRATEGY})
    client = await hass_ws_client(hass, access_token=hass_read_only_access_token)

    ok = await _render(client, STRATEGY)
    assert ok["success"] and ok["result"] == {"title": "hi"}

    forged = await _render(client, {**STRATEGY, "globals": {"t": "pwned"}})
    assert not forged["success"]
    assert forged["error"]["code"] == "strategy_not_found"


async def test_unsaved_template_rejected(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    write_template("other.yaml.j2", "ok: true\n")
    await default_dashboard(hass).async_save({"strategy": STRATEGY})
    client = await hass_ws_client(hass)
    msg = await _render(client, {"type": "custom:jinjaboard", "template": "other.yaml.j2"})
    assert msg["error"]["code"] == "strategy_not_found"


async def test_no_saved_config(hass: HomeAssistant, config_entry, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    msg = await _render(client, STRATEGY)
    assert msg["error"]["code"] == "strategy_not_found"


async def test_options_wrapped_saved_config_matches_flattened_request(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    """The frontend flattens `{type, options}` before generate() sees it."""
    write_template("home.yaml.j2", "title: {{ jjb.globals.t }}\n")
    await default_dashboard(hass).async_save(
        {
            "strategy": {
                "type": "custom:jinjaboard",
                "options": {"template": "home.yaml.j2", "globals": {"t": "hi"}},
            }
        }
    )
    client = await hass_ws_client(hass)
    msg = await _render(client, STRATEGY)
    assert msg["success"] and msg["result"] == {"title": "hi"}


async def test_view_and_section_strategies_found(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    write_template("v.yaml.j2", "cards: []\n")
    write_template("s.yaml.j2", "cards: [{type: tile}]\n")
    view = {"type": "custom:jinjaboard", "template": "v.yaml.j2"}
    section = {"type": "custom:jinjaboard", "template": "s.yaml.j2"}
    await default_dashboard(hass).async_save(
        {"views": [{"strategy": view}, {"type": "sections", "sections": [{"strategy": section}]}]}
    )
    client = await hass_ws_client(hass)
    assert (await _render(client, view))["result"] == {"cards": []}
    assert (await _render(client, section))["result"] == {"cards": [{"type": "tile"}]}


async def test_named_dashboard_and_require_admin(
    hass: HomeAssistant,
    config_entry,
    hass_ws_client,
    hass_read_only_access_token,
    write_template,
) -> None:
    from homeassistant.components import frontend

    write_template("home.yaml.j2", "title: {{ jjb.globals.t }}\n")
    dash = LovelaceStorage(hass, {"id": "x", "url_path": "dashboard-secret", "mode": "storage"})
    hass.data[LOVELACE_DATA].dashboards["dashboard-secret"] = dash
    await dash.async_save({"strategy": STRATEGY})
    frontend.async_register_built_in_panel(
        hass, "lovelace", frontend_url_path="dashboard-secret", require_admin=True
    )

    admin = await hass_ws_client(hass)
    assert (await _render(admin, STRATEGY, dashboard="dashboard-secret"))["success"]
    # Not in the default dashboard's saved config.
    assert (await _render(admin, STRATEGY))["error"]["code"] == "strategy_not_found"

    user = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    msg = await _render(user, STRATEGY, dashboard="dashboard-secret")
    assert msg["error"]["code"] == "strategy_not_found"


async def test_invalid_saved_strategy(
    hass: HomeAssistant, config_entry, hass_ws_client
) -> None:
    bad = {"type": "custom:jinjaboard"}
    await default_dashboard(hass).async_save({"strategy": bad})
    client = await hass_ws_client(hass)
    assert (await _render(client, bad))["error"]["code"] == "invalid_strategy"
