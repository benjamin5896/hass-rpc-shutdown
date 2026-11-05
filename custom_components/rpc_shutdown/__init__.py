"""RPC Shutdown integration.

Runs `shutdown.exe` on the target via WMI/DCOM's Win32_Process.Create,
using impacket - the same RPC mechanism `wmic`, PsShutdown and Samba's
`net rpc shutdown` ultimately rely on, but implemented in pure Python
so it can run as a normal Home Assistant integration instead of
requiring a separate Docker add-on with system binaries.

Each configured target is set up via the UI (config flow) as its own
device, with a single button entity that triggers the shutdown when
pressed.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

DOMAIN = "rpc_shutdown"

PLATFORMS = ["button"]

# Windows won't show the shutdown message/countdown dialog at all if the
# timeout is 0 - it just shuts down immediately. So a fixed 30s floor is
# always applied under the hood, and whatever timeout the person sets in
# HA is added on top of that (0s in HA = 30s actual, 30s in HA = 60s actual).
BASE_TIMEOUT_SECONDS = 30


class RpcShutdownError(Exception):
    """Base error for anything that goes wrong talking to the target."""


class CannotConnect(RpcShutdownError):
    """Could not reach the host at all (network/firewall/wrong IP)."""


class InvalidAuth(RpcShutdownError):
    """Host was reachable but the credentials were rejected."""


def _connect(host: str, username: str, password: str):
    """Open a DCOM/WMI session. Raises CannotConnect or InvalidAuth on failure."""
    from impacket.dcerpc.v5.dcom.wmi import CLSID_WbemLevel1Login, IID_IWbemLevel1Login
    from impacket.dcerpc.v5.dcom import wmi
    from impacket.dcerpc.v5.dcomrt import DCOMConnection
    from impacket.dcerpc.v5.ndr import NULL
    from impacket.dcerpc.v5.rpcrt import DCERPCException

    try:
        dcom = DCOMConnection(host, username, password, "", "", "", None)
    except (DCERPCException, OSError) as err:
        # OSError covers what impacket doesn't wrap itself: socket.gaierror
        # (malformed/unresolvable host), ConnectionRefusedError, timeouts, etc.
        raise CannotConnect(str(err)) from err

    try:
        iInterface = dcom.CoCreateInstanceEx(CLSID_WbemLevel1Login, IID_IWbemLevel1Login)
        iWbemLevel1Login = wmi.IWbemLevel1Login(iInterface)
        # NTLMLogin takes positional args: (network_resource, preferred_locale, ctx)
        iWbemServices = iWbemLevel1Login.NTLMLogin("//./root/cimv2", NULL, NULL)
        iWbemLevel1Login.RemRelease()
    except DCERPCException as err:
        dcom.disconnect()
        msg = str(err)
        # impacket surfaces auth failures (bad username/password) as RPC
        # faults with these markers rather than a distinct exception type.
        if "STATUS_LOGON_FAILURE" in msg or "rpc_s_access_denied" in msg:
            raise InvalidAuth(msg) from err
        raise CannotConnect(msg) from err
    except Exception as err:  # noqa: BLE001
        dcom.disconnect()
        raise CannotConnect(str(err)) from err

    return dcom, iWbemServices


def validate_connection(host: str, username: str, password: str) -> None:
    """Connection check only (no shutdown triggered) - used by the config flow."""
    dcom, iWbemServices = _connect(host, username, password)
    iWbemServices.RemRelease()
    dcom.disconnect()


def do_shutdown(
    host: str,
    username: str,
    password: str,
    timeout: int = 0,
    message: str = "",
) -> None:
    """Blocking call - runs in the executor, not the event loop."""
    from impacket.dcerpc.v5.rpcrt import DCERPCException

    dcom, iWbemServices = _connect(host, username, password)
    try:
        # Rather than calling Win32_OperatingSystem.Win32Shutdown (an instance
        # method - which requires impacket to correctly auto-detect a "key"
        # property to build an instance path, and that detection turned out
        # to be unreliable against this target), use Win32_Process.Create -
        # a class-level method that impacket binds automatically with no key
        # lookup involved. This is the exact same mechanism impacket's own
        # wmiexec.py uses for remote command execution, just pointed at the
        # built-in `shutdown.exe` instead of a shell.
        try:
            win32Process, _ = iWbemServices.GetObject("Win32_Process")
        except DCERPCException as err:
            raise RpcShutdownError(
                f"Could not reach Win32_Process WMI class on {host}: {err}"
            ) from err

        actual_timeout = BASE_TIMEOUT_SECONDS + timeout
        cmd_parts = ["shutdown.exe", "/s", "/t", str(actual_timeout)]
        if message:
            # strip quotes so they can't break out of the /c argument
            safe_message = message.replace('"', "")
            cmd_parts.extend(["/c", '"%s"' % safe_message])
        command_line = " ".join(cmd_parts)

        try:
            win32Process.Create(command_line, "\\", None)
        except DCERPCException as err:
            raise RpcShutdownError(
                f"{host} rejected the shutdown command: {err}"
            ) from err

        iWbemServices.RemRelease()
    finally:
        dcom.disconnect()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a config-entry-based target (created via the UI)."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
