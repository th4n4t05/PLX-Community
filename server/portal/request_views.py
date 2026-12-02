from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count, Exists, OuterRef, Subquery
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponseBadRequest
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from .accounts import current_admin
from .errors import forbidden
from .catalog_models import CatalogItem, CATEGORIES, KINDS
from .request_models import ContentRequest, RequestEvent, REQUEST_STATUSES, OPEN_STATUSES, RequestVote, RequestNote
from .request_forms import ContentRequestForm
from .plex_sync import normalize


def title_key(s):
    return ' '.join(normalize(s).split())


def request_matches(d):
    """Check current catalogue and open requests; never infer completeness."""
    keys = {title_key(d['title']), title_key(d['original_title'])} - {''}
    roots = CatalogItem.objects.filter(active=True, category=d['category'], kind='movie' if d['kind']=='movie' else 'show')
    # Catalogue does not retain original title separately. Compare known titles only.
    hits = []
    for root in roots.only('pk','plex_key','title','year','kind'):
        if title_key(root.title) not in keys:
            continue
        target = root
        if d['kind'] in ('season','episode'):
            season = CatalogItem.objects.filter(active=True,kind='season',category=d['category'],parent_key=root.plex_key,season_number=d['season_number']).first()
            if not season:
                continue
            target = season
            if d['kind']=='episode':
                target = CatalogItem.objects.filter(active=True,kind='episode',category=d['category'],parent_key=season.plex_key,episode_number=d['episode_number']).first()
                if not target:
                    continue
        hits.append({'root':root,'target':target,'same_year':d['year'] is not None and root.year==d['year']})
    # One exact title/year/movie or episode: sufficient for blocking redundant creation.
    # A show/season is never considered complete solely from its existence.
    definite = d['kind'] in ('movie','episode') and sum(h['same_year'] for h in hits)==1
    duplicates = list(ContentRequest.objects.filter(status__in=OPEN_STATUSES,category=d['category'],kind=d['kind'],season_number=d['season_number'],episode_number=d['episode_number']).filter(Q(normalized_title__in=keys)|Q(normalized_original__in=keys)).order_by('pk'))
    # Same known year OR both unspecified: require clarification rather than duplicate.
    duplicate_block = any(r.year == d['year'] for r in duplicates)
    return hits, definite, duplicates, duplicate_block


@require_http_methods(['GET','POST'])
@transaction.atomic
def create(request):
    form=ContentRequestForm(request.POST if request.method=='POST' else None)
    ctx={'form':form}
    if request.method=='POST' and form.is_valid():
        d=form.cleaned_data
        hits, definite, duplicates, duplicate_block=request_matches(d)
        ctx.update(checked=True,hits=hits,definite=definite,duplicates=duplicates,duplicate_block=duplicate_block,blocked=definite or duplicate_block)
        if request.POST.get('action')=='create' and not (definite or duplicate_block):
            # If the form was changed since checking, require a new review of exact values.
            from django.core import signing
            try:
                previous=signing.loads(request.POST.get('review',''),salt='plx.request.review',max_age=900)
            except signing.BadSignature:
                previous=None
            # Sign only a digest of private inputs, not private contents in client token.
            if previous==review_fingerprint(request,d,hits,duplicates):
                item=ContentRequest.objects.create(creator=request.user,normalized_title=title_key(d['title']),normalized_original=title_key(d['original_title']),**d)
                RequestEvent.objects.create(request=item,actor=request.user,status='pending')
                RequestVote.objects.create(request=item,user=request.user)
                return redirect('my_requests')
            ctx['review_changed']=True
        from django.core import signing
        ctx['review']=signing.dumps(review_fingerprint(request,d,hits,duplicates),salt='plx.request.review')
    return render(request,'portal/request_create.html',ctx)


def review_fingerprint(request,d,hits,duplicates):
    import json
    from django.utils.crypto import salted_hmac
    return salted_hmac('plx.request.form',json.dumps([request.user.pk,d,sorted((h['root'].pk,h['root'].title,h['root'].year,h['target'].pk,h['target'].title) for h in hits), [(r.pk,r.title,r.year) for r in duplicates]],sort_keys=True,ensure_ascii=False),algorithm='sha256').hexdigest()


