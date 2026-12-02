from django.db import models
from .catalog_models import CATEGORIES, KINDS

REQUEST_STATUSES = [('pending', 'En attente'), ('accepted', 'Acceptée'), ('processing', 'En cours de traitement'), ('available', 'Disponible'), ('refused', 'Refusée'), ('cancelled', 'Annulée')]
OPEN_STATUSES = ('pending', 'accepted', 'processing')
NOTE_SCOPES = [('public','Public'), ('private','Privé — utilisateur concerné'), ('admin','Administrateurs uniquement')]


class ContentRequest(models.Model):
    # Requester and private fields are only rendered in personal/admin views.
    creator = models.ForeignKey('auth.User', on_delete=models.PROTECT, related_name='content_requests')
    category = models.CharField(max_length=12, choices=CATEGORIES)
    kind = models.CharField(max_length=12, choices=KINDS)
    title = models.CharField(max_length=250)
    original_title = models.CharField(max_length=250, blank=True, default='')
    normalized_title = models.CharField(max_length=500)
    normalized_original = models.CharField(max_length=500, blank=True, default='')
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    season_number = models.PositiveIntegerField(null=True, blank=True)
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    private_comment = models.TextField(blank=True, default='')
    reference_url = models.URLField(max_length=500, blank=True, default='')
    status = models.CharField(max_length=12, choices=REQUEST_STATUSES, default='pending')
    linked_catalog = models.ForeignKey('portal.CatalogItem', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    available_at = models.DateTimeField(null=True, blank=True)
    merged_into = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='merged_sources')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['status', 'category', 'kind'], name='plx_req_status_kind')]


class RequestEvent(models.Model):
    request = models.ForeignKey(ContentRequest, on_delete=models.PROTECT, related_name='events')
    actor = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    status = models.CharField(max_length=12, choices=REQUEST_STATUSES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']


class RequestVote(models.Model):
    request = models.ForeignKey(ContentRequest, on_delete=models.PROTECT, related_name='votes')
    user = models.ForeignKey('auth.User', on_delete=models.PROTECT, related_name='request_votes')
    active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['request','user'], name='plx_one_vote_per_user')]


class RequestNote(models.Model):
    request = models.ForeignKey(ContentRequest, on_delete=models.PROTECT, related_name='notes')
    author = models.ForeignKey('auth.User', on_delete=models.PROTECT, related_name='+')
    recipient = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    scope = models.CharField(max_length=12, choices=NOTE_SCOPES)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at','-pk']
