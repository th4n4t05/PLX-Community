import time
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from .accounts import audit, current_admin, revoke, reset_counters, clear_otp
from .errors import forbidden
from .forms import CreateAccountForm, IdentityForm, PasswordFields
from .models import AccountSecurity, AdminEvent

User = get_user_model()


@require_http_methods(['GET'])
def administration(request):
    if not current_admin(request):
        return forbidden(request)
    accounts = list(User.objects.select_related('accountsecurity').order_by('username'))
    from .avatar_views import profile_summaries
    profiles = {p.user_id: p for p in profile_summaries()}
    now = int(time.time())
    for u in accounts:
        u.display_avatar = profiles.get(u.pk)
        state = getattr(u, 'accountsecurity', None)
        u.blocked = bool(state and state.security_blocked)
        u.password_locked = bool(state and state.password_locked_until > now)
        u.otp_locked = bool(state and state.otp_locked_until > now)
        u.failures = state.password_failures if state and (not state.password_locked_until or u.password_locked) else 0
        u.otp_errors = state.otp_failures if state and (not state.otp_locked_until or u.otp_locked) else 0
        u.totp_active = bool(state and state.otp_enabled)
    from .backup_status import backup_status
    return render(request, 'portal/administration.html', {'accounts': accounts, 'events': AdminEvent.objects.all()[:50], 'backup': backup_status()})


@require_http_methods(['GET', 'POST'])
@transaction.atomic
def create_account(request):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    form = CreateAccountForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        target = User(username=data['username'], is_staff=data['is_admin'], is_superuser=data['is_admin'])
        target.set_password(data['password1'])
        target.save()
        AccountSecurity.objects.create(user=target, must_change_password=data['must_change'])
        audit(actor, target, 'Création')
        return redirect('administration')
    return render(request, 'portal/admin_form.html', {'form': form, 'heading': 'Créer un compte'})


@require_http_methods(['GET', 'POST'])
@transaction.atomic
def edit_account(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    target = get_object_or_404(User, pk=pk)
    if actor.pk == target.pk:
        return forbidden(request)
    form = IdentityForm(request.POST if request.method == 'POST' else None, target=target,
                        initial={'username': target.username, 'is_admin': target.is_superuser})
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        if target.username != data['username'] or target.is_superuser != data['is_admin']:
            role_change = target.is_superuser != data['is_admin']
            state, _ = AccountSecurity.objects.get_or_create(user=target)
            target.username = data['username']
            target.is_superuser = target.is_staff = data['is_admin']
            target.save(update_fields=['username', 'is_superuser', 'is_staff'])
            if role_change:
                clear_otp(state)
                reset_counters(state)
                if state.security_blocked:
                    state.password_failures = 3
                state.save()
            revoke(target)
            audit(actor, target, 'Modification identité/rôle')
        return redirect('administration')
    return render(request, 'portal/admin_form.html', {'form': form, 'heading': 'Modifier le compte', 'target': target})


@require_http_methods(['GET', 'POST'])
@transaction.atomic
def reset_password(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    target = get_object_or_404(User, pk=pk)
    if actor.pk == target.pk:
        return forbidden(request)
    state, _ = AccountSecurity.objects.get_or_create(user=target)
    blocked = state.security_blocked
    form = PasswordFields(request.POST if request.method == 'POST' else None, target=target)
    if blocked:
        # UI cannot opt out; server enforces the same rule.
        form.fields.pop('must_change')
    if request.method == 'POST' and form.is_valid():
        new_password = form.cleaned_data['password1']
        target.set_password(new_password)
        if blocked:
            target.is_active = True
        target.save(update_fields=['password', 'is_active'])
        reset_counters(state)
        state.security_blocked = False
        state.must_change_password = blocked or form.cleaned_data.get('must_change', False)
        state.generation += 1
        state.save()
        audit(actor, target, 'Réinitialisation et réactivation' if blocked else 'Réinitialisation mot de passe')
        return redirect('administration')
    return render(request, 'portal/admin_form.html', {'form': form, 'heading': 'Réinitialiser et réactiver' if blocked else 'Réinitialiser le mot de passe', 'target': target, 'blocked': blocked})


@require_POST
@transaction.atomic
def account_action(request, pk):
    actor = current_admin(request)
    if not actor:
        return forbidden(request)
    target = get_object_or_404(User, pk=pk)
    if actor.pk == target.pk:
        return forbidden(request)
    state, _ = AccountSecurity.objects.get_or_create(user=target)
    action = request.POST.get('action')
    if action in ('disable', 'enable'):
        desired = action == 'enable'
        if desired and (state.security_blocked or not target.has_usable_password()):
            return redirect('reset_password', pk=target.pk)
        if target.is_active != desired:
            target.is_active = desired
            target.save(update_fields=['is_active'])
            if not state.security_blocked:
                reset_counters(state)
                state.save()
            revoke(target)
            audit(actor, target, 'Activation' if desired else 'Désactivation')
    elif action == 'revoke':
        revoke(target)
        audit(actor, target, 'Révocation des sessions')
    else:
        return HttpResponseBadRequest('Action inconnue.')
    return redirect('administration')
