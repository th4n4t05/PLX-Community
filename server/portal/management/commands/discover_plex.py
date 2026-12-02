import json
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation
from portal.plex_sync import PlexClient, SyncError, machine, numeric_key

class Command(BaseCommand):
    help = 'List movie and show libraries without importing or modifying Plex.'
    def add_arguments(self, parser):
        parser.add_argument('--language', choices=('fr', 'en'), default='en')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        try:
            client = PlexClient()
            machine(client)
            rows = client.get('/library/sections').get('Directory')
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise SyncError('Liste invalide.')
            result = [{'id': numeric_key(row.get('key')), 'title': str(row.get('title', ''))[:250], 'type': row['type']} for row in rows if row.get('type') in ('movie', 'show')]
            self.stdout.write(json.dumps(result, ensure_ascii=True, indent=2))
        except SyncError as exc:
            raise CommandError(translation.gettext(str(exc))) from None
