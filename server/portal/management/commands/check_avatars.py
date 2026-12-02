from io import BytesIO
from itertools import chain
from PIL import Image
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation
from django.utils.translation import gettext as _
from portal.models import LibraryAvatar, AvatarProfile
from portal.avatar_images import MAX_OUTPUT

class Command(BaseCommand):
    help = 'Contrôle des images stockées dans la base, sans écriture.'

    def add_arguments(self, parser):
        parser.add_argument('--language', choices=('fr', 'en'), default='fr')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        images = LibraryAvatar.objects.values_list('image', flat=True).iterator()
        personal = AvatarProfile.objects.exclude(personal=b'').values_list('personal', flat=True).iterator()
        n = 0
        for data in chain(images, personal):
            try:
                if not 0 < len(data) <= MAX_OUTPUT:
                    raise ValueError('Taille invalide')
                with Image.open(BytesIO(data)) as im:
                    if im.format != 'JPEG' or im.size != (256, 256):
                        raise ValueError('Format invalide')
                    im.verify()
            except (OSError, ValueError) as exc:
                raise CommandError(_('Avatar invalide dans la sauvegarde.')) from exc
            n += 1
        self.stdout.write(_('Avatars vérifiés : %(count)d') % {'count': n})
