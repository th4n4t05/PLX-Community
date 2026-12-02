from django.db import models
import uuid

class MobileState(models.Model):
    enabled = models.BooleanField(default=False)
    generation = models.UUIDField(default=uuid.uuid4)
    revision = models.PositiveBigIntegerField(default=0)
    floor = models.PositiveBigIntegerField(default=0)

class MobileChange(models.Model):
    revision = models.PositiveBigIntegerField(primary_key=True)
    item_id = models.PositiveBigIntegerField()
    payload = models.JSONField(null=True)
    created_at = models.DateTimeField(db_index=True)
    job_id = models.PositiveBigIntegerField()

class MobileDevice(models.Model):
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    label = models.CharField(max_length=80)
    digest = models.CharField(max_length=64, unique=True)
    account_generation = models.PositiveBigIntegerField()
    expires_at = models.DateTimeField()
