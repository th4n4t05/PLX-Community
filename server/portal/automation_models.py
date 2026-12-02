from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


class SyncSchedule(models.Model):
    enabled = models.BooleanField(default=True)
    interval_minutes = models.PositiveIntegerField(default=60, validators=[MinValueValidator(15), MaxValueValidator(1440)])


class Notification(models.Model):
    recipient = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='plx_notifications')
    request = models.ForeignKey('portal.ContentRequest', on_delete=models.CASCADE, related_name='notifications')
    text = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [models.Index(fields=['recipient', 'read_at'], name='plx_notice_recipient_read')]
