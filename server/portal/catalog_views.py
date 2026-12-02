from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.urls import reverse
from urllib.parse import urlencode
from .conflict_models import CatalogPreference, SyncConflict
from .conflicts import LIVE
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_GET, require_POST
from .catalog_models import CatalogItem, CatalogState, SyncJob, CATEGORIES, KINDS
from .accounts import current_admin
from .errors import forbidden
from .plex_sync import normalize

PAGE_SIZES = (10,20,40,50,100,150)
FILTER_KEYS = ('q','actor','genre','category','year','sort')


@require_POST
@transaction.atomic
def preferences(request):
    size = request.POST.get('page_size','')
    display = request.POST.get('display','')
    if size not in tuple(map(str,PAGE_SIZES)) or display not in ('grid','list'):
        return HttpResponseBadRequest('Préférences invalides.')
    CatalogPreference.objects.update_or_create(user=request.user,defaults={'page_size':int(size),'display':display})
    params={k:request.POST.get(k,'')[:150] for k in FILTER_KEYS if request.POST.get(k)}
    return redirect(reverse('catalogue')+('?' + urlencode(params) if params else ''))


@require_GET
@transaction.atomic
def catalogue(request):
    base=CatalogItem.objects.filter(active=True,kind__in=['movie','show'])
    q=request.GET.get('q','').strip()[:150]
    actor=request.GET.get('actor','').strip()[:150]
    genre=request.GET.get('genre','').strip()[:150]
    category=request.GET.get('category','')
    year=request.GET.get('year','')
    sort=request.GET.get('sort','title')
    genres=sorted({g for values in base.values_list('genres',flat=True) for g in values},key=normalize)
    years=list(base.exclude(year=None).order_by('-year').values_list('year',flat=True).distinct())
    items=base
    if q:
        n=normalize(q)
        items=items.filter(Q(sort_title__contains=n)|Q(actor_search__contains=n))
    if actor:
        items=items.filter(actor_search__contains=normalize(actor))
    if genre in genres:
        items=items.filter(genre_search__contains='|'+normalize(genre).replace('|','')+'|')
    if category in dict(CATEGORIES):
        items=items.filter(category=category)
    if year.isascii() and year.isdigit() and len(year)<=4:
        items=items.filter(year=int(year))
    order={'title':['sort_title','pk'],'recent':['-added_at','sort_title','pk'],'year':['-year','sort_title','pk']}.get(sort,['sort_title','pk'])
    pref=CatalogPreference.objects.filter(user=request.user).first()
    size=pref.page_size if pref and pref.page_size in PAGE_SIZES else 40
    display=request.GET.get('view',pref.display if pref else 'grid')
    if display not in ('grid','list'): display='grid'
    page=Paginator(items.order_by(*order),size).get_page(request.GET.get('page'))
    params=request.GET.copy();params.pop('page',None);params['view']=display
    return render(request,'portal/catalogue.html',dict(page=page,q=q,actor=actor,genre=genre,category=category,year=year,sort=sort,
        genres=genres,years=years,categories=CATEGORIES,display=display,page_size=size,page_sizes=PAGE_SIZES,params=params.urlencode(),state=CatalogState.objects.filter(pk=1).first()))

@require_GET
@transaction.atomic
def detail(request,pk):
    item=get_object_or_404(CatalogItem,pk=pk,active=True,kind__in=['movie','show'])
    seasons=[]
    if item.kind=='show':
        children=list(CatalogItem.objects.filter(active=True,parent_key=item.plex_key,kind='season').order_by('season_number','pk'))
        episodes=CatalogItem.objects.filter(active=True,parent_key__in=[s.plex_key for s in children],kind='episode').order_by('episode_number','pk')
        grouped={s.plex_key:[] for s in children}
        for ep in episodes:
            grouped[ep.parent_key].append(ep)
        seasons=[(s,grouped[s.plex_key]) for s in children]
    return render(request,'portal/catalog_detail.html',dict(item=item,seasons=seasons))

@require_GET
@transaction.atomic
def sync_admin(request):
    if not current_admin(request):
        return forbidden(request)
    from .automation import schedule, next_due
    from .posters import cache_stats
    from django.utils import timezone
    config=schedule()
    state=CatalogState.objects.filter(pk=1).first()
    jobs=list(SyncJob.objects.order_by('-pk')[:30])
    count_rows=[]
    if state:
        for key,count in state.counts.items():
            category,kind=key.split(':',1)
            count_rows.append((dict(CATEGORIES).get(category,category),dict(KINDS).get(kind,kind),count))
    return render(request,'portal/catalog_admin.html',dict(state=state,jobs=jobs,count_rows=count_rows,poster_stats=cache_stats(),config=config,due=next_due(config,jobs[0] if jobs else None,timezone.now()),
        conflict_count=SyncConflict.objects.filter(status__in=LIVE).count(),busy=SyncJob.objects.filter(status__in=['queued','running']).exists(),categories=CATEGORIES))

@require_POST
@transaction.atomic
def request_sync(request):
    actor=current_admin(request)
    if not actor:
        return forbidden(request)
    if not SyncJob.objects.filter(status__in=['queued','running']).exists():
        SyncJob.objects.create(requested_by=actor.username)
    return redirect('catalog_admin')
