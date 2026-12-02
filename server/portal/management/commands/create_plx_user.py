from getpass import getpass
from django.db import transaction
from portal.accounts import matching_users
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import translation

EN = {
    "Un compte portant cet identifiant existe déjà.": "An account with this username already exists.",
    "Mot de passe (8 caractères, majuscule, minuscule, chiffre et symbole) : ": "Password (8 characters, uppercase, lowercase, digit and symbol): ",
    "Confirmer le mot de passe : ": "Confirm password: ",
    "Les mots de passe diffèrent.": "Passwords do not match.",
    "Compte créé.": "Account created."
}

class Command(BaseCommand):
    help = 'Créer un compte PLX sans adresse e-mail. Ne remplace jamais un compte existant.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--language', choices=('fr', 'en'), default='fr')
        parser.add_argument('--admin', action='store_true')

    def handle(self, *args, **options):
        with translation.override(options['language']):
            return self._localized_handle(*args, **options)

    def _localized_handle(self, *args, **options):
        def tr(message):
            return EN.get(message, message) if options['language'] == 'en' else message
        User = get_user_model()
        username = options['username']
        if matching_users(username).exists():
            raise CommandError(tr('Un compte portant cet identifiant existe déjà.'))
        user = User(username=username, is_staff=options['admin'], is_superuser=options['admin'])
        try:
            user.full_clean(exclude=['password'])
            password = getpass(tr('Mot de passe (8 caractères, majuscule, minuscule, chiffre et symbole) : '))
            if password != getpass(tr('Confirmer le mot de passe : ')):
                raise CommandError(tr('Les mots de passe diffèrent.'))
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError('; '.join(exc.messages)) from exc
        with transaction.atomic():
            if matching_users(username).exists():
                raise CommandError(tr('Un compte portant cet identifiant existe déjà.'))
            user.set_password(password)
            user.save()
        self.stdout.write(self.style.SUCCESS(tr('Compte créé.')))
