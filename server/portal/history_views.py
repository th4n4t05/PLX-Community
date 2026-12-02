from datetime import date, datetime, time, timedelta
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from .catalog_models import CatalogEvent, CatalogState, CATEGORIES, KINDS, EVENT_TYPES
from .plex_sync import normalize

PERIODS = [('7','7 derniers jours'),('previous','7 jours précédents'),('30','30 derniers jours'),('all','Tout l’historique'),('custom','Période personnalisée')]


def period_query(qs, period, start, end, now):
    # now is aware UTC: rolling windows are exact elapsed hours, even across DST.
    qs = qs.filter(event_at__lte=now)
    if period == 'all':
        return qs, ''
    if period == 'custom':
        try:
            a,b = date.fromisoformat(start),date.fromisoformat(end)
            if a>b or a.year<1900 or b.year>9998:
                raise ValueError()
            tz = timezone.get_current_timezone()
            lo = datetime.combine(a,time.min,tzinfo=tz)
            hi = datetime.combine(b+timedelta(days=1),time.min,tzinfo=tz)
            return qs.filter(event_at__gte=lo,event_at__lt=hi), ''
        except (ValueError, OverflowError):
            return qs.none(), 'Indique deux dates valides, avec un début antérieur ou égal à la fin.'
    if period == 'previous':
        return qs.filter(event_at__gte=now-timedelta(days=14),event_at__lt=now-timedelta(days=7)), ''
    return qs.filter(event_at__gte=now-timedelta(days=30 if period=='30' else 7)), ''


def weekly_events(now):
    return CatalogEvent.objects.filter(event_at__gte=now-timedelta(days=7),event_at__lte=now)


def dashboard_context():
    state=CatalogState.objects.filter(pk=1).first()
    counts=state.counts if state else {}
    events=weekly_events(timezone.now())
    return dict(state=state, title_counts=[(label,counts.get(code+(':'+('movie' if code in ('films','anime') else 'show')),0)) for code,label in CATEGORIES],
        added_count=events.filter(action__in=['added','returned']).count(),removed_count=events.filter(action='removed').count(),
        latest=list(events.filter(action__in=['added','returned']).order_by('-event_at','-pk')[:5]))


@require_GET
@transaction.atomic
def changes(request, mode='history'):
    now=timezone.now()
    period=request.GET.get('period','7') if mode=='history' else '7'
    if period not in dict(PERIODS): period='7'
    start=request.GET.get('start','')[:10]; end=request.GET.get('end','')[:10]
    category=request.GET.get('category',''); kind=request.GET.get('kind','')
    action=request.GET.get('action',''); q=request.GET.get('q','').strip()[:150]
    sort=request.GET.get('sort','recent')
    qs,error=period_query(CatalogEvent.objects.all(),period,start,end,now)
    if mode=='new': qs=qs.filter(action__in=['added','returned'])
    elif mode=='removed': qs=qs.filter(action='removed')
    elif action in dict(EVENT_TYPES): qs=qs.filter(action=action)
    if q: qs=qs.filter(search_text__contains=normalize(q))
    if kind in dict(KINDS): qs=qs.filter(kind=kind)
    # Category counters describe the current period/search/type, before category selection.
    category_totals={r['category']:r['total'] for r in qs.values('category').annotate(total=Count('pk')).order_by()}
    if category in dict(CATEGORIES): qs=qs.filter(category=category)
    kind_totals={r['kind']:r['total'] for r in qs.values('kind').annotate(total=Count('pk')).order_by()}
    order={'recent':['-event_at','-pk'],'oldest':['event_at','pk'],'title':['search_text','event_at','pk']}.get(sort,['-event_at','-pk'])
    page=Paginator(qs.order_by(*order),40).get_page(request.GET.get('page'))
    params=request.GET.copy();params.pop('page',None)
    return render(request,'portal/history.html',dict(mode=mode,heading={'new':'Nouveautés','removed':'Suppressions','history':'Historique'}[mode],
        period=period,periods=PERIODS,start=start,end=end,error=error,q=q,category=category,kind=kind,action=action,sort=sort,
        categories=CATEGORIES,kinds=KINDS,actions=EVENT_TYPES,page=page,params=params.urlencode(),
        category_counts=[(label,category_totals.get(code,0)) for code,label in CATEGORIES],kind_counts=[(label,kind_totals.get(code,0)) for code,label in KINDS],
        state=CatalogState.objects.filter(pk=1).first()))
