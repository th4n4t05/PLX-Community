from django.db import models

class LoginBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    window = models.PositiveBigIntegerField()
    attempts = models.PositiveIntegerField(default=0)


class AccountSecurity(models.Model):
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE)
    generation = models.PositiveBigIntegerField(default=0)
    must_change_password = models.BooleanField(default=False)
    password_failures = models.PositiveIntegerField(default=0)
    password_locked_until = models.PositiveBigIntegerField(default=0)
    security_blocked = models.BooleanField(default=False)
    otp_failures = models.PositiveIntegerField(default=0)
    otp_locked_until = models.PositiveBigIntegerField(default=0)
    otp_secret = models.TextField(blank=True, default='')
    otp_enabled = models.BooleanField(default=False)
    otp_last_step = models.BigIntegerField(default=-1)
    enrollment_hash = models.CharField(max_length=64, blank=True, default='')
    enrollment_until = models.PositiveBigIntegerField(default=0)
    recovery_hashes = models.JSONField(default=list, blank=True)


class AdminEvent(models.Model):
    actor = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, related_name='+')
    target = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, related_name='+')
    actor_name = models.CharField(max_length=150)
    target_name = models.CharField(max_length=150)
    action = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

# Catalogue models (V0.3).
from .catalog_models import CatalogItem, CatalogState, SyncJob, CatalogEvent

# Content requests (V0.5).
from .request_models import ContentRequest, RequestEvent, RequestVote, RequestNote

from .automation_models import SyncSchedule, Notification

from .conflict_models import SyncConflict, CatalogPreference

from .avatar_models import LibraryAvatar, AvatarProfile

from .mobile_models import MobileState, MobileChange, MobileDevice
