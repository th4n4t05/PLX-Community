"""Hard guard: this management command can only mutate the disposable drill DB."""
import os
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.contrib.sessions.models import Session
from portal.mobile_models import MobileDevice, MobileChange
from portal.recovery import verify_database, invalidate_restored_access

class Command(BaseCommand):
    help = 'Validate an isolated recovery copy and simulate session/mobile revocation.'

    def handle(self, *args, **options):
        db = Path(settings.DATABASES['default']['NAME'])
        if (os.environ.get('PLX_RECOVERY_DRILL') != '1' or db != Path('/drill/restore.db')
                or db.is_symlink() or not db.is_file()
                or Path('/drill/.isolated-plx-recovery').is_symlink()
                or not Path('/drill/.isolated-plx-recovery').is_file()):
            raise CommandError('Isolated drill marker and database required. Production refused.')
        try:
            counts = verify_database()
            call_command('check_avatars')
            revoked = invalidate_restored_access()
            if Session.objects.exists() or MobileDevice.objects.exists() or MobileChange.objects.exists():
                raise ValueError('Revocation check failed')
            if verify_database() != counts:
                raise ValueError('Restored data counts changed unexpectedly')
        except Exception as exc:
            # Never include secrets or decrypted values in error output.
            raise CommandError('Recovery verification failed: ' + type(exc).__name__) from None
        self.stdout.write(f"Isolated restoration verified: {counts['users']} accounts, {counts['totp']} decryptable TOTP, {counts['catalogue']} catalogue objects, {revoked} sessions revoked on copy only.")
