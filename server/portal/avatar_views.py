from pathlib import Path
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Case, When, Value, BooleanField
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from .accounts import current_admin, audit
from .errors import forbidden
from .models import AvatarProfile, LibraryAvatar, AdminEvent
from .avatar_images import normalize, MAX_LIBRARY, MAX_BATCH


def profile_summaries():
    return AvatarProfile.objects.defer('personal').annotate(has_personal=Case(
        When(personal=b'', then=Value(False)), default=Value(True), output_field=BooleanField()))


def avatar_context(request):
    if not request.user.is_authenticated:
        return {}
    profile = profile_summaries().filter(user_id=request.user.pk).first()
    return {'own_avatar': profile}


def account_list(request):
    category = request.GET.get('category', '')[:60]
    all_avatars = LibraryAvatar.objects.filter(active=True).defer('image')
    categories = list(all_avatars.exclude(category='').order_by('category').values_list('category', flat=True).distinct())
    choices = all_avatars.filter(category=category) if category else all_avatars
    return {'avatars': choices, 'categories': categories, 'category': category}


@require_http_methods(['GET', 'POST'])
def choose(request):
    if request.method == 'GET':
        return render(request, 'portal/avatars.html', account_list(request))
    action = request.POST.get('action')
    try:
        if action == 'personal':
            files = request.FILES.getlist('image')
            if len(files) != 1:
                raise ValueError('Sélectionne une seule image.')
            image = normalize(files[0])
        with transaction.atomic():
            if action == 'library':
                pk = request.POST.get('avatar', '')
                if not pk.isascii() or not pk.isdecimal() or len(pk) > 18:
                    raise ValueError('Avatar invalide.')
                selected = LibraryAvatar.objects.filter(pk=int(pk), active=True).only('id').first()
                if not selected:
                    raise ValueError('Cet avatar n’est plus disponible.')
                AvatarProfile.objects.update_or_create(user=request.user, defaults={'library':selected, 'personal':b''})
            elif action == 'personal':
                AvatarProfile.objects.update_or_create(user=request.user, defaults={'library':None, 'personal':image})
            elif action == 'reset':
                AvatarProfile.objects.filter(user=request.user).delete()
            else:
                return HttpResponseBadRequest('Action inconnue.')
    except ValueError as exc:
        return render(request, 'portal/avatars.html', {**account_list(request),'error':str(exc)}, status=400)
    return redirect('avatars')


def jpeg(data):
    if not data:
        raise Http404
    return HttpResponse(bytes(data), content_type='image/jpeg')


@require_GET
def library_image(request, pk):
    allowed = Q(active=True) | Q(profiles__user=request.user)
    if current_admin(request):
        allowed = Q()
    item = get_object_or_404(LibraryAvatar.objects.filter(allowed).distinct(), pk=pk)
    return jpeg(item.image)


@require_GET
def personal_image(request, pk):
    if pk != request.user.pk and not current_admin(request):
        raise Http404
    p = get_object_or_404(AvatarProfile, user_id=pk)
    return jpeg(p.personal)


def library_context():
    entries = LibraryAvatar.objects.defer('image').annotate(users_count=Count('profiles'))
    return {'entries':entries, 'capacity':MAX_LIBRARY, 'count':entries.count(), 'max_batch':MAX_BATCH}


def labels(name, category):
    name, category = name.strip(), category.strip()
    if not name or len(name) > 80 or len(category) > 60:
        raise ValueError('Nom obligatoire (80 caractères maximum), catégorie : 60 caractères maximum.')
    return name, category


def audit_library(actor, target, action):
    AdminEvent.objects.create(actor=actor, actor_name=actor.username, target_name=target[:150], action=action)


@require_http_methods(['GET','POST'])
def manage(request):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    if request.method == 'GET':
        return render(request, 'portal/avatar_admin.html', library_context())
    try:
        uploads = request.FILES.getlist('images')
        if not 1 <= len(uploads) <= MAX_BATCH:
            raise ValueError(f'Sélectionne entre 1 et {MAX_BATCH} images.')
        name = request.POST.get('name','').strip()
        category = request.POST.get('category','')
        if name and len(uploads) != 1:
            raise ValueError('Le nom personnalisé est réservé à un import simple ; les imports multiples utilisent les noms de fichiers.')
        if LibraryAvatar.objects.count() + len(uploads) > MAX_LIBRARY:
            raise ValueError('Capacité de la bibliothèque atteinte.')
        prepared = []
        for upload in uploads:
            label, cat = labels(name or Path(upload.name).stem[:80], category)
            prepared.append((label,cat,normalize(upload)))
        with transaction.atomic():
            if LibraryAvatar.objects.count() + len(prepared) > MAX_LIBRARY:
                raise ValueError('Capacité de la bibliothèque atteinte.')
            for label,cat,data in prepared:
                obj = LibraryAvatar.objects.create(name=label,category=cat,image=data)
                audit_library(actor, f'Avatar #{obj.pk} : {label}', 'Ajout avatar')
    except ValueError as exc:
        return render(request, 'portal/avatar_admin.html', {**library_context(),'error':str(exc)},status=400)
    return redirect('avatar_admin')


@require_POST
@transaction.atomic
def manage_action(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    item = get_object_or_404(LibraryAvatar.objects.defer('image'), pk=pk)
    action = request.POST.get('action')
    target = f'Avatar #{pk} : {item.name}'
    try:
        if action == 'edit':
            item.name, item.category = labels(request.POST.get('name',''), request.POST.get('category',''))
            item.save(update_fields=['name','category'])
        elif action in ('enable','disable'):
            item.active = action == 'enable'
            item.save(update_fields=['active'])
        elif action == 'delete':
            if request.POST.get('confirm') != 'yes':
                raise ValueError('Confirme la suppression définitive avant de poursuivre.')
            item.delete()  # SET_NULL: les comptes retrouvent leurs initiales.
        else:
            return HttpResponseBadRequest('Action inconnue.')
    except ValueError as exc:
        return render(request, 'portal/avatar_admin.html', {**library_context(),'error':str(exc)},status=400)
    audit_library(actor,target,{'edit':'Modification avatar','enable':'Activation avatar','disable':'Désactivation avatar','delete':'Suppression avatar'}[action])
    return redirect('avatar_admin')


@require_POST
@transaction.atomic
def reset_user(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    target = get_object_or_404(get_user_model(), pk=pk)
    AvatarProfile.objects.filter(user=target).delete()
    audit(actor,target,'Réinitialisation avatar')
    return redirect('administration')
