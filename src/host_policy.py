"""Host rules for native (real-clock, local-model) execution and for its receipts.

Published replays and receipts carry the anonymized machine label
PUBLIC_HOST_LABEL instead of the name of the machine that produced them. That
label is fixture metadata: nothing ever runs on a machine of that name.

Native execution is outside the public release scope. It runs only on a
machine its operator names in FOUNDING_LINES_STUDIO_HOST, and a real-clock
receipt is trusted only if it carries that name or the public label of an
archived receipt. Without that setting, native launch fails before any work
starts and says why.
"""
import os
import socket

PUBLIC_HOST_LABEL = 'reference-host.local'
HOST_VARIABLE = 'FOUNDING_LINES_STUDIO_HOST'
ENVIRONMENT_VARIABLE = 'FOUNDING_LINES_REQUIRE_STUDIO_HOST'


def trusted_host():
    """The operator-configured name of the native execution machine, or None."""
    name = os.environ.get(HOST_VARIABLE, '').strip()
    return name or None


def receipt_host_trusted(host):
    """True for the public label of an archived receipt or the configured machine."""
    configured = trusted_host()
    return host == PUBLIC_HOST_LABEL or (configured is not None and host == configured)


def native_host_problem(hostname=None):
    """Explain why this machine may not produce native receipts, or return None."""
    configured = trusted_host()
    if configured is None:
        return (f'Native real-clock execution is outside the public release scope. Set {HOST_VARIABLE} '
                'to the name of the machine that should produce trusted receipts, and run there.')
    if configured == PUBLIC_HOST_LABEL:
        return f'{PUBLIC_HOST_LABEL} is the anonymized label of archived receipts, not a machine name.'
    current = socket.gethostname() if hostname is None else hostname
    if current != configured:
        return f'This machine is {current!r}; native receipts are trusted only from {configured!r} ({HOST_VARIABLE}).'
    return None


def require_native_host(hostname=None):
    """Raise before any expensive work unless this machine may produce native receipts."""
    problem = native_host_problem(hostname)
    if problem:
        raise ValueError(problem)


def studio_host_allowed(hostname=None):
    """Allow any hostname by default; set FOUNDING_LINES_REQUIRE_STUDIO_HOST=1 to pin it.

    The pin compares against the configured native machine, never the public label.
    """
    if os.environ.get(ENVIRONMENT_VARIABLE, '0') != '1':
        return True
    return native_host_problem(hostname) is None
