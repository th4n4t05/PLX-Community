from django.utils.translation import gettext as _


class PrivateHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
        response['Cache-Control'] = 'private, no-store, max-age=0'
        response['Pragma'] = 'no-cache'
        response['Cloudflare-CDN-Cache-Control'] = 'no-store'
        response['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['Referrer-Policy'] = 'same-origin'
        response['Content-Security-Policy'] = "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; manifest-src 'self'"
        # Only these pages use local scripts; no inline or third-party scripts.
        if response.status_code == 200 and getattr(getattr(request, 'resolver_match', None), 'url_name', None) in ('catalogue', 'account', 'create_account', 'reset_password'):
            response['Content-Security-Policy'] += "; script-src 'self'"
        return response


class AccountSecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.contrib.auth import logout
        from django.shortcuts import redirect
        from django.urls import reverse
        from .accounts import security, admin_verified
        if request.user.is_authenticated:
            state = security(request.user)
            if (state and state.security_blocked) or request.session.get('plx_generation', 0) != (state.generation if state else 0):
                logout(request)
                return redirect('login')
            if request.user.is_superuser and not admin_verified(request, state):
                logout(request)
                return redirect('login')
            if state and state.must_change_password and request.path not in (reverse('account'), reverse('logout'), reverse('set_plx_language')):
                return redirect('account')
        return self.get_response(request)


class AvatarUploadLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.http import HttpResponse
        limits = {'/api/v2/mobile/avatars/choose/': 2*1024*1024 + 65536, '/compte/avatar/': 2*1024*1024 + 65536,
                  '/administration/avatars/': 12*1024*1024 + 65536,
                  '/administration/android/': 30*1024*1024 + 65536}
        if request.method == 'POST' and request.path_info in limits:
            try:
                n = int(request.META.get('CONTENT_LENGTH') or 0)
            except (ValueError, TypeError):
                n = -1
            if not 0 < n <= limits[request.path_info]:
                return HttpResponse(_('Taille de la requête non autorisée.'), status=413, content_type='text/plain; charset=utf-8')
        return self.get_response(request)
