"""Pure configuration validation, shared by installer and runtime."""
import os
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

CATEGORY_TYPES = {'films': 'movie', 'series': 'show', 'anime': 'movie', 'manga': 'show'}


def library_ids(value):
    """Keep the old single-ID format compatible with stored catalogue state."""
    return (value,) if isinstance(value, str) else tuple(value)


def selected_libraries(env=None):
    env = os.environ if env is None else env
    result, seen = {}, set()
    for category in CATEGORY_TYPES:
        value = env.get('PLX_LIBRARY_' + category.upper(), '')
        if value:
            ids = value.split(',')
            if any(not re.fullmatch(r'[0-9]{1,40}', item) for item in ids):
                raise ValueError('Invalid library ID')
            for item in ids:
                if item in seen:
                    raise ValueError('Each library must be assigned only once')
                seen.add(item)
            ids.sort()
            result[category] = ids[0] if len(ids) == 1 else ids
    if not result or len(seen) > 40:
        raise ValueError('Select between 1 and 40 distinct libraries')
    return result


def public_host(value):
    if len(value) > 253 or not re.fullmatch(r'[a-zA-Z0-9.-]+', value):
        raise ValueError('Invalid hostname')
    labels = value.lower().split('.')
    if len(labels) < 2 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', x) for x in labels):
        raise ValueError('Invalid hostname')
    if labels[-1].isdigit():
        raise ValueError('A DNS hostname is required')
    return value.lower()


def plex_url(value):
    if not re.fullmatch(r'https?://[A-Za-z0-9.\-:\[\]]+', value):
        raise ValueError('Invalid Plex origin')
    parsed = urlsplit(value)
    if not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise ValueError('Invalid Plex origin')
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError('Invalid port')
    return value


def timezone_name(value):
    if not re.fullmatch(r'[A-Za-z0-9_+/-]{1,80}', value) or '..' in value:
        raise ValueError('Invalid timezone')
    ZoneInfo(value)
    return value
