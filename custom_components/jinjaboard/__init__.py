"""The JinjaBoard integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .frontend import async_ensure_lovelace_resource, async_register_static_path
from .template_allowlist import WHOLE_CONFIG_DIR_ISSUE, async_update_allowlist_issue
from .websocket import async_setup_websocket_api

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what can't be unregistered, once per HA run.

    Not in `async_setup_entry`: a config-entry reload would register the
    static route again, which aiohttp rejects, failing setup.
    """
    async_setup_websocket_api(hass)
    await async_register_static_path(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up JinjaBoard from a config entry."""
    await async_ensure_lovelace_resource(hass)
    async_update_allowlist_issue(hass)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    async_update_allowlist_issue(hass)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a JinjaBoard config entry."""
    ir.async_delete_issue(hass, DOMAIN, WHOLE_CONFIG_DIR_ISSUE)
    return True
