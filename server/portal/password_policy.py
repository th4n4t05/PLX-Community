"""Composition rules for new passwords only; existing hashes stay valid."""
import unicodedata
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

RULES = (
    ('upper', _('Une majuscule minimum.')),
    ('lower', _('Une minuscule minimum.')),
    ('digit', _('Un chiffre minimum.')),
    ('special', _('Un caractère spécial minimum (ponctuation ou symbole, hors espace).')),
)


def composition(password):
    categories = {unicodedata.category(char) for char in password}
    return {
        'upper': 'Lu' in categories,
        'lower': 'Ll' in categories,
        'digit': 'Nd' in categories,
        'special': any(category[0] in 'PS' for category in categories),
    }


class CompositionValidator:
    def validate(self, password, user=None):
        checks = composition(password)
        errors = [ValidationError(message, code='password_missing_' + key)
                  for key, message in RULES if not checks[key]]
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return _('Une majuscule, une minuscule, un chiffre et un caractère spécial (hors espace).')
