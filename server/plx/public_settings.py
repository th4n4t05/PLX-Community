"""Public HTTPS mode: only reachable via the dedicated trusted tunnel network."""
from .settings import *
from portal.community_config import public_host
try:
    host = public_host(os.environ.get('PLX_PUBLIC_HOST', 'plx.example.invalid' if BUILD_STATIC else ''))
except ValueError as exc:
    raise ImproperlyConfigured('PLX_PUBLIC_HOST invalide ou absent') from exc
ALLOWED_HOSTS = [host]
CSRF_TRUSTED_ORIGINS = ['https://' + host]
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 86400
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
# Limit oversized authentication/form payloads in both public and private deployments.
DATA_UPLOAD_MAX_MEMORY_SIZE = 128 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 100