def annotated(user):
    own = RequestVote.objects.filter(request_id=OuterRef('pk'), user=user)
    return ContentRequest.objects.annotate(
        interest_count=Count('votes', filter=Q(votes__active=True), distinct=True),
        my_interest=Exists(own.filter(active=True)),
        ever_joined=Exists(own),
        my_joined_at=Subquery(own.values('joined_at')[:1]),
    )


@transaction.atomic
def listing(request, mode):
    qs=annotated(request.user)
    if mode=='mine':
        qs=qs.filter(Q(creator=request.user)|Q(ever_joined=True))
    elif mode=='community':
        qs=qs.exclude(status='cancelled')
    else:
        qs=qs.select_related('creator')
    q=request.GET.get('q','').strip()[:150]
    if q:
        condition=Q(normalized_title__contains=title_key(q))
        # Original title is private; only admin or owner may search it.
        if mode=='admin': condition |= Q(normalized_original__contains=title_key(q))
        elif mode=='mine': condition |= Q(creator=request.user, normalized_original__contains=title_key(q))
        qs=qs.filter(condition)
    category=request.GET.get('category','')
    kind=request.GET.get('kind','')
    status=request.GET.get('status','')
    if category in dict(CATEGORIES): qs=qs.filter(category=category)
    if kind in dict(KINDS): qs=qs.filter(kind=kind)
    if status in dict(REQUEST_STATUSES): qs=qs.filter(status=status)
    order=request.GET.get('sort','recent')
    ordering={'title':['normalized_title','pk'], 'popular':['-interest_count','-created_at','-pk'], 'updated':['-updated_at','-pk'], 'status':['status','-created_at','-pk'], 'category':['category','normalized_title','pk']}
    qs=qs.order_by(*ordering.get(order,['-created_at','-pk']))
    page=Paginator(qs,40).get_page(request.GET.get('page'))
    params=request.GET.copy();params.pop('page',None)
    return render(request,'portal/request_list.html',dict(mode=mode,page=page,q=q,category=category,kind=kind,status=status,sort=order,categories=CATEGORIES,kinds=KINDS,statuses=REQUEST_STATUSES,params=params.urlencode(),open_statuses=OPEN_STATUSES))

@require_GET
def mine(request): return listing(request,'mine')

@require_GET
def community(request): return listing(request,'community')

@require_GET
def admin_list(request):
    if not current_admin(request): return forbidden(request)
    return listing(request,'admin')


def detail_context(request,item,mode):
    owner = item.creator_id==request.user.pk
    admin = mode=='admin'
    personal = mode=='mine'
    notes = item.notes.all() if admin else item.notes.filter(Q(scope='public') | Q(scope='private',recipient=request.user)) if personal else item.notes.filter(scope='public')
    from .models import AdminEvent
    link_review = admin and not item.linked_catalog_id and item.status == "available" and AdminEvent.objects.filter(target_name=f"Demande {item.pk}", action="Lien Plex à revérifier").exists()
    return dict(item=item, admin_mode=admin, personal=personal, show_private=admin or (personal and owner), owner=owner, link_review=link_review,
                notes=notes, open_statuses=OPEN_STATUSES, statuses=REQUEST_STATUSES,
                voters=item.votes.select_related('user').order_by('joined_at') if admin else [],
                participants=item.votes.select_related('user').order_by('user__username') if admin else [])

@require_GET
@transaction.atomic
def own_detail(request,pk):
    item=get_object_or_404(annotated(request.user).filter(Q(creator=request.user)|Q(ever_joined=True)),pk=pk)
    return render(request,'portal/request_detail.html',detail_context(request,item,'mine'))

@require_GET
@transaction.atomic
def community_detail(request,pk):
    item=get_object_or_404(annotated(request.user).exclude(status='cancelled'),pk=pk)
    return render(request,'portal/request_detail.html',detail_context(request,item,'community'))

@require_GET
@transaction.atomic
def admin_detail(request,pk):
    if not current_admin(request): return forbidden(request)
    item=get_object_or_404(annotated(request.user).select_related('creator','linked_catalog','merged_into'),pk=pk)
    return render(request,'portal/request_detail.html',detail_context(request,item,'admin'))


