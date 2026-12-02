import time
from django.contrib.auth import login, logout, update_session_auth_hash, get_user_model
from django.contrib.auth.hashers import make_password
from django.db import transaction
from .accounts import generation, security, matching_users, audit, reset_counters
from .admin_views import administration
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods, require_POST
from .models import AccountSecurity
from .throttle import permit_attempt, ACCOUNT_LIMIT, LOCK_SECONDS


def finish_login(request, user, state, remember=False, mfa=False):
    request.session.flush()
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    request.session['plx_generation'] = state.generation
    if mfa:
        duration = (24 if remember else 8) * 3600
        request.session['plx_mfa_generation'] = state.generation
        request.session['plx_mfa_until'] = int(time.time()) + duration
        request.session.set_expiry(duration)
    else:
        request.session.set_expiry(90 * 86400 if remember else 0)
    return redirect('account' if state.must_change_password else 'home')


@login_not_required
@require_http_methods(['GET', 'POST'])
def sign_in(request):
    if request.user.is_authenticated:
        return redirect('home')
    error = False
    if request.method == 'POST':
        request.session.flush()  # discard any previous incomplete login
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        if permit_attempt() and len(username) <= 150 and len(password) <= 256:
            with transaction.atomic():
                now = int(time.time())
                matches = matching_users(username)
                user = matches.first() if matches.count() == 1 else None
                if user and user.is_active:
                    state, _ = AccountSecurity.objects.get_or_create(user=user)
                    if state.password_locked_until and state.password_locked_until <= now:
                        state.password_failures = state.password_locked_until = 0
                        state.save(update_fields=['password_failures', 'password_locked_until'])
                    if not state.security_blocked and not state.password_locked_until:
                        if user.check_password(password):
                            state.password_failures = 0
                            state.save(update_fields=['password_failures'])
                            remember = request.POST.get('remember') == '1'
                            if user.is_superuser:
                                request.session['plx_pending'] = {'pk': user.pk, 'generation': state.generation,
                                    'auth_hash': user.get_session_auth_hash(), 'until': now + 300, 'remember': remember}
                                request.session.set_expiry(300)
                                return redirect('mfa')
                            return finish_login(request, user, state, remember)
                        state.password_failures += 1
                        if state.password_failures >= ACCOUNT_LIMIT:
                            if user.is_superuser:
                                state.password_locked_until = now + LOCK_SECONDS
                                audit(None, user, 'Blocage admin mot de passe')
                            else:
                                state.security_blocked = True
                                state.must_change_password = True
                                state.generation += 1
                                user.is_active = False
                                user.set_unusable_password()
                                user.save(update_fields=['is_active', 'password'])
                                audit(None, user, 'Blocage sécurité utilisateur')
                        state.save()
                    else:
                        make_password(password)
                else:
                    make_password(password)  # avoid cheap username enumeration
        error = True
    return render(request, 'portal/login.html', {'error': error}, status=200)


@login_not_required
@require_POST
def sign_out(request):
    logout(request)
    return redirect('login')


@require_http_methods(['GET'])
def home(request):
    from .history_views import dashboard_context
    with transaction.atomic():
        from .mobile_release import available_release
        context = dashboard_context()
        context['android_release'] = available_release(request)
        return render(request, 'portal/home.html', context)


@require_http_methods(['GET', 'POST'])
def account(request):
    with transaction.atomic():
        user = get_user_model().objects.filter(pk=request.user.pk, is_active=True).first()
        if not user or generation(user) != request.session.get('plx_generation', 0) or user.password != request.user.password:
            logout(request)
            return redirect('login')
        state, _ = AccountSecurity.objects.get_or_create(user=user)
        form = PasswordChangeForm(user, request.POST if request.method == 'POST' else None)
        if request.method == 'POST' and form.is_valid():
            if state.must_change_password and user.check_password(form.cleaned_data['new_password1']):
                form.add_error('new_password2', 'Choisis un mot de passe différent du mot de passe temporaire.')
                return render(request, 'portal/account.html', {'form': form, 'must_change': True})
            user = form.save()
            state.must_change_password = False
            reset_counters(state)
            state.save()
            update_session_auth_hash(request, user)
            return redirect('account')
        return render(request, 'portal/account.html', {'form': form, 'must_change': state.must_change_password})


@login_not_required
@require_http_methods(['GET'])
def robots(request):
    return HttpResponse('User-agent: *\nDisallow:\n', content_type='text/plain')
