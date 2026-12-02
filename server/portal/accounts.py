"""Account security generation: old sessions can never revive after reactivation."""
import time
import unicodedata
from django.contrib.auth import get_user_model
from .models import AccountSecurity, AdminEvent


def identity(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def matching_users(value):
    key = identity(value)
    User = get_user_model()
    ids = [pk for pk, name in User.objects.values_list('pk', 'username') if identity(name) == key]
    return User.objects.filter(pk__in=ids)


def security(user):
    return AccountSecurity.objects.filter(user_id=user.pk).first()


def generation(user):
    state = security(user)
    return state.generation if state else 0


def revoke(user, force_change=None):
    state, _ = AccountSecurity.objects.get_or_create(user=user)
    state.generation += 1
    if force_change is not None:
        state.must_change_password = force_change
    state.save(update_fields=['generation', 'must_change_password'])


def reset_counters(state):
    state.password_failures = state.password_locked_until = 0
    state.otp_failures = state.otp_locked_until = 0


def clear_otp(state):
    state.otp_secret = state.enrollment_hash = ''
    state.otp_enabled = False
    state.otp_last_step = -1
    state.enrollment_until = 0
    state.recovery_hashes = []


def audit(actor, target, action):
    AdminEvent.objects.create(actor=actor, target=target,
        actor_name=actor.username if actor else 'Système', target_name=target.username, action=action)


def admin_verified(request, state):
    now = int(time.time())
    stamp = request.session.get('plx_mfa_until', 0)
    return bool(state and state.otp_enabled and isinstance(stamp, int) and now < stamp
                and request.session.get('plx_mfa_generation') == state.generation)


def current_admin(request):
    User = get_user_model()
    if not request.user.is_authenticated:
        return None
    actor = User.objects.filter(pk=request.user.pk, is_active=True, is_superuser=True).first()
    if actor and generation(actor) == request.session.get('plx_generation', 0):
        state = security(actor)
        if state and not state.security_blocked and not state.must_change_password and admin_verified(request, state):
            return actor
    return None
