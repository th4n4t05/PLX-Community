from django import forms
from django.utils.translation import gettext_lazy as _
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .accounts import matching_users

User = get_user_model()


class IdentityForm(forms.Form):
    username = forms.CharField(label=_('Identifiant'), max_length=150, validators=[User.username_validator])
    is_admin = forms.BooleanField(label=_('Administrateur'), required=False)

    def __init__(self, *args, target=None, **kwargs):
        self.target = target
        super().__init__(*args, **kwargs)

    def clean_username(self):
        value = User.normalize_username(self.cleaned_data['username'])
        User.username_validator(value)
        if len(value) > 150:
            raise forms.ValidationError(_('Identifiant trop long.'))
        if matching_users(value).exclude(pk=self.target.pk if self.target else None).exists():
            raise forms.ValidationError(_('Cet identifiant existe déjà.'))
        return value


class PasswordFields(forms.Form):
    password1 = forms.CharField(label=_('Mot de passe temporaire (8 caractères minimum)'), strip=False, max_length=256, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    password2 = forms.CharField(label=_('Confirmation'), strip=False, max_length=256, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    must_change = forms.BooleanField(label=_('Imposer un changement à la prochaine connexion'), required=False, initial=True)

    def __init__(self, *args, target=None, **kwargs):
        self.target = target
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        p = data.get('password1')
        if p and data.get('password2') and p != data['password2']:
            self.add_error('password2', _('Les mots de passe diffèrent.'))
        if p:
            try:
                validate_password(p, self.target or User(username=data.get('username', '')))
            except ValidationError as exc:
                self.add_error('password1', exc)
        return data


class CreateAccountForm(IdentityForm, PasswordFields):
    field_order = ['username', 'is_admin', 'password1', 'password2', 'must_change']
