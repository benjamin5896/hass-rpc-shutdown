# RPC Shutdown

A Home Assistant custom integration for remotely shutting down a Windows PC
over WMI/DCOM, using [impacket](https://github.com/fortra/impacket) - no
Samba/`net rpc` system binary or separate add-on required.

Each configured target is added through the UI as a device with a single
**Shutdown** button entity.

## Installation (Marketplace)

1. Find **RPC Shutdown** in the Marketplace and install it.
2. Restart Home Assistant.
3. Settings → Devices & Services → **Add Integration** → search "RPC Shutdown".
4. Fill in a name, the target's IP address, a Windows admin username/password,
   and (optionally) a shutdown message and extra delay.

## Requirements on the Windows target

- Inbound firewall rules enabled for **File and Printer Sharing** and
  **Windows Management Instrumentation (WMI)**.
- The account used must be a local or domain admin.
- For local (non-domain) accounts on a non-domain-joined machine, you may
  also need `LocalAccountTokenFilterPolicy` set to `1` in the registry,
  or UAC remote restrictions will silently deny the call.

## Security considerations

This integration stores the configured Windows username and password in the
Home Assistant config entry. Treat these credentials as sensitive: anyone who
can access the relevant Home Assistant configuration or backups may be able
to obtain them.

To perform a shutdown, the integration remotely starts `shutdown.exe` on the
Windows target through WMI/DCOM using `Win32_Process.Create`. This is
privileged remote command execution by design, not merely a call to a
dedicated shutdown API. The command runs with the permissions of the
configured Windows account, so compromise of that account or of the
integration's stored credentials could allow more than shutting down the PC.

**Use a dedicated Windows account with the minimum permissions required**
where possible, rather than reusing a personal or general-purpose
administrator account. In particular, scope its WMI/DCOM access and grant
only the Windows rights needed to initiate a shutdown.

## Notes

- Timeout shown in the UI is *added* to a fixed 30 second floor (Windows
  won't show the shutdown dialog/message at all with a 0 second timeout),
  so `0` in HA means a 30 second actual delay.
- This calls `shutdown.exe` on the target via `Win32_Process.Create`
  (the same WMI/DCOM mechanism used by tools like `wmiexec`), rather than
  the `Win32Shutdown` WMI method directly, for reliability reasons.