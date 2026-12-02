"""Privileged local recovery/bootstrap. Run only from trusted le serveur PLX terminal."""
import secrets
import time
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation

EN = {
    "Identifiant absent ou ambigu.": "Username missing or ambiguous.",
    "Compte administrateur actif avec mot de passe requis.": "An active administrator account with a password is required.",
    "TOTP déjà actif. Utiliser --reset uniquement en cas de récupération volontaire.": "TOTP is already enabled. Use --reset only for intentional recovery.",
    "Code d’association (30 minutes, une seule activation) :": "Enrollment code (30 minutes, single activation):",
    "Ne pas transmettre ni copier dans un chat. Se connecter ensuite au portail.": "Do not share or paste this code in a chat. Then sign in to the portal."
}
from django.db import transaction
from portal.accounts import matching_users, reset_counters, clear_otp, audit
from portal.models import AccountSecurity
from portal.otp import digest, new_secret


class Command(BaseCommand):
    help = 'Préparer l’association TOTP d’un administrateur actif (code affiché une seule fois).'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--language', choices=('fr', 'en'), default='fr')
        parser.add_argument('--reset', action='store_true', help='Invalider volontairement un TOTP existant et ses secours.')

    @transaction.atomic
    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        def tr(message):
            return EN.get(message, message) if options['language'] == 'en' else message
        users = matching_users(options['username'])
        if users.count() != 1:
            raise CommandError(tr('Identifiant absent ou ambigu.'))
        user = users.first()
        if not user.is_active or not user.is_superuser or not user.has_usable_password():
            raise CommandError(tr('Compte administrateur actif avec mot de passe requis.'))
        state, _ = AccountSecurity.objects.get_or_create(user=user)
        if state.otp_enabled and not options['reset']:
            raise CommandError(tr('TOTP déjà actif. Utiliser --reset uniquement en cas de récupération volontaire.'))
        clear_otp(state)
        reset_counters(state)
        state.generation += 1
        code = secrets.token_urlsafe(24)
        state.otp_secret = new_secret()
        state.enrollment_hash = digest('enrollment', user.pk, code)
        state.enrollment_until = int(time.time()) + 1800
        state.save()
        audit(None, user, 'Préparation TOTP depuis Debian')
        self.stdout.write(tr('Code d’association (30 minutes, une seule activation) :'))
        self.stdout.write(code)
        self.stdout.write(tr('Ne pas transmettre ni copier dans un chat. Se connecter ensuite au portail.'))
