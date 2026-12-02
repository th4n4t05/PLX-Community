from django.db import models


class SyncConflict(models.Model):
    fingerprint = models.CharField(max_length=64, db_index=True)
    plex_key = models.CharField(max_length=40)
    old_identity = models.JSONField()
    new_identity = models.JSONField()
    affected_count = models.PositiveIntegerField(default=1)
    same_allowed = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default='pending', db_index=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision = models.CharField(max_length=10, blank=True, default='')
    decided_by = models.CharField(max_length=150, blank=True, default='')
    applied_at = models.DateTimeField(null=True, blank=True)
    job_id = models.PositiveBigIntegerField()

    class Meta:
        ordering = ['-last_seen', '-pk']


class CatalogPreference(models.Model):
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE)
    page_size = models.PositiveSmallIntegerField(default=40)
    display = models.CharField(max_length=4, default='grid')
