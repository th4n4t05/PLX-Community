from django.utils.translation import gettext, pgettext
"""Native mobile presentation endpoints; existing session, MFA and CSRF gates remain authoritative."""
from django.contrib.auth.decorators import login_not_required
from django.core.paginator import Paginator
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse, Http404
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from . import mobile, mobile_release, request_views, history_views, automation_views, avatar_views
from .catalog_models import CatalogItem, CatalogEvent, CatalogState
from .request_models import ContentRequest, RequestEvent, RequestVote, OPEN_STATUSES
from .request_forms import ContentRequestForm
from .models import AvatarProfile, LibraryAvatar
from .automation_models import Notification


def chrome(request):
    return {"mobile_shell": any(tag in request.META.get("HTTP_USER_AGENT", "") for tag in ("PLXAndroid/2", "PLXAndroid/3"))}

def avatar_path(user):
    p=AvatarProfile.objects.filter(user=user).first()
    if p and p.personal: return f'/avatars/personnel/{user.pk}/'
    if p and p.library_id: return f'/avatars/bibliotheque/{p.library_id}/'
    return ''


def page(request, qs, serialize):
    p=Paginator(qs,40).get_page(request.GET.get('page','1'))
    return JsonResponse({'items':[serialize(x) for x in p], 'page':p.number, 'pages':p.paginator.num_pages, 'total':p.paginator.count})

