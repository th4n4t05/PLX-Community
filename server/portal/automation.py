"""Local, read-only Plex reconciliation; no external acquisition or URL fetching."""
from datetime import timedelta
import re
from urllib.parse import urlsplit
from django.db import transaction
from django.utils import timezone
from .automation_models import SyncSchedule, Notification
from .catalog_models import CatalogItem, SyncJob
from .request_models import ContentRequest, OPEN_STATUSES, REQUEST_STATUSES


def schedule():
    return SyncSchedule.objects.get_or_create(pk=1)[0]


def next_due(config, last_job, now):
    if not config.enabled:
        return None
    return (last_job.finished_at or last_job.requested_at) + timedelta(minutes=config.interval_minutes) if last_job else now


@transaction.atomic
def claim_job(now=None):
    """Single worker plus SQLite IMMEDIATE transactions serialize manual and automatic jobs."""
    now = now or timezone.now()
    if SyncJob.objects.filter(status='running').exists():
        return None
    job = SyncJob.objects.filter(status='queued').order_by('pk').first()
    if not job:
        config = schedule()
        due = next_due(config, SyncJob.objects.order_by('-pk').first(), now)
        if due is None or now < due:
            return None
        job = SyncJob.objects.create(requested_by='Système — automatique')
    job.status = 'running'
    job.started_at = now
    job.save(update_fields=['status','started_at'])
    return job


def notify(item, text, recipient_ids=None):
    if recipient_ids is None:
        recipient_ids = item.votes.filter(active=True).values_list('user_id', flat=True)
    Notification.objects.bulk_create([Notification(recipient_id=uid, request=item, text=text[:300]) for uid in set(recipient_ids)])


def notify_status(item):
    notify(item, 'Nouveau statut : ' + dict(REQUEST_STATUSES)[item.status])


def reference_id(item):
    """Only extract known identifiers from URLs; never fetch them."""
    try:
        url = urlsplit(item.reference_url)
        if url.scheme not in ('http','https'):
            return None
        host = url.hostname
        if host in ('imdb.com','www.imdb.com'):
            match = re.fullmatch(r'/title/(tt\d+)/?', url.path)
            if match: return 'imdb://' + match[1]
        if host in ('themoviedb.org','www.themoviedb.org'):
            kind = 'movie' if item.kind == 'movie' else 'tv'
            match = re.fullmatch(r'/' + kind + r'/(\d+)(?:-[^/]+)?/?', url.path)
            if match: return 'tmdb://' + match[1]
    except ValueError:
        pass
    return None


def candidates(item):
    from .request_views import title_key, matching_catalog_root
    keys = {title_key(item.title), title_key(item.original_title)} - {''}
    external = reference_id(item)
    roots = CatalogItem.objects.filter(active=True, category=item.category, kind='movie' if item.kind=='movie' else 'show')
    result = []
    for root in roots.only('pk','title','year','external_ids','guid'):
        title_match = title_key(root.title) in keys
        id_match = bool(external and external in [*root.external_ids, root.guid])
        if not (title_match or id_match):
            continue
        if not matching_catalog_root(item, root.pk):
            continue
        year_match = item.year is not None and root.year == item.year
        year_conflict = item.year is not None and root.year is not None and root.year != item.year
        # A provided ID must agree; title/year alone is not sufficient if it conflicts or is missing on Plex.
        strong = not year_conflict and (id_match or (not external and title_match and year_match))
        result.append((root, strong))
    return result


def reconcile():
    """Called inside successful catalogue publication transaction. No inferred show/season completeness."""
    from .request_views import set_status
    for item in ContentRequest.objects.filter(status__in=OPEN_STATUSES, merged_into__isnull=True).iterator():
        if item.kind not in ('movie','episode') or not item.votes.filter(active=True).exists():
            continue
        hits = candidates(item)
        strong = [root for root, yes in hits if yes]
        # Multiple plausible roots: manual review, unless the other roots have a different known year
        # or an explicit provider ID uniquely identifies the root.
        if len(strong) != 1:
            continue
        root = strong[0]
        if any(other.pk != root.pk and not (item.year is not None and other.year is not None and other.year != item.year) for other, _ in hits) and not reference_id(item):
            continue
        if item.kind == "episode":
            seasons = CatalogItem.objects.filter(active=True,category=item.category,kind="season",parent_key=root.plex_key,season_number=item.season_number)
            if seasons.count()!=1 or CatalogItem.objects.filter(active=True,category=item.category,kind="episode",parent_key=seasons.first().plex_key,episode_number=item.episode_number).count()!=1:
                continue
        item.linked_catalog = root
        set_status(item,'available',None)


def review_changed_links(updates):
    """Do not silently link a historical request to an unrelated updated root.
    Preserve status, votes and status history; flag uncertain associations for admin review.
    """
    from .request_views import title_key, matching_catalog_root
    from .models import AdminEvent
    roots = {pk: (a, b) for pk, a, b in updates if b['kind'] in ('movie', 'show')}
    if not roots:
        return
    for item in ContentRequest.objects.filter(linked_catalog_id__in=roots).iterator():
        a, b = roots[item.linked_catalog_id]
        ref = reference_id(item)
        year_conflict = item.year is not None and b['year'] is not None and item.year != b['year']
        title_match = title_key(b['title']) in ({title_key(item.title), title_key(item.original_title)} - {''})
        same_guid = bool(a['guid']) and a['guid'] == b['guid']
        known_year = item.year is not None and item.year == b['year']
        # A supplied reference must still match. Otherwise use title/year, or stable GUID
        # with matching title and no year change. No inference about series completeness.
        evidence = (ref in [b['guid'], *b['external_ids']]) if ref else (
            title_match and (known_year or (same_guid and a['year'] == b['year'])))
        if evidence and not year_conflict and matching_catalog_root(item, item.linked_catalog_id):
            continue
        item.linked_catalog = None
        item.save(update_fields=['linked_catalog', 'updated_at'])
        AdminEvent.objects.create(actor_name='Système', target_name=f'Demande {item.pk}', action='Lien Plex à revérifier')
