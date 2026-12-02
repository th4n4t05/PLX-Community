from django.core import signing
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from .accounts import current_admin
from .errors import forbidden
from .automation import schedule, candidates
from .automation_models import Notification
from .models import AdminEvent
from .request_models import ContentRequest, RequestEvent, RequestVote, RequestNote, OPEN_STATUSES
from .catalog_models import CatalogItem

TERMINAL = ('available','refused','cancelled')


def notification_count(request):
    return {'unread_notifications': Notification.objects.filter(recipient=request.user, read_at__isnull=True).count() if request.user.is_authenticated else 0}


@require_GET
def notifications(request):
    items = Notification.objects.filter(recipient=request.user).select_related('request')
    return render(request,'portal/notifications.html',{'page':Paginator(items,40).get_page(request.GET.get('page'))})


@require_POST
@transaction.atomic
def read_notification(request):
    qs = Notification.objects.filter(recipient=request.user,read_at__isnull=True)
    if request.POST.get('all') != '1':
        notice = get_object_or_404(Notification, recipient=request.user, pk=request.POST.get('id','0') if request.POST.get('id','').isascii() and request.POST.get('id','').isdigit() and len(request.POST['id'])<=18 else 0)
        qs = qs.filter(pk=notice.pk)
    qs.update(read_at=timezone.now())
    return redirect('notifications')


@require_POST
@transaction.atomic
def configure_schedule(request):
    actor = current_admin(request)
    if not actor: return forbidden(request)
    value = request.POST.get('interval','')
    if not value.isascii() or not value.isdigit() or len(value)>4 or not 15<=int(value)<=1440:
        return HttpResponseBadRequest(gettext('Fréquence : de 15 à 1440 minutes.'))
    config = schedule()
    config.enabled = request.POST.get('enabled')=='1'
    config.interval_minutes = int(value)
    config.save(update_fields=['enabled','interval_minutes'])
    AdminEvent.objects.create(actor=actor,actor_name=actor.username,target_name='Planification Plex',action='Configuration synchronisation')
    return redirect('catalog_admin')


def terminal_snapshot():
    return [(pk,status,updated.isoformat()) for pk,status,updated in ContentRequest.objects.filter(status__in=TERMINAL).order_by('pk').values_list('pk','status','updated_at')]


@require_http_methods(['GET','POST'])
@transaction.atomic
def purge(request):
    actor = current_admin(request)
    if not actor: return forbidden(request)
    snapshot = terminal_snapshot()
    counts = {status:sum(row[1]==status for row in snapshot) for status in TERMINAL}
    # Digest, not a list in the browser. Recheck the entire preview inside the write transaction.
    import hashlib, json
    fingerprint = hashlib.sha256(json.dumps(snapshot).encode()).hexdigest()
    token = signing.dumps([actor.pk,fingerprint],salt='plx.purge.terminal')
    ctx = {'counts':counts,'total':len(snapshot),'token':token,'preserved':ContentRequest.objects.exclude(status__in=TERMINAL).count()}
    if request.method=='POST':
        try:
            previous = signing.loads(request.POST.get('token',''),salt='plx.purge.terminal',max_age=600)
        except signing.BadSignature:
            previous = None
        if previous != [actor.pk,fingerprint] or request.POST.get('confirm')!='1':
            ctx['error']='Confirmation absente, expirée ou liste modifiée. Vérifie les nouveaux nombres.'
            return render(request,'portal/purge_requests.html',ctx,status=400)
        if snapshot:
            doomed = ContentRequest.objects.filter(status__in=TERMINAL)
            # Remove PROTECT dependants explicitly; detach merge references before deleting targets.
            ContentRequest.objects.filter(merged_into__in=doomed).update(merged_into=None)
            RequestEvent.objects.filter(request__in=doomed).delete()
            RequestVote.objects.filter(request__in=doomed).delete()
            RequestNote.objects.filter(request__in=doomed).delete()
            # Notification FK is CASCADE. No catalogue or account rows are touched.
            doomed.delete()
            AdminEvent.objects.create(actor=actor,actor_name=actor.username,target_name='Toutes demandes terminées',action=f'Nettoyage demandes : {len(snapshot)}')
        return render(request,'portal/purge_requests.html',{'deleted':len(snapshot),'preserved':ctx['preserved']})
    return render(request,'portal/purge_requests.html',ctx)


@require_GET
@transaction.atomic
def review_matches(request):
    if not current_admin(request): return forbidden(request)
    page = Paginator(ContentRequest.objects.filter(status__in=OPEN_STATUSES,merged_into__isnull=True).order_by('pk'),25).get_page(request.GET.get('page'))
    rows = [(item,[root for root,_ in candidates(item)]) for item in page]
    return render(request,'portal/match_review.html',{'rows':rows,'page':page})


@require_GET
@transaction.atomic
def picker(request,pk,mode):
    if not current_admin(request): return forbidden(request)
    from .request_views import title_key, matching_catalog_root
    item = get_object_or_404(ContentRequest,pk=pk,merged_into__isnull=True)
    q=request.GET.get('q',item.title).strip()[:150]
    key=title_key(q)
    if mode=='catalog':
        qs=CatalogItem.objects.filter(active=True,category=item.category,kind='movie' if item.kind=='movie' else 'show').order_by('sort_title','pk')
        if key: qs=qs.filter(sort_title__contains=key)
        results=[r for r in qs[:200] if matching_catalog_root(item,r.pk)]
    else:
        qs=ContentRequest.objects.filter(status__in=OPEN_STATUSES,merged_into__isnull=True,category=item.category,kind=item.kind,season_number=item.season_number,episode_number=item.episode_number).exclude(pk=pk)
        if item.year is not None: qs=qs.filter(Q(year=item.year)|Q(year__isnull=True))
        if key: qs=qs.filter(Q(normalized_title__contains=key)|Q(normalized_original__contains=key))
        results=list(qs.annotate(interest_count=Count('votes',filter=Q(votes__active=True))).order_by('normalized_title','pk')[:200])
    return render(request,'portal/request_picker.html',{'item':item,'mode':mode,'q':q,'results':results})
