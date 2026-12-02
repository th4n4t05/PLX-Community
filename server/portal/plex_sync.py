"""Read-only Plex client, validated complete snapshots and atomic catalogue publication."""
import json
import os
import re
import time
import unicodedata
from collections import Counter
from datetime import datetime, timezone as utc
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from django.db import transaction
from django.conf import settings
from .community_config import library_ids, selected_libraries, CATEGORY_TYPES, plex_url
from django.utils import timezone
from .catalog_models import CatalogItem, CatalogState, SyncJob, CatalogEvent
from .history import event_for
from .conflicts import IdentityConflict, inspect, record_conflicts, finish, metadata_updates, record_metadata_updates

LIBRARIES = {'Films':('films','movie'), 'Séries':('series','show'), 'Anime':('anime','movie'), 'Manga':('manga','show')}
# Compare removals by category and kind, not merely net counts.
PAGE_SIZE = 200
MAX_ITEMS = 200000
MAX_RESPONSE = 32 * 1024 * 1024

class SyncError(Exception):
    """Only fixed, safe diagnostic messages; never include response content or token."""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def normalize(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if not unicodedata.combining(c))


def numeric_key(value):
    if isinstance(value, bool) or not isinstance(value,(str,int)) or not re.fullmatch(r'[0-9]{1,40}',str(value)):
        raise SyncError('Identifiant Plex absent ou invalide.')
    return str(value)


def nonnegative(value):
    if isinstance(value, bool) or not isinstance(value,(int,str)) or not re.fullmatch(r'[0-9]{1,10}',str(value)):
        raise SyncError('Nombre Plex absent ou invalide.')
    n = int(value)
    if n > 2147483647:
        raise SyncError('Nombre Plex hors limite.')
    return n


def text_value(value, limit=500):
    return value[:limit] if isinstance(value,str) else ''


def tags(row, key, field='tag'):
    values = row.get(key, [])
    if not isinstance(values,list) or any(not isinstance(v,dict) for v in values):
        raise SyncError('Métadonnées Plex incohérentes.')
    return list(dict.fromkeys(x for v in values if (x:=text_value(v.get(field),500))))[:200]


class PlexClient:
    def __init__(self):
        try:
            self.base = plex_url(os.environ.get('PLX_PLEX_URL','').rstrip('/'))
        except ValueError:
            raise SyncError('Adresse Plex invalide ou non configurée.') from None
        try:
            self.token = Path('/run/plx-plex/token').read_text().strip()
        except OSError:
            raise SyncError('Token Plex non configuré ou inaccessible.') from None
        if not re.fullmatch(r'[A-Za-z0-9_-]{8,256}',self.token):
            raise SyncError('Format du token Plex invalide.')
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.deadline = time.monotonic() + 600

    def get(self, path, params=None):
        if time.monotonic() > self.deadline:
            raise SyncError('Durée maximale de synchronisation dépassée.')
        url = self.base + path + ('?' + urlencode(params) if params else '')
        try:
            req = Request(url, headers={'Accept':'application/json','X-Plex-Token':self.token,
                                       'X-Plex-Client-Identifier':'plx-private-catalogue'})
            with self.opener.open(req, timeout=15) as r:
                data = r.read(MAX_RESPONSE + 1)
                header_total = r.headers.get('X-Plex-Container-Total-Size')
                header_start = r.headers.get('X-Plex-Container-Start')
            if len(data)>MAX_RESPONSE:
                raise SyncError('Réponse Plex trop volumineuse.')
            result = json.loads(data)['MediaContainer']
            if not isinstance(result,dict):
                raise ValueError()
            if header_total is not None:
                if 'totalSize' in result and nonnegative(result['totalSize']) != nonnegative(header_total):
                    raise SyncError('Totaux Plex contradictoires.')
                result.setdefault('totalSize', header_total)
            if header_start is not None:
                if 'offset' in result and nonnegative(result['offset']) != nonnegative(header_start):
                    raise SyncError('Offsets Plex contradictoires.')
                result.setdefault('offset', header_start)
            return result
        except HTTPError as exc:
            if exc.code in (401,403):
                raise SyncError('Accès Plex refusé : vérifier le token.') from None
            raise SyncError('Réponse HTTP Plex inattendue.') from None
        except (URLError, TimeoutError, OSError):
            raise SyncError('Plex inaccessible ou délai réseau dépassé.') from None
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise SyncError('Réponse JSON Plex invalide.') from None

    def pages(self, section, kind):
        start, total, seen = 0, None, set()
        while True:
            mc = self.get(f'/library/sections/{section}/all', {'type':kind,'includeGuids':1,
                         'X-Plex-Container-Start':start,'X-Plex-Container-Size':PAGE_SIZE})
            rows = mc.get('Metadata',[])
            size = nonnegative(mc.get('size'))
            if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows) or size != len(rows):
                raise SyncError('Page Plex incomplète.')
            if 'offset' in mc and nonnegative(mc['offset']) != start:
                raise SyncError('Pagination Plex incohérente.')
            # Missing total is accepted only when the endpoint explicitly reports an unpaginated short response.
            reported = nonnegative(mc['totalSize']) if 'totalSize' in mc else None
            if reported is None:
                if start or size >= PAGE_SIZE or 'offset' in mc:
                    raise SyncError('Total de pagination Plex absent.')
                reported = size
            if total is None:
                total = reported
            if reported != total or total > MAX_ITEMS or start + size > total or (not size and start < total):
                raise SyncError('Total Plex incohérent ou catalogue en cours de modification.')
            for row in rows:
                key = numeric_key(row.get('ratingKey'))
                if key in seen:
                    raise SyncError('Doublon dans les pages Plex.')
                seen.add(key)
                yield row
            start += size
            if start == total:
                break


def section_map(client):
    mc = client.get('/library/sections')
    directories = mc.get('Directory')
    if not isinstance(directories,list) or any(not isinstance(d,dict) for d in directories):
        raise SyncError('Liste des bibliothèques Plex invalide.')
    sections = {}
    if getattr(settings, 'PLX_TEST_LIBRARY_FIXTURES', False):
        selections = [(category, kind, 'title', name) for name, (category, kind) in LIBRARIES.items()]
    else:
        try:
            selections = [(category, CATEGORY_TYPES[category], 'key', key) for category, keys in selected_libraries().items() for key in library_ids(keys)]
        except ValueError as exc:
            raise SyncError('Sélection des bibliothèques invalide ou absente.') from None
    for category,kind,field,value in selections:
        matches = [d for d in directories if str(d.get(field)) == value]
        if len(matches)!=1 or matches[0].get('type') != kind:
            raise SyncError('Bibliothèque attendue absente, ambiguë ou de type différent.')
        sections.setdefault(category, []).append(numeric_key(matches[0].get('key')))
    keys = [key for values in sections.values() for key in values]
    if len(set(keys)) != len(keys):
        raise SyncError('Identifiants de bibliothèques ambigus.')
    return {category: values[0] if len(values) == 1 else sorted(values) for category, values in sections.items()}


def machine(client):
    ident = client.get('/identity').get('machineIdentifier')
    if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',ident):
        raise SyncError('Identité serveur Plex invalide.')
    return ident


def parse_item(row, section, category, kind):
    if row.get('type') != kind:
        raise SyncError('Type de contenu Plex inattendu.')
    key = numeric_key(row.get('ratingKey'))
    title = text_value(row.get('title'))
    if not title.strip():
        raise SyncError('Titre Plex absent.')
    parent = numeric_key(row.get('parentRatingKey')) if kind in ('season','episode') else ''
    season = nonnegative(row.get('index')) if kind == 'season' else nonnegative(row.get('parentIndex')) if kind == 'episode' else None
    episode = nonnegative(row.get('index')) if kind == 'episode' else None
    year = row.get('year')
    year = year if isinstance(year,int) and not isinstance(year,bool) and 1<=year<=9999 else None
    added = None
    if row.get('addedAt') is not None:
        try:
            stamp = int(row['addedAt'])
            if 0 < stamp <= int(time.time())+86400:
                added = datetime.fromtimestamp(stamp,tz=utc.utc)
        except (ValueError,TypeError,OverflowError,OSError):
            pass
    genres, actors = tags(row,'Genre'), tags(row,'Role')
    # Never persist Plex paths, media parts, view counts or user-specific viewing data.
    gids = [g for g in tags(row,'Guid','id') if g.startswith(('imdb://','tmdb://','tvdb://','plex://'))]
    guid = text_value(row.get('guid'))
    if not guid.startswith(('plex://','imdb://','tmdb://','tvdb://','com.plexapp.agents.')):
        guid = ''
    from .posters import safe_source
    poster_source = safe_source(key, row.get('thumb')) if kind in ('movie','show') else ''
    return dict(plex_key=key,section_key=section,category=category,kind=kind,parent_key=parent,title=title,poster_source=poster_source,
                sort_title=normalize(title)[:500],year=year,summary=text_value(row.get('summary'),12000),
                genres=genres,actors=actors,external_ids=gids,guid=guid,
                actor_search=normalize(' | '.join(actors)),genre_search='|'+ '|'.join(normalize(g).replace('|','') for g in genres)+'|',
                season_number=season,episode_number=episode,added_at=added)


def snapshot(client):
    ident, sections = machine(client), section_map(client)
    rows = {}
    expected_counts = {}
    for category,section in ((category, key) for category, keys in sections.items() for key in library_ids(keys)):
        types = [(1,'movie')] if category in ('films','anime') else [(2,'show'),(3,'season'),(4,'episode')]
        for type_id,kind in types:
            count=0
            for raw in client.pages(section,type_id):
                row = parse_item(raw,section,category,kind)
                key = row['plex_key']
                if key in rows or len(rows)>=MAX_ITEMS:
                    raise SyncError('Doublon global ou taille maximale atteinte.')
                rows[key]=row
                count+=1
                if kind == 'show' and 'leafCount' in raw:
                    expected_counts[key] = nonnegative(raw['leafCount'])
            if count == 0:
                raise SyncError('Bibliothèque ou niveau de contenu vide : publication refusée.')
    episode_counts=Counter()
    for row in rows.values():
        if row['parent_key']:
            parent = rows.get(row['parent_key'])
            expected = 'show' if row['kind']=='season' else 'season'
            if not parent or parent['category']!=row['category'] or parent['section_key']!=row['section_key'] or parent['kind']!=expected:
                raise SyncError('Saison ou épisode sans parent valide.')
            if row['kind']=='episode':
                if row['season_number'] != parent['season_number']:
                    raise SyncError('Numéro de saison incohérent.')
                episode_counts[parent['parent_key']]+=1
    if any(episode_counts[k]!=n for k,n in expected_counts.items()):
        raise SyncError('Nombre d’épisodes différent du nombre annoncé par Plex.')
    if machine(client)!=ident or section_map(client)!=sections:
        raise SyncError('Serveur ou bibliothèques modifiés pendant la collecte.')
    return ident, sections, rows


def counts_for(rows):
    counts=Counter(f"{r['category']}:{r['kind']}" for r in rows)
    return dict(sorted(counts.items()))


@transaction.atomic
def publish(job_id, ident, sections, rows):
    from .mobile import before_publish, after_publish
    mobile_before = before_publish()
    job = SyncJob.objects.get(pk=job_id,status='running')
    state = CatalogState.objects.filter(pk=1).first()
    if state and (state.server_id != ident or state.sections != sections):
        raise SyncError('Identité Plex ou bibliothèques changées : intervention nécessaire.')
    old = {r.plex_key:r for r in CatalogItem.objects.all()}
    active = {k:r for k,r in old.items() if r.active}
    lost = set(active)-set(rows)
    totals=Counter((r.category,r.kind) for r in active.values())
    losses=Counter((active[k].category,active[k].kind) for k in lost)
    if any(n*100>30*totals[g] for g,n in losses.items()):
        raise SyncError('Plus de 30 % de disparitions dans une catégorie/niveau : catalogue conservé.')
    retire, decisions = inspect(old, rows, ident)
    # Replacements are real removals, never a loophole in the mass-loss protection.
    lost |= retire & set(active)
    losses=Counter((active[k].category,active[k].kind) for k in lost)
    if any(n*100>30*totals[g] for g,n in losses.items()):
        raise SyncError('Plus de 30 % de disparitions ou remplacements : catalogue conservé.')
    updates = metadata_updates(old, rows, retire)
    now=timezone.now()
    events = [event_for(active[k], old, 'removed', now, job.pk) for k in sorted(lost)]
    # Retire old keys without deleting internal PKs, links or event history.
    # Synthetic keys are outside the numeric Plex namespace; keep old family links isolated.
    retired_keys = {k:f'retired:{old[k].pk}' for k in retire}
    for k in retire:
        obj = old[k]
        obj.plex_key = retired_keys[k]
        obj.parent_key = retired_keys.get(obj.parent_key, obj.parent_key)
        if obj.active:
            obj.active=False; obj.removed_at=now
    if retire:
        CatalogItem.objects.bulk_update([old[k] for k in retire], ['plex_key','parent_key','active','removed_at'], batch_size=50)
    old = {k:v for k,v in old.items() if k not in retire}
    returned = set(rows) & (set(old)-set(active))
    fresh, changed = [],[]
    fields=list(next(iter(rows.values()))) if rows else []
    if not fields:
        raise SyncError('Instantané vide : publication refusée.')
    for key,row in rows.items():
        obj=old.get(key)
        if obj is None:
            fresh.append(CatalogItem(**row,first_seen=now,last_seen=now))
        else:
            for field,value in row.items():
                setattr(obj,field,value)
            obj.active=True
            obj.last_seen=now
            obj.removed_at=None
            changed.append(obj)
    CatalogItem.objects.bulk_create(fresh,batch_size=100)
    if changed:
        CatalogItem.objects.bulk_update(changed,[f for f in fields if f!='plex_key']+['active','last_seen','removed_at'],batch_size=50)
    for obj in (active[k] for k in lost-retire):
        obj.active=False
        obj.removed_at=now
    if lost-retire:
        CatalogItem.objects.bulk_update([active[k] for k in lost-retire],['active','removed_at'],batch_size=100)
    # SQLite bulk_create populates primary keys on the supported Django/SQLite stack.
    current = {**old, **{obj.plex_key:obj for obj in fresh}}
    for obj in fresh:
        event = event_for(obj, current, 'added', now, job.pk, baseline=state is None)
        if event is not None:
            if obj.plex_key in retire:
                event.event_at=now;event.date_source='detected'
            events.append(event)
    for key in sorted(returned):
        events.append(event_for(current[key], current, 'returned', now, job.pk))
    CatalogEvent.objects.bulk_create(events,batch_size=100)
    counts=counts_for(rows.values())
    after_publish(mobile_before, job.pk)
    CatalogState.objects.update_or_create(pk=1,defaults=dict(server_id=ident,sections=sections,last_success=now,counts=counts))
    job.status='success';job.finished_at=now;job.message='Catalogue publié intégralement.'
    job.counts=counts;job.added=len(set(rows)-(set(active)-retire));job.removed=len(lost)
    job.save()
    from .automation import reconcile, review_changed_links
    review_changed_links(updates)
    reconcile()
    finish(decisions)
    record_metadata_updates(updates, ident, job.pk, now)


def run_job(job_id, client_factory=PlexClient):
    try:
        ident,sections,rows=snapshot(client_factory())
        publish(job_id,ident,sections,rows)
    except IdentityConflict as exc:
        # Publication rolled back. Record conflict data separately, atomically with job failure.
        with transaction.atomic():
            record_conflicts(exc.entries, job_id)
            SyncJob.objects.filter(pk=job_id,status='running').update(status='failed',finished_at=timezone.now(),message=str(exc))
    except Exception as exc:
        # Never log arbitrary exception text, URLs, responses or credentials.
        message=str(exc) if isinstance(exc,SyncError) else 'Erreur interne de collecte ou publication. Catalogue conservé.'
        SyncJob.objects.filter(pk=job_id,status='running').update(status='failed',finished_at=timezone.now(),message=message)
