"""Catalogue event snapshots. Called only inside a successful publication transaction."""
from datetime import timedelta
from .catalog_models import CatalogEvent


def event_for(item, parents, action, now, job_id=None, baseline=False):
    from .plex_sync import normalize
    root = item
    if item.kind == 'episode':
        season = parents.get(item.parent_key)
        if season is not None:
            root = parents.get(season.parent_key, season)
    elif item.kind == 'season':
        root = parents.get(item.parent_key, item)
    valid_date = item.added_at is not None and item.added_at <= now
    if baseline and (not valid_date or item.added_at < now-timedelta(days=7)):
        return None
    use_plex = action == 'added' and valid_date
    return CatalogEvent(item_id=item.pk, job_id=job_id, action=action,
        category=item.category,kind=item.kind,title=item.title,root_title=root.title,
        search_text=normalize(root.title+' '+item.title),season_number=item.season_number,
        episode_number=item.episode_number,event_at=item.added_at if use_plex else now,
        detected_at=now,date_source='baseline' if baseline else 'plex' if use_plex else 'detected')
