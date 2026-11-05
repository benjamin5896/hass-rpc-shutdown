"""Config flow for Remote RPC Shutdown."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
import homeassistant.helpers.config_validation as cv

from . import DOMAIN, CannotConnect, InvalidAuth, validate_connection

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required("name"): cv.string,
        vol.Required("host"): cv.string,
        vol.Required("username"): cv.string,
        vol.Required("password"): cv.string,
        vol.Optional("message", default=""): cv.string,
        vol.Optional("timeout", default=0): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=600)
        ),
    }
)


class RpcShutdownConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the UI setup flow: name + connection details -> one device."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            # One config entry per host - prevents adding the same target twice.
            await self.async_set_unique_id(user_input["host"])
            self._abort_if_unique_id_configured()

            try:
                await self.hass.async_add_executor_job(
                    validate_connection,
                    user_input["host"],
                    user_input["username"],
                    user_input["password"],
                )
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating RPC shutdown target")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=user_input["name"], data=user_input
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )
