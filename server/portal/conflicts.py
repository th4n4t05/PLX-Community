"""Plex-authoritative metadata; exact one-use approvals for structural changes."""
import hashlib
import json
from collections import defaultdict
from django.utils import timezone
from .conflict_models import SyncConflict
from .models import AdminEvent

LIVE = ('pending', 'approved_same', 'approved_replace')
STRUCTURE = ('kind', 'section_key', 'category', 'parent_key', 'season_number', 'episode_number')
IDENTITY = ('plex_key', *STRUCTURE, 'title', 'year', 'guid', 'external_ids')


class IdentityConflict(Exception):
    def __init__(self, entries):
        self.entries = entries
        super().__init__('Conflit d’identité Plex : validation administrative nécessaire.')


def identity(obj):
    data = {f: obj[f] if isinstance(obj, dict) else getattr(obj, f) for f in IDENTITY}
    data['external_ids'] = sorted(set(data['external_ids']))
    return data


def needs_review(a, b):
    """Plex is authoritative for metadata. Only structural changes require review."""
    return any(a[f] != b[f] for f in STRUCTURE)


def metadata_updates(old, rows, retire):
    """Capture actual metadata identity changes before mutating the in-memory objects."""
    updates = []
    for key in sorted((set(old) & set(rows)) - set(retire)):
        a, b = identity(old[key]), identity(rows[key])
        if not needs_review(a, b) and a != b:
            updates.append((old[key].pk, a, b))
    return updates


def record_metadata_updates(updates, server, job_id, now):
    """Informational audit, atomically committed with the catalogue; never a live conflict."""
    SyncConflict.objects.bulk_create([
        SyncConflict(fingerprint=hashlib.sha256(json.dumps([server, pk, a, b], sort_keys=True).encode()).hexdigest(),
                     plex_key=b['plex_key'], old_identity=a, new_identity=b, affected_count=1,
                     same_allowed=True, status='applied', decision='auto', decided_by='Système',
                     decided_at=now, applied_at=now, last_seen=now, job_id=job_id)
        for pk, a, b in updates
    ], batch_size=100)


def subtree(key, children):
    seen, todo = set(), [key]
    while todo:
        k = todo.pop()
        if k not in seen:
            seen.add(k)
            todo.extend(children.get(k, ()))
    return seen


def inspect(old, rows, server):
    """Called within publication transaction. Return replacement keys and decisions to consume."""
    kids = defaultdict(list)
    for k, obj in old.items():
        if obj.parent_key:
            kids[obj.parent_key].append(k)
    live = {c.fingerprint: c for c in SyncConflict.objects.filter(status__in=LIVE).order_by('pk')}
    entries, used, retire = [], [], set()
    covered = set()  # Pending structural ancestor already covers its old subtree.
    # Roots before children: a replacement explicitly includes the old subtree.
    rank = {'movie': 0, 'show': 0, 'season': 1, 'episode': 2}
    for k in sorted(set(old) & set(rows), key=lambda k: (rank[old[k].kind], k)):
        if k in retire or k in covered:
            continue
        a, b = identity(old[k]), identity(rows[k])
        if not needs_review(a, b):
            continue
        affected = subtree(k, kids)
        # Bind replacement to old PK/identity and current incoming identity of EVERY affected key.
        footprint = [(key, old[key].pk, identity(old[key]), identity(rows[key]) if key in rows else None) for key in sorted(affected)]
        digest = hashlib.sha256(json.dumps([server, footprint], sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        same_allowed = all(a[f] == b[f] for f in STRUCTURE)
        entry = dict(fingerprint=digest, plex_key=k, old_identity=a, new_identity=b, affected_count=len(affected), same_allowed=same_allowed)
        decision = live.get(digest)
        if decision and decision.status == 'approved_replace':
            retire.update(affected); used.append(decision)
        elif decision and decision.status == 'approved_same' and same_allowed:
            used.append(decision)
        else:
            entries.append(entry)
            if not same_allowed:
                covered.update(affected)
    if entries:
        # Preserve already approved but unapplied decisions while other conflicts wait.
        raise IdentityConflict(entries + [dict(fingerprint=d.fingerprint, plex_key=d.plex_key, old_identity=d.old_identity,
             new_identity=d.new_identity, affected_count=d.affected_count, same_allowed=d.same_allowed) for d in used])
    return retire, used


def record_conflicts(entries, job_id):
    now = timezone.now()
    SyncConflict.objects.filter(status__in=LIVE).exclude(fingerprint__in=[e['fingerprint'] for e in entries]).update(status='superseded')
    for entry in entries:
        existing = SyncConflict.objects.filter(fingerprint=entry['fingerprint'], status__in=LIVE).first()
        if existing:
            existing.last_seen = now; existing.job_id = job_id
            existing.save(update_fields=['last_seen', 'job_id'])
        else:
            SyncConflict.objects.create(**entry, last_seen=now, job_id=job_id)


def finish(used):
    now = timezone.now()
    ids = [d.pk for d in used]
    SyncConflict.objects.filter(status__in=LIVE).exclude(pk__in=ids).update(status='superseded')
    SyncConflict.objects.filter(pk__in=ids).update(status='applied', applied_at=now)
    for decision in used:
        AdminEvent.objects.create(actor_name='Système', target_name=f'Plex {decision.plex_key}', action='Résolution Plex appliquée')