@login_not_required
@require_GET
@transaction.atomic
def profile(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    u=request.user
    state=CatalogState.objects.filter(pk=1).first()
    return JsonResponse({'api':2,'user_id':u.pk,'username':u.username,'admin':u.is_superuser,
        'unread':Notification.objects.filter(recipient=u,read_at__isnull=True).count(),
        'avatar':avatar_path(u),'csrf':get_token(request),'plex_sync':state.last_success if state else None})

@login_not_required
@require_GET
@transaction.atomic
def detail(request,pk):
    err=mobile_release.ready(request)
    if err is not None:return err
    x=CatalogItem.objects.filter(pk=pk,active=True,kind__in=['movie','show']).first()
    if not x:return mobile.error('not_found',404)
    return JsonResponse({'id':x.pk,'title':x.title,'year':x.year,'summary':x.summary[:20000], 'genres':x.genres[:40], 'actors':x.actors[:100]})

@login_not_required
@require_GET
@transaction.atomic
def history(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    mode=request.GET.get('mode','history'); period=request.GET.get('period','7')
    if mode not in ('new','removed','history') or period not in ('7','30','all','previous'):return mobile.error('invalid_mode',400)
    qs,_=history_views.period_query(CatalogEvent.objects.all(),period if mode=='history' else '7','','',timezone.now())
    if mode=='new':qs=qs.filter(action__in=['added','returned'])
    if mode=='removed':qs=qs.filter(action='removed')
    return page(request,qs.order_by('-event_at','-pk'),lambda x:{'id':x.pk,'title':x.root_title,'subtitle':x.title,'kind':gettext(x.get_kind_display()),'kind_code':x.kind,'category':gettext(x.get_category_display()),'category_code':x.category,'action':pgettext('catalogue', 'Retour') if x.action == 'returned' else gettext(x.get_action_display()),'action_code':x.action,'date':x.event_at,'season':x.season_number,'episode':x.episode_number})

@login_not_required
@require_GET
@transaction.atomic
def requests_list(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    mode=request.GET.get('mode','mine'); qs=request_views.annotated(request.user)
    if mode=='mine':qs=qs.filter(Q(creator=request.user)|Q(ever_joined=True))
    elif mode=='community':qs=qs.exclude(status='cancelled')
    else:return mobile.error('invalid_mode',400)
    return page(request,qs.order_by('-created_at','-pk'),lambda x:{'id':x.pk,'title':x.title,'category':gettext(x.get_category_display()),'category_code':x.category,'kind':gettext(x.get_kind_display()),'kind_code':x.kind,'year':x.year,'status':gettext(x.get_status_display()),'status_code':x.status,'open':x.status in OPEN_STATUSES and not x.merged_into_id,'interest':x.my_interest,'votes':x.interest_count})

@login_not_required
@require_GET
@transaction.atomic
def request_detail(request,pk):
    err=mobile_release.ready(request)
    if err is not None:return err
    mode=request.GET.get('mode','mine'); qs=request_views.annotated(request.user)
    if mode=='mine':qs=qs.filter(Q(creator=request.user)|Q(ever_joined=True))
    elif mode=='community':qs=qs.exclude(status='cancelled')
    else:return mobile.error('invalid_mode',400)
    x=qs.filter(pk=pk).first()
    if not x:return mobile.error('not_found',404)
    ctx=request_views.detail_context(request,x,mode)
    return JsonResponse({'id':x.pk,'title':x.title,'status':gettext(x.get_status_display()),'status_code':x.status,'kind':gettext(x.get_kind_display()),'kind_code':x.kind,'category':gettext(x.get_category_display()),'category_code':x.category,'year':x.year,'season':x.season_number,'episode':x.episode_number,'interest':x.my_interest,'votes':x.interest_count,'open':x.status in OPEN_STATUSES and not x.merged_into_id,'private_comment':x.private_comment if ctx['show_private'] else '', 'notes':[{'text':n.text,'date':n.created_at} for n in ctx['notes'][:100]]})

@login_not_required
@require_POST
@transaction.atomic
def vote(request,pk):
    err=mobile_release.ready(request)
    if err is not None:return err
    x=ContentRequest.objects.filter(pk=pk).first()
    if not x:return mobile.error('not_found',404)
    action=request.POST.get('action')
    if action=='withdraw' and not x.votes.filter(user=request.user).exists():return mobile.error('not_found',404)
    if action=='join' and (x.status not in OPEN_STATUSES or x.merged_into_id):return mobile.error('closed',409)
    if action not in ('join','withdraw'):return mobile.error('invalid_action',400)
    response=request_views.vote(request,pk)
    return JsonResponse({'ok':True}) if response.status_code==302 else mobile.error('invalid_action',400)

@login_not_required
@require_POST
@transaction.atomic
def create(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    form=ContentRequestForm(request.POST)
    if not form.is_valid():return JsonResponse({'ok':False,'errors':{k:list(v) for k,v in form.errors.items()}})
    d=form.cleaned_data
    hits,definite,duplicates,duplicate_block=request_views.request_matches(d)
    fingerprint=request_views.review_fingerprint(request,d,hits,duplicates)
    blocked=definite or duplicate_block
    if request.POST.get('action')=='create' and not blocked:
        try: previous=signing.loads(request.POST.get('review',''),salt='plx.request.review',max_age=900)
        except signing.BadSignature: previous=None
        if previous==fingerprint:
            x=ContentRequest.objects.create(creator=request.user,normalized_title=request_views.title_key(d['title']),normalized_original=request_views.title_key(d['original_title']),**d)
            RequestEvent.objects.create(request=x,actor=request.user,status='pending')
            RequestVote.objects.create(request=x,user=request.user)
            return JsonResponse({'ok':True,'created':True,'id':x.pk})
    return JsonResponse({'ok':True,'created':False,'blocked':blocked,'hits':[h['root'].title for h in hits], 'duplicates':[r.title for r in duplicates], 'review':signing.dumps(fingerprint,salt='plx.request.review')})

@login_not_required
@require_GET
@transaction.atomic
def notices(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    return page(request,Notification.objects.filter(recipient=request.user).order_by('-created_at','-pk'),lambda x:{'id':x.pk,'text':gettext(x.text),'date':x.created_at,'read':x.read_at is not None})

@login_not_required
@require_POST
def read_notice(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    try: r=automation_views.read_notification(request)
    except Http404:return mobile.error('not_found',404)
    return JsonResponse({'ok':r.status_code==302})

@login_not_required
@require_GET
def avatars(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    return JsonResponse({'items':list(LibraryAvatar.objects.filter(active=True).values('id','name','category')[:250]),'avatar':avatar_path(request.user)})

@login_not_required
@require_POST
def avatar_choose(request):
    err=mobile_release.ready(request)
    if err is not None:return err
    if request.POST.get('action') not in ('library','reset','personal'):return mobile.error('invalid_action',400)
    r=avatar_views.choose(request)
    return JsonResponse({'ok':r.status_code==302,'avatar':avatar_path(request.user)})

@login_not_required
@require_POST
def logout(request):
    from django.contrib.auth import logout as end_session
    end_session(request)
    return JsonResponse({'ok':True})
