"""Tests for `live_update`: collecting what a render read from the state machine."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.jinjaboard.template_engine import render_template
from tests.render_helpers import send_render


def _watch(hass: HomeAssistant, path, **kwargs: Any) -> dict[str, Any]:
    watch: dict[str, Any] = {}
    render_template(hass, path, path.read_text(), watch=watch, **kwargs)
    return watch


def test_collects_entity_from_is_state(hass: HomeAssistant, write_template) -> None:
    hass.states.async_set("binary_sensor.test", "on")
    path = write_template(
        "root.yaml.j2",
        "{% if is_state('binary_sensor.test', 'on') %}\nshown: true\n{% endif %}\n",
    )
    assert _watch(hass, path) == {
        "entities": ["binary_sensor.test"],
        "domains": [],
        "all_states": False,
    }


def test_collects_across_includes_globals_and_macros(
    hass: HomeAssistant, config_entry, write_template
) -> None:
    write_template("child.yaml.j2", "value: {{ states('sensor.child') }}\n")
    write_template(
        "macros/m.yaml.j2",
        "{% macro m() %}{{ states('sensor.macro') }}{% endmacro %}\n",
    )
    path = write_template(
        "root.yaml.j2",
        "a: !include child.yaml.j2\nb: {{ jjb.macros.m() }}\nc: {{ jjb.globals.g }}\n",
    )
    watch = _watch(
        hass,
        path,
        global_vars={"g": "{{ states('sensor.global') }}"},
        macro_paths=["macros/m.yaml.j2"],
    )
    assert watch["entities"] == ["sensor.child", "sensor.global", "sensor.macro"]


def test_collects_domains_and_all_states(hass: HomeAssistant, write_template) -> None:
    domain = write_template("d.yaml.j2", "n: {{ states.light | count }}\n")
    assert _watch(hass, domain)["domains"] == ["light"]
    everything = write_template("a.yaml.j2", "n: {{ states | count }}\n")
    assert _watch(hass, everything)["all_states"] is True


def test_static_template_collects_nothing(hass: HomeAssistant, write_template) -> None:
    path = write_template("s.yaml.j2", "title: plain\n")
    assert _watch(hass, path) == {"entities": [], "domains": [], "all_states": False}


async def test_ws_wraps_result_with_watch(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    hass.states.async_set("binary_sensor.test", "on")
    write_template("r.yaml.j2", "lit: {{ is_state('binary_sensor.test', 'on') }}\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, {"template": "r.yaml.j2", "live_update": True})
    response = await client.receive_json()
    assert response["success"] is True
    assert response["result"] == {
        "config": {"lit": True},
        "watch": {
            "entities": ["binary_sensor.test"],
            "domains": [],
            "all_states": False,
        },
    }


async def test_ws_live_update_false_returns_bare_result(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    hass.states.async_set("binary_sensor.test", "on")
    write_template("r.yaml.j2", "lit: {{ is_state('binary_sensor.test', 'on') }}\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, {"template": "r.yaml.j2", "live_update": False})
    response = await client.receive_json()
    assert response["result"] == {"lit": True}


async def test_ws_live_update_off_by_default(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    hass.states.async_set("binary_sensor.test", "on")
    write_template("r.yaml.j2", "lit: {{ is_state('binary_sensor.test', 'on') }}\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, {"template": "r.yaml.j2"})
    response = await client.receive_json()
    assert response["result"] == {"lit": True}


async def test_ws_watch_alongside_debug(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    write_template("r.yaml.j2", "v: {{ states('sensor.x') }}\n")
    client = await hass_ws_client(hass)
    await send_render(
        hass, client, {"template": "r.yaml.j2", "debug": True, "live_update": True}
    )
    result = (await client.receive_json())["result"]
    assert result["watch"]["entities"] == ["sensor.x"]
    assert result["debug"]["root_path"] == "r.yaml.j2"


async def test_ws_template_error_still_reported(
    hass: HomeAssistant, config_entry, hass_ws_client, write_template
) -> None:
    write_template("r.yaml.j2", "a: {{ states('sensor.x') }}\nb: {{ nope }}\n")
    client = await hass_ws_client(hass)
    await send_render(hass, client, {"template": "r.yaml.j2", "live_update": True})
    response = await client.receive_json()
    assert response["success"] is False
    assert response["error"]["code"] == "template_error"
    assert "Line 2" in response["error"]["message"]
