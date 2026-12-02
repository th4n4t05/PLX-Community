"""Recovery validation and revocation. Never called by an HTTP view."""
import uuid
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import transaction, connection
from django.db.migrations.executor import MigrationExecutor
from django.db.models import F
from .catalog_models import CatalogItem, SyncJob
from .models import AccountSecurity, LoginBucket, AdminEvent, LibraryAvatar, AvatarProfile
from .catalog_models import CatalogEvent
from .request_models import ContentRequest, RequestEvent, RequestVote, RequestNote
from .automation_models import Notification
from .mobile_models import MobileState, MobileChange, MobileDevice
from .otp import secret_bytes
from django.utils import timezone


def verify_database():
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity check failed')
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchone() is not None:
            raise ValueError('SQLite foreign keys invalid')
    executor = MigrationExecutor(connection)
    executor.loader.check_consistent_history(connection)
    if set(executor.loader.applied_migrations) - set(executor.loader.disk_migrations):
        raise ValueError('Unknown applied migration')
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):
        raise ValueError('Database schema not compatible with this release')
    count = 0
    for state in AccountSecurity.objects.filter(otp_enabled=True).iterator():
        if len(secret_bytes(state)) != 20:
            raise ValueError('TOTP secret invalid')
        count += 1
    return {'users': get_user_model().objects.count(), 'totp': count,
            'catalogue': CatalogItem.objects.count(),
            'catalogue_history': CatalogEvent.objects.count(),
            'requests': ContentRequest.objects.count(), 'request_events': RequestEvent.objects.count(),
            'votes': RequestVote.objects.count(), 'notes': RequestNote.objects.count(),
            'notifications': Notification.objects.count(), 'audit': AdminEvent.objects.count(),
            'library_avatars': LibraryAvatar.objects.count(), 'profiles': AvatarProfile.objects.count()}


@transaction.atomic
def invalidate_restored_access():
    """Use only on an isolated restored copy or an explicitly offline future restore."""
    count = Session.objects.count()
    Session.objects.all().delete()
    # Pending enrollment and unused recovery codes in an old snapshot may already
    # have been consumed. Invalidate all of them, but keep enrolled TOTP secrets.
    AccountSecurity.objects.update(generation=F('generation') + 1,
                                   enrollment_hash='', enrollment_until=0,
                                   recovery_hashes=[])
    # A backup can predate a recently accepted TOTP. Do not reopen any
    # time step accepted by the current +/-1-step verification window.
    cutoff_step = int(timezone.now().timestamp()) // 30 + 1
    AccountSecurity.objects.filter(otp_enabled=True, otp_last_step__lt=cutoff_step).update(otp_last_step=cutoff_step)
    LoginBucket.objects.all().delete()
    MobileDevice.objects.all().delete()
    MobileChange.objects.all().delete()
    MobileState.objects.all().update(generation=uuid.uuid4(), revision=0, floor=0)
    SyncJob.objects.filter(status__in=['running','queued']).update(
        status='failed', finished_at=timezone.now(), message='Restoration: synchronization must be requested again.')
    return count
