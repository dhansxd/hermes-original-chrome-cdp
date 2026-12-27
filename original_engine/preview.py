"""Shared origin validation for bound tab and private task state."""

import re
from urllib.parse import urlsplit


def display_origin(url):
    """Bind to the HTTPS origin requested by the task, not a redirect, title, referrer or path."""
    try:
        address = urlsplit(url)
        if (
            address.scheme != 'https'
            or address.username is not None
            or not address.hostname
            or not re.fullmatch(r'[a-z0-9.-]{1,253}', address.hostname)
        ):
            return None
        port = address.port
        if port == 0:
            return None
        return 'https://' + address.hostname + (f':{port}' if port and port != 443 else '')
    except (TypeError, ValueError):
        return None