def touch(item):
    item.save(update_fields=['updated_at'])


def set_status(item,status,actor):
    if item.status==status:
        return
    item.status=status
    if status=='available':
        item.available_at=timezone.now()
    else:
        item.available_at=None
        item.linked_catalog=None
    item.save(update_fields=['status','available_at','linked_catalog','updated_at'])
    RequestEvent.objects.create(request=item,actor=actor,status=status)
    from .automation import notify_status
    notify_status(item)


def withdraw(item,user):
    vote=item.votes.filter(user=user,active=True).first()
    if not vote: return
    vote.active=False;vote.save(update_fields=['active','updated_at'])
    if item.status in OPEN_STATUSES and not item.votes.filter(active=True).exists():
        set_status(item,'cancelled',user)
    else:
        touch(item)

@require_POST
@transaction.atomic
def vote(request,pk):
    item=get_object_or_404(ContentRequest,pk=pk)
    action=request.POST.get('action')
    if action=='join' and item.status in OPEN_STATUSES and not item.merged_into_id:
        membership,created=RequestVote.objects.get_or_create(request=item,user=request.user)
        if not created and not membership.active:
            membership.active=True;membership.save(update_fields=['active','updated_at'])
            touch(item)
        elif created: touch(item)
    elif action=='withdraw':
        withdraw(item,request.user)
    elif action!='join':
        return HttpResponseBadRequest('Action inconnue.')
    if action=='withdraw': return redirect('my_requests')
    if item.votes.filter(user=request.user).exists(): return redirect('my_request_detail',pk=pk)
    return redirect('community_requests')

@require_POST
@transaction.atomic
def cancel(request,pk):
    # Legacy owner-only endpoint: creator withdraws interest, never cancels others' votes.
    item=get_object_or_404(ContentRequest,pk=pk,creator=request.user)
    if request.POST.get('confirm')=='1':
        withdraw(item,request.user)
    return redirect('my_request_detail',pk=pk)


from .request_forms import RequestStatusForm, RequestNoteForm, RequestCorrectionForm, RequestMergeForm


def admin_error(request,item,message):
    ctx=detail_context(request,item,'admin');ctx['action_error']=message
    return render(request,'portal/request_detail.html',ctx,status=400)


def matching_catalog_root(item,pk):
    root=CatalogItem.objects.filter(pk=pk,active=True,category=item.category,kind='movie' if item.kind=='movie' else 'show').first()
    if root and item.kind in ('season','episode'):
        season=CatalogItem.objects.filter(active=True,category=item.category,kind='season',parent_key=root.plex_key,season_number=item.season_number).first()
        if not season or (item.kind=='episode' and not CatalogItem.objects.filter(active=True,category=item.category,kind='episode',parent_key=season.plex_key,episode_number=item.episode_number).exists()):
            return None
    return root


