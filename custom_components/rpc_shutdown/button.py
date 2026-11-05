"""Button platform for Remote RPC Shutdown."""
from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity, ButtonDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import (
    DOMAIN,
    CannotConnect,
    InvalidAuth,
    RpcShutdownError,
    do_shutdown,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the shutdown button for this config entry."""
    async_add_entities([RpcShutdownButton(entry)])


class RpcShutdownButton(ButtonEntity):
    """A single push button that shuts down one configured Windows host."""

    _attr_has_entity_name = True
    _attr_name = "Shutdown"
    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_shutdown"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data["name"],
            manufacturer="Microsoft",
            model="RPC Shutdown",
        )

    async def async_press(self) -> None:
        """Handle the button press - runs the blocking call in the executor."""
        data = self._entry.data
        host = data["host"]
        try:
            await self.hass.async_add_executor_job(
                do_shutdown,
                host,
                data["username"],
                data["password"],
                data.get("timeout", 0),
                data.get("message", ""),
            )
            _LOGGER.info("RPC shutdown command sent to %s", host)
        except InvalidAuth as err:
            _LOGGER.error("RPC shutdown to %s failed: credentials rejected", host)
            raise HomeAssistantError(
                f"{data['name']}: credentials were rejected by {host}. "
                "Check the username/password configured for this device."
            ) from err
        except CannotConnect as err:
            _LOGGER.error("RPC shutdown to %s failed: cannot connect (%s)", host, err)
            raise HomeAssistantError(
                f"{data['name']}: could not connect to {host}. "
                "Check it's powered on, reachable, and that WMI/DCOM firewall "
                "rules are open."
            ) from err
        except RpcShutdownError as err:
            _LOGGER.error("RPC shutdown to %s failed: %s", host, err)
            raise HomeAssistantError(f"{data['name']}: {err}") from err
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("RPC shutdown to %s failed unexpectedly", host)
            raise HomeAssistantError(
                f"{data['name']}: unexpected error talking to {host}: {err}"
            ) from err
