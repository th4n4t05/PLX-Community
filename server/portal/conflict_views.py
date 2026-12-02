from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from .accounts import current_admin
from .errors import forbidden
from .conflict_models import SyncConflict
from .conflicts import LIVE
from .catalog_models import SyncJob
from .models import AdminEvent


@require_GET
@transaction.atomic
def anomalies(request):
    if not current_admin(request):
        return forbidden(request)
    archived = request.GET.get('history') == '1'
    qs = SyncConflict.objects.all() if archived else SyncConflict.objects.filter(status__in=LIVE)
    return render(request, 'portal/conflicts.html', {'page':Paginator(qs, 20).get_page(request.GET.get('page')),
        'history':archived, 'busy':SyncJob.objects.filter(status__in=['queued','running']).exists()})


@require_POST
@transaction.atomic
def decide(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    if SyncJob.objects.filter(status__in=['queued','running']).exists():
        return HttpResponseBadRequest('Une synchronisation est en cours. Actualise puis réessaie.')
    conflict = get_object_or_404(SyncConflict, pk=pk, status__in=LIVE)
    action = request.POST.get('decision')
    if request.POST.get('confirm') != '1' or request.POST.get('fingerprint') != conflict.fingerprint:
        return HttpResponseBadRequest('Confirmation absente ou obsolète.')
    if action not in ('same','replace','undo') or (action=='same' and not conflict.same_allowed):
        return HttpResponseBadRequest('Décision incompatible avec cette anomalie.')
    if action=='undo' and conflict.status=='pending':
        return redirect('sync_conflicts')
    conflict.status = {'same':'approved_same','replace':'approved_replace','undo':'pending'}[action]
    conflict.decision=action if action != 'undo' else ''
    conflict.decided_by=actor.username;conflict.decided_at=timezone.now()
    conflict.save(update_fields=['status','decision','decided_by','decided_at'])
    AdminEvent.objects.create(actor=actor, actor_name=actor.username, target_name=f'Plex {conflict.plex_key}',
        action={'same':'Plex : correction validée','replace':'Plex : remplacement validé','undo':'Plex : validation retirée'}[action])
    return redirect('sync_conflicts')
