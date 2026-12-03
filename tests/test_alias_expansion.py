"""YAML aliases spliced in by an expression must not blow up the response.

Regression test for a denial of service: a few hundred characters of nested
aliases in a browser-supplied `jjb.client` value expanded to millions of
items when the result was JSON-encoded on HA's event loop.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from custom_components.jinjaboard.template_engine import (
    JinjaboardTemplateError,
    render_template,
)
from tests.render_helpers import send_render


def _alias_bomb(levels: int) -> str:
    """A one-line flow mapping that expands to 10**(levels + 1) items."""
    parts = ["l0: &a0 [x,x,x,x,x,x,x,x,x,x]"] + [
        f"l{i}: &a{i} [{','.join([f'*a{i - 1}'] * 10)}]" for i in range(1, levels + 1)
    ]
    return "{" + ", ".join(parts) + "}"


async def test_client_value_alias_bomb_is_rejected(
    hass: HomeAssistant,
    config_entry,
    hass_ws_client,
    hass_read_only_access_token,
    write_template,
) -> None:
    write_template("home.yaml.j2", "ua: {{ jjb.client.user_agent }}\n")
    client = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    await send_render(
        hass,
        client,
        {
            "type": "jinjaboard/render",
            "template": "home.yaml.j2",
            "client": {"user_agent": _alias_bomb(8)},
        },
    )
    msg = await client.receive_json()

    assert not msg["success"]
    assert msg["error"]["code"] == "template_error"
    assert "YAML aliases" in msg["error"]["message"]


async def test_recursive_alias_is_rejected(hass: HomeAssistant, write_template) -> None:
    root = write_template("root.yaml.j2", "a: &a [*a]\n")
    with pytest.raises(JinjaboardTemplateError, match="recursive YAML alias"):
        render_template(hass, root, root.read_text())


async def test_ordinary_anchor_reuse_still_works(
    hass: HomeAssistant, write_template
) -> None:
    root = write_template(
        "root.yaml.j2",
        "base: &base {type: tile}\ncards:\n  - *base\n  - *base\n",
    )
    result = render_template(hass, root, root.read_text())
    assert result["cards"] == [{"type": "tile"}, {"type": "tile"}]
