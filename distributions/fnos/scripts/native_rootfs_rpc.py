# SPDX-License-Identifier: GPL-2.0-only
"""Startup dependencies for the pinned fnOS TrimRPC clients."""

WEB_DAV_RPC_UNITS = ("rpc_broker.service", "trim_main.service", "usersrv.service", "sysinfo_service.service")
WEB_DAV_RPC_SOCKETS = ("rpcbroker", "trim", "usersrv", "sysinfo")
WEB_DAV_RPC_STARTUP_GRACE_SECONDS = 15


def rpc_startup_policy(units, sockets, *, grace=WEB_DAV_RPC_STARTUP_GRACE_SECONDS):
    """Wait for endpoints and registration before starting a TrimRPC client."""
    return (
        "[Unit]\nWants=" + " ".join(units) + "\n"
        "After=" + " ".join(units) + "\n"
        "[Service]\nExecStartPre=/usr/bin/timeout 60 /bin/sh -c "
        "'until " + " && ".join(
            f"[ -S /run/trim_app_cgi/{socket} ]" for socket in sockets
        ) + f"; do sleep 0.2; done; sleep {grace}'\n"
    )


# Socket creation precedes TrimRPC registration. Cold boot logs showed
# registration panics up to 0.6 seconds after the last socket appeared.
WEB_DAV_RPC_STARTUP = rpc_startup_policy(WEB_DAV_RPC_UNITS, WEB_DAV_RPC_SOCKETS)
DSMGR_RPC_STARTUP = rpc_startup_policy(
    ("rpc_broker.service", "trim_main.service"), ("rpcbroker", "trim"), grace=1,
)
AI_MANAGER_RPC_STARTUP = rpc_startup_policy(
    ("rpc_broker.service", "trim_main.service", "sysinfo_service.service", "usersrv.service", "resmon.service",
     "filestor_service.service"),
    ("rpcbroker", "trim", "sysinfo", "usersrv", "resmon", "filestor"),
)
TRIM_SAC_RPC_STARTUP = rpc_startup_policy(
    ("rpc_broker.service", "trim_main.service", "sysinfo_service.service", "resmon.service", "imagesrv.service",
     "filestor_service.service", "network_service.service"),
    ("rpcbroker", "trim", "sysinfo", "resmon", "imagesrv", "filestor", "network"),
)
MULTIPLE_DOWNLOADS_RPC_STARTUP = rpc_startup_policy(
    ("rpc_broker.service", "trim_main.service", "sysinfo_service.service", "filestor_service.service"),
    ("rpcbroker", "trim", "sysinfo", "filestor"),
)
TRIM_TFA_RPC_STARTUP = rpc_startup_policy(
    ("rpc_broker.service", "trim_main.service", "usersrv.service", "sysinfo_service.service", "network_service.service"),
    ("rpcbroker", "trim", "usersrv", "sysinfo", "network"),
)
TRIM_HTTP_CGI_RPC_STARTUP = (
    "[Unit]\nWants=rpc_broker.service trim_sac.service\nAfter=rpc_broker.service trim_sac.service\n"
    "[Service]\nExecStartPre=/usr/bin/timeout 60 /bin/sh -c "
    "'until [ -S /run/trim_app_cgi/rpcbroker ] && [ -S /var/run/trim_sac.socket ]; do sleep 0.2; done'\n"
)
