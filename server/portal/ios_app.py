"""Private install metadata for the online-only iOS/iPadOS web app."""
from pathlib import Path
from django.http import FileResponse, JsonResponse, Http404
from django.urls import reverse
from django.views.decorators.http import require_GET
from .mobile_release import eligible
from .errors import forbidden

ICON_SIZES = (180, 192, 512)


@require_GET
def manifest(request):
    if not eligible(request):
        return forbidden(request)
    return JsonResponse({
        'id': '/', 'name': 'PLX', 'short_name': 'PLX', 'lang': request.LANGUAGE_CODE,
        'start_url': '/', 'scope': '/', 'display': 'standalone',
        'background_color': '#101620', 'theme_color': '#101620',
        'icons': [{'src': reverse('ios_icon', args=[size]),
                   'sizes': f'{size}x{size}', 'type': 'image/png', 'purpose': 'any'}
                  for size in (192, 512)],
    }, content_type='application/manifest+json')


@require_GET
def icon(request, size):
    if not eligible(request):
        return forbidden(request)
    if size not in ICON_SIZES:
        raise Http404
    return FileResponse((Path(__file__).parent / 'assets' / f'ios-{size}.png').open('rb'),
                        content_type='image/png')
