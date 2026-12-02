from django.db import models

CATEGORIES = [('films','Films'), ('series','Séries'), ('anime','Animés'), ('manga','Mangas')]
KINDS = [('movie','Film'), ('show','Série'), ('season','Saison'), ('episode','Épisode')]


class CatalogItem(models.Model):
    # Internal PK remains stable across synchronizations; Plex IDs are server-scoped.
    plex_key = models.CharField(max_length=40, unique=True)
    section_key = models.CharField(max_length=40)
    category = models.CharField(max_length=12, choices=CATEGORIES)
    kind = models.CharField(max_length=12, choices=KINDS)
    parent_key = models.CharField(max_length=40, blank=True, default='')
    title = models.CharField(max_length=500)
    sort_title = models.CharField(max_length=500)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    summary = models.TextField(blank=True, default='')
    genres = models.JSONField(default=list)
    actors = models.JSONField(default=list)
    external_ids = models.JSONField(default=list)
    guid = models.CharField(max_length=500, blank=True, default='')
    poster_source = models.CharField(max_length=150, blank=True, default='')
    actor_search = models.TextField(blank=True, default='')
    genre_search = models.TextField(blank=True, default='')
    season_number = models.PositiveIntegerField(null=True, blank=True)
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    added_at = models.DateTimeField(null=True, blank=True)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()
    removed_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=['active','category','kind'], name='plx_cat_active_kind'),
                   models.Index(fields=['parent_key','active'], name='plx_cat_parent')]


class CatalogState(models.Model):
    # singleton id=1, only created after successful publication
    server_id = models.CharField(max_length=100)
    sections = models.JSONField(default=dict)
    last_success = models.DateTimeField()
    counts = models.JSONField(default=dict)


class SyncJob(models.Model):
    status = models.CharField(max_length=12, default='queued', db_index=True)
    requested_by = models.CharField(max_length=150)
    requested_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    message = models.CharField(max_length=300, blank=True, default='')
    counts = models.JSONField(default=dict)
    added = models.PositiveIntegerField(default=0)
    removed = models.PositiveIntegerField(default=0)


EVENT_TYPES = [('added','Ajout'), ('removed','Retrait'), ('returned','Retour')]
DATE_SOURCES = [('plex','Date Plex'), ('detected','Détection PLX'), ('baseline','Date Plex — inventaire initial')]


class CatalogEvent(models.Model):
    # Immutable snapshot; survives removal, title changes and later returns.
    item_id = models.PositiveBigIntegerField()
    job_id = models.PositiveBigIntegerField(null=True, blank=True)
    action = models.CharField(max_length=12, choices=EVENT_TYPES)
    category = models.CharField(max_length=12, choices=CATEGORIES)
    kind = models.CharField(max_length=12, choices=KINDS)
    title = models.CharField(max_length=500)
    root_title = models.CharField(max_length=500)
    search_text = models.TextField()
    season_number = models.PositiveIntegerField(null=True, blank=True)
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    event_at = models.DateTimeField(db_index=True)
    detected_at = models.DateTimeField()
    date_source = models.CharField(max_length=12, choices=DATE_SOURCES)

    class Meta:
        indexes = [models.Index(fields=['action','event_at'], name='plx_event_action_date')]