@require_POST
@transaction.atomic
def admin_action(request,pk):
    actor=current_admin(request)
    if not actor: return forbidden(request)
    item=get_object_or_404(annotated(request.user),pk=pk)
    action=request.POST.get('action')
    if action=='note':
        form=RequestNoteForm(request.POST)
        if not form.is_valid(): return admin_error(request,item,'Commentaire ou visibilité invalide.')
        d=form.cleaned_data
        recipient=d['recipient']
        if d['scope']=='private':
            if not recipient or not (recipient==item.creator_id or item.votes.filter(user_id=recipient).exists()):
                return admin_error(request,item,'Choisis un destinataire lié à cette demande.')
        elif recipient:
            return admin_error(request,item,'Un destinataire est réservé aux commentaires privés.')
        RequestNote.objects.create(request=item,author=actor,recipient_id=recipient,scope=d['scope'],text=d['text'])
        from .automation import notify
        if d['scope']=='public': notify(item, 'Nouveau commentaire de l’administration')
        elif d['scope']=='private': notify(item, 'Nouveau commentaire privé de l’administration', [recipient])
        touch(item)
        return redirect('request_admin_detail',pk=pk)
    if item.merged_into_id: return admin_error(request,item,'Demande fusionnée : modifier la demande conservée.')
    if action=='status':
        form=RequestStatusForm(request.POST)
        if not form.is_valid(): return admin_error(request,item,'Statut ou identifiant catalogue invalide.')
        d=form.cleaned_data;status=d['status'];catalog_id=d['catalog_id']
        if status in OPEN_STATUSES and not item.votes.filter(active=True).exists():
            return admin_error(request,item,'Impossible de rouvrir sans intérêt actif. Créer une nouvelle demande si nécessaire.')
        if status in OPEN_STATUSES and item.status not in OPEN_STATUSES and duplicate_for(item).exists():
            return admin_error(request,item,'Une demande équivalente est déjà ouverte.')
        root=None
        if catalog_id:
            if status!='available': return admin_error(request,item,'Le lien catalogue est réservé au statut Disponible.')
            root=matching_catalog_root(item,catalog_id)
            if not root: return admin_error(request,item,'Fiche catalogue absente ou incompatible avec la catégorie et le niveau demandés.')
        set_status(item,status,actor)
        if status=='available' and (catalog_id or not item.linked_catalog_id):
            item.linked_catalog=root;item.save(update_fields=['linked_catalog','updated_at'])
    elif action=='correct':
        form=RequestCorrectionForm(request.POST)
        if not form.is_valid(): return admin_error(request,item,'Titre ou année invalide.')
        d=form.cleaned_data
        if item.status in OPEN_STATUSES and duplicate_for(item,d).exists():
            return admin_error(request,item,'Une demande équivalente existe : utiliser la fusion après vérification.')
        item.title=d['title'];item.original_title=d['original_title'];item.year=d['year']
        item.normalized_title=title_key(item.title);item.normalized_original=title_key(item.original_title)
        item.save(update_fields=['title','original_title','year','normalized_title','normalized_original','updated_at'])
        RequestNote.objects.create(request=item,author=actor,scope='admin',text='Correction administrative du titre ou de l’année.')
    elif action=='merge':
        form=RequestMergeForm(request.POST)
        if not form.is_valid(): return admin_error(request,item,'Identifiant ou confirmation de fusion manquant.')
        target=ContentRequest.objects.filter(pk=form.cleaned_data['target_id'],status__in=OPEN_STATUSES,merged_into__isnull=True).first()
        if not target or target.pk==item.pk or item.status not in OPEN_STATUSES or (item.category,item.kind,item.season_number,item.episode_number)!=(target.category,target.kind,target.season_number,target.episode_number) or (item.year is not None and target.year is not None and item.year!=target.year):
            return admin_error(request,item,'Fusion réservée à deux demandes ouvertes distinctes de même catégorie, niveau, numéros et années compatibles.')
        affected = list(item.votes.filter(active=True).values_list('user_id',flat=True))
        for source_vote in item.votes.filter(active=True):
            dest,created=RequestVote.objects.get_or_create(request=target,user_id=source_vote.user_id)
            if not created and not dest.active:
                dest.active=True;dest.save(update_fields=['active','updated_at'])
            if created:
                RequestVote.objects.filter(pk=dest.pk).update(joined_at=source_vote.joined_at)
            source_vote.active=False;source_vote.save(update_fields=['active','updated_at'])
        item.merged_into=target;item.save(update_fields=['merged_into','updated_at'])
        set_status(item,'cancelled',actor);touch(target)
        from .automation import notify
        notify(target, 'Une demande a été fusionnée avec celle-ci', affected)
        RequestNote.objects.create(request=item,author=actor,scope='admin',text=f'Fusion vers la demande #{target.pk}.')
        RequestNote.objects.create(request=target,author=actor,scope='admin',text=f'Intérêts fusionnés depuis la demande #{item.pk}.')
    else:
        return HttpResponseBadRequest('Action inconnue.')
    return redirect('request_admin_detail',pk=pk)


def duplicate_for(item,values=None):
    values=values or dict(title=item.title,original_title=item.original_title,year=item.year)
    keys={title_key(values['title']),title_key(values['original_title'])}-{''}
    return ContentRequest.objects.exclude(pk=item.pk).filter(status__in=OPEN_STATUSES,category=item.category,kind=item.kind,season_number=item.season_number,episode_number=item.episode_number,year=values['year']).filter(Q(normalized_title__in=keys)|Q(normalized_original__in=keys))
