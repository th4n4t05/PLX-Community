from getpass import getpass
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation
from django.utils.translation import gettext as _
from django.db import transaction
from portal.accounts import matching_users, reset_counters, audit
from portal.models import AccountSecurity


class Command(BaseCommand):
    help = 'Réinitialiser le mot de passe d’un administrateur actif, sans désactiver son TOTP.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--language', choices=('fr', 'en'), default='fr')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        users = matching_users(options['username'])
        if users.count() != 1 or not users.first().is_superuser or not users.first().is_active:
            raise CommandError(_('Administrateur actif requis.'))
        password = getpass(_('Nouveau mot de passe (8 caractères, majuscule, minuscule, chiffre et symbole) : '))
        if password != getpass(_('Confirmation : ')):
            raise CommandError(_('Les mots de passe diffèrent.'))
        with transaction.atomic():
            user = users.first()
            if not user or not user.is_superuser or not user.is_active:
                raise CommandError(_('Administrateur actif requis.'))
            try:
                validate_password(password, user)
            except ValidationError as exc:
                raise CommandError('; '.join(exc.messages)) from exc
            user.set_password(password)
            user.save(update_fields=['password'])
            state, created = AccountSecurity.objects.get_or_create(user=user)
            reset_counters(state)
            state.generation += 1
            state.must_change_password = False
            state.save()
            audit(None, user, 'Mot de passe admin depuis Debian')
        self.stdout.write(self.style.SUCCESS(_('Mot de passe changé. TOTP conservé; anciennes sessions révoquées.')))
