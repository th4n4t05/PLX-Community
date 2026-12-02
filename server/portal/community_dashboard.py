from django.conf import settings
from django.shortcuts import render
from django.views.decorators.http import require_GET
from .accounts import current_admin
from .errors import forbidden
from .community_config import selected_libraries, library_ids
from .catalog_models import CatalogState, SyncJob
from .automation_models import SyncSchedule
from .backup_status import backup_status
from .mobile_models import MobileState


@require_GET
def dashboard(request):
    if not current_admin(request):
        return forbidden(request)
    try:
        libraries = {category: ', '.join(library_ids(keys)) for category, keys in selected_libraries().items()}
    except ValueError:
        libraries = {}
    return render(request, 'portal/community_dashboard.html', {
        'libraries': libraries, 'catalog_state': CatalogState.objects.filter(pk=1).first(),
        'last_job': SyncJob.objects.order_by('-pk').first(), 'schedule': SyncSchedule.objects.first(),
        'backup': backup_status(), 'mobile_enabled': MobileState.objects.filter(pk=1, enabled=True).exists(),
        'public_https': settings.SESSION_COOKIE_SECURE, 'instance_zone': settings.TIME_ZONE,
    })
