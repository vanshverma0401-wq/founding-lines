"""Optional hostname pin for reproducing the original Studio execution setup."""
import os
import socket

ENVIRONMENT_VARIABLE = 'FOUNDING_LINES_REQUIRE_STUDIO_HOST'
STUDIO_HOSTNAME = 'Mac-Studio.local'


def studio_host_allowed(hostname=None):
    """Allow any hostname by default; set the environment variable to 1 to pin it."""
    if os.environ.get(ENVIRONMENT_VARIABLE, '0') != '1':
        return True
    return (socket.gethostname() if hostname is None else hostname) == STUDIO_HOSTNAME
