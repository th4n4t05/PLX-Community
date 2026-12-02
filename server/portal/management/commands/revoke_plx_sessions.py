from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.utils import translation
from django.utils.translation import gettext as _

class Command(BaseCommand):
    help = 'Révoquer toutes les sessions PLX, notamment après une restauration.'

    def add_arguments(self, parser):
        parser.add_argument('--language', choices=('fr', 'en'), default='fr')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        count, deleted_by_model = Session.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(_('%(count)d session(s) révoquée(s).') % {'count': count}))
