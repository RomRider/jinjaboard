"""Include tags are only honored when written literally in a template file.

Regression tests for a privilege escalation: any authenticated (even
read-only) user could make an innocent authorized template resolve an
`!include` of their choosing — e.g. `.storage/auth`, with refresh tokens —
by sending it as a `globals`/`client` value that the template interpolates.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.jinjaboard.const import CONF_ALLOWED_TEMPLATES, DOMAIN
from custom_components.jinjaboard.path_guard import JinjaboardPathError
from custom_components.jinjaboard.tag_guard import protect_literal_tags, render_scope
from custom_components.jinjaboard.template_engine import (
    JinjaboardTemplateError,
    render_template,
)
from tests.render_helpers import send_render

FAKE_AUTH = '{"data": {"refresh_tokens": [{"token": "s3cr3t"}]}}'


async def _setup_narrow_allowlist(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={
            CONF_ALLOWED_TEMPLATES: [{"path": "dashboards/home.yaml.j2", "is_dir": False}]
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("expr", "request_field"),
    [
        ("jjb.globals.title", {"globals": {"title": "!include ../.storage/auth"}}),
        ("jjb.client.user_agent", {"client": {"user_agent": "!include ../.storage/auth"}}),
        (
            "jjb.globals.title",
            {"globals": {"title": "!include_dir_named ../.storage"}},
        ),
    ],
)
async def test_read_only_user_cannot_inject_include_tag(
    hass: HomeAssistant,
    hass_ws_client,
    hass_read_only_access_token,
    write_template,
    expr,
    request_field,
) -> None:
    await _setup_narrow_allowlist(hass)
    write_template(".storage/auth", FAKE_AUTH)
    write_template("dashboards/home.yaml.j2", f"title: {{{{ {expr} }}}}\nviews: []\n")

    client = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    await send_render(hass, client, 
        {"type": "jinjaboard/render", "template": "dashboards/home.yaml.j2", **request_field}
    )
    msg = await client.receive_json()

    assert not msg["success"]
    assert msg["error"]["code"] == "template_error"
    assert "not written literally" in msg["error"]["message"]
    assert "s3cr3t" not in str(msg)


async def test_entity_state_cannot_inject_include_tag(
    hass: HomeAssistant, write_template
) -> None:
    write_template("secret.yaml.j2", "leaked: true\n")
    hass.states.async_set("sensor.calendar", "!include secret.yaml.j2")
    root = write_template("root.yaml.j2", "title: {{ states('sensor.calendar') }}\n")
    with pytest.raises(JinjaboardTemplateError, match="not written literally"):
        render_template(hass, root, root.read_text())


async def test_forged_private_tag_is_rejected(hass: HomeAssistant, write_template) -> None:
    write_template("secret.yaml.j2", "leaked: true\n")
    root = write_template("root.yaml.j2", "title: {{ jjb.globals.t }}\n")
    with pytest.raises(JinjaboardTemplateError, match="not written literally"):
        render_template(
            hass, root, root.read_text(), {"t": "!jjb-0123456789abcdef-include secret.yaml.j2"}
        )


async def test_expression_may_still_supply_include_path(
    hass: HomeAssistant, config_entry, write_template
) -> None:
    write_template("cards/kitchen.yaml.j2", "type: tile\n")
    root = write_template("root.yaml.j2", "card: !include cards/{{ jjb.globals.room }}.yaml.j2\n")
    assert render_template(hass, root, root.read_text(), {"room": "kitchen"}) == {
        "card": {"type": "tile"}
    }


async def test_macro_body_may_emit_include(
    hass: HomeAssistant, config_entry, write_template
) -> None:
    write_template("card.yaml.j2", "type: tile\n")
    write_template("m.jinja", "{% macro inc() %}!include card.yaml.j2{% endmacro %}")
    root = write_template("root.yaml.j2", "card: {{ jjb.macros.inc() }}\n")
    assert render_template(hass, root, root.read_text(), None, ["m.jinja"]) == {
        "card": {"type": "tile"}
    }


async def test_literal_include_text_in_content_is_preserved(
    hass: HomeAssistant, write_template
) -> None:
    root = write_template(
        "root.yaml.j2",
        "content: |\n  Use !include to split files\nquoted: \"!include_dir_list x\"\n",
    )
    assert render_template(hass, root, root.read_text()) == {
        "content": "Use !include to split files\n",
        "quoted": "!include_dir_list x",
    }


async def test_jinja_string_literal_comparison_unaffected(
    hass: HomeAssistant, write_template
) -> None:
    root = write_template(
        "root.yaml.j2", "ok: {{ jjb.globals.t == '!include' }}\n"
    )
    assert render_template(hass, root, root.read_text(), {"t": "!include"}) == {"ok": True}


@pytest.mark.parametrize(
    "include",
    [
        "!include ../.storage/auth",
        "!include ../secrets.yaml",
        "!include ../.cloud/x.yaml",
        # Folder includes: every file found is checked, not just the folder.
        "!include_dir_named ../packages",
        "!include_dir_list ../.cloud",
    ],
)
async def test_include_cannot_reach_sensitive_paths(
    hass: HomeAssistant, config_entry, write_template, include
) -> None:
    """Refused even though `config_entry` authorizes the whole config dir."""
    write_template(".storage/auth", FAKE_AUTH)
    write_template("secrets.yaml", "pw: x\n")
    write_template("packages/secrets.yaml", "pw: x\n")
    write_template(".cloud/x.yaml", "a: 1\n")
    root = write_template("dash/root.yaml.j2", f"x: {include}\n")
    with pytest.raises(JinjaboardPathError):
        render_template(hass, root, root.read_text())


def test_protect_preserves_line_count() -> None:
    src = "a: !include x\n{% if '!include' %}\nb: !include_dir_list y\n{% endif %}\n"
    with render_scope():
        out = protect_literal_tags(src)
    assert out.count("\n") == src.count("\n")
    assert "!include x" not in out
    assert "'!include'" in out
