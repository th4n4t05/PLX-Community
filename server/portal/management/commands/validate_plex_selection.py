from django.core.management.base import BaseCommand, CommandError
from django.utils import translation
from portal.plex_sync import PlexClient, SyncError, machine, section_map

class Command(BaseCommand):
    help = 'Validate configured library IDs and types without importing media.'
    def add_arguments(self, parser):
        parser.add_argument('--language', choices=('fr', 'en'), default='en')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        try:
            client=PlexClient(); machine(client); section_map(client)
        except SyncError as exc:
            raise CommandError(translation.gettext(str(exc))) from None
        self.stdout.write(translation.gettext('Sélection des bibliothèques vérifiée.'))
