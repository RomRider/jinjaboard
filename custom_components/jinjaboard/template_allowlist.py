"""Admin-managed allowlist of every file JinjaBoard may read: the top-level
`template:`, a `globals:` file path, each `macros:` entry, and every file an
`!include`/`!include_dir_*` reaches (checked per file in `includes.py`).

`path_guard.resolve_config_path` only keeps paths inside `config_dir`; this
list says which of those the admin actually trusts. Authorizing a folder
covers everything under it, so a template's own helper files need no
separate entries when they live next to it. Authorizing the whole config
folder works but raises a Repairs warning (`async_update_allowlist_issue`).
"""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import CONF_ALLOWED_TEMPLATES, DOMAIN
from .path_guard import JinjaboardPathError, resolve_config_path

WHOLE_CONFIG_DIR_ISSUE = "whole_config_dir_authorized"


class AllowlistEntry(TypedDict):
    """One admin-added allowlist entry."""

    path: str
    is_dir: bool


def get_allowed_entries(hass: HomeAssistant) -> list[AllowlistEntry]:
    """Return the current allowlist from the (single) config entry's options.

    Read fresh on every call rather than cached — `single_config_entry:
    true` (manifest.json) guarantees exactly one entry exists once the
    integration is set up, and re-reading `entry.options` is cheap enough
    that caching would only add a staleness risk for no real benefit.
    """
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        return []
    return entries[0].options.get(CONF_ALLOWED_TEMPLATES, [])


def is_path_authorized(hass: HomeAssistant, resolved_path: Path) -> bool:
    """Check `resolved_path` (already `resolve_config_path`-guarded) against the allowlist.

    Used for every file read: `template:`, a `globals:` file path, each
    `macros:` entry, and every `!include`d file.
    """
    for entry in get_allowed_entries(hass):
        if (allowed_path := _entry_path(hass, entry)) is None:
            continue

        if entry["is_dir"]:
            if resolved_path == allowed_path or resolved_path.is_relative_to(allowed_path):
                return True
        elif resolved_path == allowed_path:
            return True

    return False


def _entry_path(hass: HomeAssistant, entry: AllowlistEntry) -> Path | None:
    try:
        return resolve_config_path(hass, entry["path"])
    except JinjaboardPathError:
        # An entry that no longer confines to config_dir (e.g. config_dir
        # itself changed) just never matches, rather than breaking every
        # render because of one stale entry.
        return None


@callback
def async_update_allowlist_issue(hass: HomeAssistant) -> None:
    """Show a Repairs warning while the whole config folder is authorized.

    Not blocking — it works — but it lets any dashboard template read any
    YAML file in the config (except `secrets.yaml` and hidden folders, which
    includes never reach).
    """
    config_dir = resolve_config_path(hass, "")
    if any(
        entry["is_dir"] and _entry_path(hass, entry) == config_dir
        for entry in get_allowed_entries(hass)
    ):
        ir.async_create_issue(
            hass,
            DOMAIN,
            WHOLE_CONFIG_DIR_ISSUE,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=WHOLE_CONFIG_DIR_ISSUE,
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, WHOLE_CONFIG_DIR_ISSUE)
