import fcntl
import time
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, close_old_connections, OperationalError
from django.utils import timezone
from portal.catalog_models import SyncJob
from portal.plex_sync import run_job
from portal.automation import claim_job
from portal.posters import PosterCollector

class Command(BaseCommand):
    help = 'Process manual and scheduled Plex synchronizations, one at a time.'

    def handle(self, *args, **options):
        with Path('/data/catalog-worker.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CommandError('Un worker catalogue est déjà actif.') from None
            SyncJob.objects.filter(status='running').update(status='failed',finished_at=timezone.now(),message='Synchronisation interrompue ; catalogue précédent conservé.')
            self.stdout.write('Worker catalogue prêt (synchronisation manuelle et automatique).')
            posters = PosterCollector()
            while True:
                close_old_connections()
                try:
                    job = claim_job()
                    if job:
                        run_job(job.pk)
                    else:
                        posters.tick()
                        time.sleep(3)
                except OperationalError:
                    self.stderr.write('Base momentanément indisponible ; nouvelle vérification.')
                    time.sleep(5)
                    # If publication or failure-recording was interrupted, do not leave a stuck job.
                    SyncJob.objects.filter(status='running').update(status='failed',finished_at=timezone.now(),message='Incident base ; vérifier le journal et relancer.')
