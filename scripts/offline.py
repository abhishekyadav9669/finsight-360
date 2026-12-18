"""Network policy for the Python demo processes only, including spawned workers."""

import ipaddress
import os
import sys


def local_only(event, args):
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event in {"socket.connect", "socket.sendto", "socket.bind"}:
        address = args[1]
        if not isinstance(address, tuple):
            return
        host = address[0]
    elif event in {"socket.gethostbyname", "socket.gethostbyaddr"}:
        host = args[0]
    else:
        return
    if isinstance(host, bytes):
        host = host.decode("ascii")
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise PermissionError(
        "FinSight offline mode allows numeric loopback addresses only"
    )


def enable():
    os.environ.update(
        POWERSHELL_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        OTEL_SDK_DISABLED="true",
        NO_PROXY="127.0.0.1,localhost,::1",
        HTTP_PROXY="http://127.0.0.1:0",
        HTTPS_PROXY="http://127.0.0.1:0",
        ALL_PROXY="http://127.0.0.1:0",
    )
    sys.addaudithook(local_only)
