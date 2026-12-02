"""The first factor alone never creates an authenticated admin session."""
import hmac
import io
import time
import qrcode
from qrcode.image.svg import SvgPathImage
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from .accounts import audit
from .models import AccountSecurity
from .otp import check_totp, consume_recovery, digest, make_recovery, provisioning_uri
from .throttle import ACCOUNT_LIMIT, LOCK_SECONDS, permit_attempt
from .views import finish_login


def pending(request, now):
    data = request.session.get('plx_pending')
    if request.user.is_authenticated or not isinstance(data, dict) or data.get('until', 0) <= now:
        return None, None, None
    user = get_user_model().objects.filter(pk=data.get('pk'), is_active=True, is_superuser=True).first()
    if not user:
        return None, None, None
    state = AccountSecurity.objects.filter(user=user).first()
    if (not state or state.generation != data.get('generation') or state.security_blocked
            or state.password_locked_until > now
            or not hmac.compare_digest(user.get_session_auth_hash(), data.get('auth_hash', ''))):
        return None, None, None
    return user, state, data


def granted(request, state, now):
    return bool(state.enrollment_hash and state.enrollment_until > now and state.otp_secret
                and request.session.get('plx_enrollment') == state.enrollment_hash)


def failure(state, user, now):
    state.otp_failures += 1
    if state.otp_failures >= ACCOUNT_LIMIT:
        state.otp_locked_until = now + LOCK_SECONDS
        audit(None, user, 'Blocage admin TOTP')
    state.save(update_fields=['otp_failures', 'otp_locked_until'])


@login_not_required
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def mfa(request):
    now = int(time.time())
    user, state, data = pending(request, now)
    if not user:
        return redirect('home' if request.user.is_authenticated else 'login')
    if state.otp_locked_until and state.otp_locked_until <= now:
        state.otp_locked_until = state.otp_failures = 0
        state.save(update_fields=['otp_locked_until', 'otp_failures'])
    error = False
    if request.method == 'POST' and not state.otp_locked_until:
        if not permit_attempt():
            error = True
        else:
            value = request.POST.get('code', '').strip()
            if len(value) > 128:
                value = ''
            if not state.otp_enabled and not granted(request, state, now):
                if (state.enrollment_hash and state.enrollment_until > now and
                        hmac.compare_digest(state.enrollment_hash, digest('enrollment', user.pk, value))):
                    request.session['plx_enrollment'] = state.enrollment_hash
                    # Do not reset the OTP failure count until TOTP is verified.
                    return redirect('mfa')
            elif not state.otp_enabled:
                if check_totp(state, value, now):
                    state.otp_enabled = True
                    state.enrollment_hash = ''
                    state.enrollment_until = 0
                    state.otp_failures = state.otp_locked_until = 0
                    codes = make_recovery(state)
                    state.save()
                    audit(user, user, 'Activation TOTP')
                    finish_login(request, user, state, data['remember'], mfa=True)
                    return render(request, 'portal/recovery.html', {'codes': codes, 'must_change': state.must_change_password})
            else:
                is_totp = check_totp(state, value, now)
                is_recovery = not is_totp and consume_recovery(state, value)
                if is_totp or is_recovery:
                    state.otp_failures = state.otp_locked_until = 0
                    state.save()
                    if is_recovery:
                        audit(user, user, 'Utilisation code de secours')
                    return finish_login(request, user, state, data['remember'], mfa=True)
            failure(state, user, now)
            error = True
    return render(request, 'portal/mfa.html', {'error': error, 'locked': bool(state.otp_locked_until),
        'enabled': state.otp_enabled, 'granted': granted(request, state, now)})


@login_not_required
@require_http_methods(['GET'])
@transaction.atomic
def qr(request):
    now = int(time.time())
    user, state, _ = pending(request, now)
    if not user or state.otp_enabled or state.otp_locked_until > now or not granted(request, state, now):
        return HttpResponse(status=404)
    image = qrcode.make(provisioning_uri(state, user.username), image_factory=SvgPathImage, box_size=5, border=4)
    buffer = io.BytesIO()
    image.save(buffer)
    return HttpResponse(buffer.getvalue(), content_type='image/svg+xml')
