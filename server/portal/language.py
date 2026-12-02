"""Explicit per-browser locale, independent of login state and Accept-Language."""
from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils import translation
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

LANGUAGES = ('fr', 'en')
ANDROID_LANGUAGE_COOKIE = 'plx_android_language'


class ExplicitLocaleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        code = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, 'fr')
        # Presentation only: neither the cookie nor the user agent grants access.
        native_code = request.COOKIES.get(ANDROID_LANGUAGE_COOKIE)
        request.plx_android_locale = (native_code in LANGUAGES and
                                      ' PLXAndroid/' in request.headers.get('User-Agent', ''))
        if request.plx_android_locale:
            code = native_code
        if request.path_info.startswith('/api/v2/mobile/'):
            code = request.headers.get('X-PLX-Language', code)
        if code not in LANGUAGES:
            code = 'fr'
        with translation.override(code):
            request.LANGUAGE_CODE = code
            response = self.get_response(request)
            response.setdefault('Content-Language', code)
            return response


@login_not_required
@require_POST
@csrf_protect
def set_language(request):
    code = request.POST.get('language')
    if code not in LANGUAGES:
        return HttpResponseBadRequest(translation.gettext('Langue non autorisée.'))
    response = redirect('account' if request.user.is_authenticated else 'login')
    response.set_cookie(settings.LANGUAGE_COOKIE_NAME, code, max_age=31536000,
                        secure=settings.SESSION_COOKIE_SECURE, httponly=True, samesite='Lax')
    return response
