"""Pilot: public catalogue metadata only, for authenticated standard accounts.
Changes are committed in the same transaction as Plex publication.
"""
from datetime import timedelta
import hashlib
import re
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from .catalog_models import CatalogItem
from .mobile_models import MobileState, MobileChange, MobileDevice
from .accounts import security

FIELDS = ('id','plex_key','parent_key','kind','category','title','year','season_number','episode_number','added_at')
QUERY_FIELDS=FIELDS+('guid','poster_source')
PAGE=200

def payload(row):
    data = {field: row[field] for field in FIELDS}
    from .posters import filename
    from types import SimpleNamespace
    data['poster'] = filename(SimpleNamespace(pk=row['id'],plex_key=row['plex_key'],guid=row.get('guid',''),poster_source=row.get('poster_source',''))) or '' if row['kind'] in ('movie','show') else ''
    data['added_at'] = data['added_at'].isoformat() if data['added_at'] else None
    return data

def catalogue():
    return CatalogItem.objects.filter(active=True).values(*QUERY_FIELDS).order_by('id')

def before_publish():
    # Journal starts only when the pilot is enabled. Enabling rotates generation.
    if not MobileState.objects.filter(pk=1, enabled=True).exists():
        return None
    return {row['id']: payload(row) for row in catalogue().iterator(chunk_size=500)}

def after_publish(before, job_id):
    if before is None:
        return
    state = MobileState.objects.get(pk=1)
    now = timezone.now()
    batch = []
    for row in catalogue().iterator(chunk_size=500):
        pk = row['id']; data = payload(row)
        if before.pop(pk, None) != data:
            state.revision += 1
            batch.append(MobileChange(revision=state.revision, item_id=pk, payload=data, created_at=now, job_id=job_id))
    for pk in sorted(before):
        state.revision += 1
        batch.append(MobileChange(revision=state.revision, item_id=pk, payload=None, created_at=now, job_id=job_id))
    MobileChange.objects.bulk_create(batch, batch_size=100)
    cutoff = now - timedelta(days=90)
    expired = MobileChange.objects.filter(created_at__lt=cutoff)
    last = expired.order_by('-revision').values_list('revision', flat=True).first()
    if last is not None:
        state.floor = max(state.floor, last)
        MobileChange.objects.filter(revision__lte=state.floor).delete()
    state.save(update_fields=['revision','floor'])

def error(code, status):
    return JsonResponse({'error':code}, status=status)

def authorized(request):
    raw = request.headers.get('Authorization','')
    if not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43}', raw):
        return False
    device = MobileDevice.objects.select_related('user').filter(digest=hashlib.sha256(raw[7:].encode()).hexdigest(), expires_at__gt=timezone.now()).first()
    if not device or not device.user.is_active or device.user.is_superuser or not device.user.has_usable_password():
        return False
    s = security(device.user)
    return not (s and (s.must_change_password or s.security_blocked)) and device.account_generation == (s.generation if s else 0)

def number(request, key, default=None):
    value = request.GET.get(key, default)
    if value is None or not re.fullmatch(r'[0-9]{1,18}',str(value)):
        raise ValueError(key)
    return int(value)

@login_not_required
@require_GET
@transaction.atomic
def sync(request):
    if not authorized(request):
        return error('unauthorized',401)
    return sync_response(request)

def sync_response(request):
    state = MobileState.objects.filter(pk=1, enabled=True).first()
    if not state:
        return error('pilot_disabled',503)
    base = {'generation':str(state.generation),'head':state.revision,'server_time':timezone.now().isoformat(),'api':1}
    mode = request.GET.get('mode','snapshot')
    try:
        if mode == 'snapshot':
            after = number(request,'after',0)
            if after or 'head' in request.GET:
                if request.GET.get('generation') != base['generation'] or number(request,'head') != state.revision:
                    return error('reset_required',409)
            rows = list(catalogue().filter(id__gt=after)[:PAGE+1])
            return JsonResponse(dict(base, items=[payload(row) for row in rows[:PAGE]], more=len(rows)>PAGE, next=rows[min(len(rows),PAGE)-1]['id'] if rows else after))
        if mode == 'delta':
            cursor = number(request,'cursor')
            if request.GET.get('generation') != base['generation'] or not state.floor <= cursor <= state.revision:
                return error('reset_required',409)
            rows = list(MobileChange.objects.filter(revision__gt=cursor).order_by('revision')[:PAGE+1])
            return JsonResponse(dict(base, changes=[{'revision':r.revision,'id':r.item_id,'item':r.payload} for r in rows[:PAGE]],more=len(rows)>PAGE,next=rows[min(len(rows),PAGE)-1].revision if rows else cursor))
    except ValueError:
        return error('invalid_cursor',400)
    return error('invalid_mode',400)
