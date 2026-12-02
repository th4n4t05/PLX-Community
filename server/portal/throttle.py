"""Global resource protection; individual consecutive failures live on AccountSecurity."""
import time
from django.db import transaction
from .models import LoginBucket

WINDOW = 900
ACCOUNT_LIMIT = 3
GLOBAL_LIMIT = 60
LOCK_SECONDS = 600

@transaction.atomic
def permit_attempt(username=None):
    # Global cap counts requests (not individual failures); no per-unknown-user rows.
    window = int(time.time()) // WINDOW
    bucket, _ = LoginBucket.objects.get_or_create(key='global', defaults={'window': window})
    if bucket.window != window:
        bucket.window, bucket.attempts = window, 0
        LoginBucket.objects.filter(window__lt=window).exclude(key='global').delete()
    if bucket.attempts >= GLOBAL_LIMIT:
        return False
    bucket.attempts += 1
    bucket.save(update_fields=['window', 'attempts'])
    return True
