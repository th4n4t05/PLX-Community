from django.conf import settings
from django.db import models


class LibraryAvatar(models.Model):
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=60, blank=True, default='')
    image = models.BinaryField(editable=False)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['category', 'name', 'pk']


class AvatarProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='avatar_profile')
    library = models.ForeignKey(LibraryAvatar, on_delete=models.SET_NULL, null=True, blank=True, related_name='profiles')
    personal = models.BinaryField(blank=True, default=bytes, editable=False)
