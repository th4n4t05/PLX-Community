from django import forms
from django.utils.translation import gettext_lazy as _


def localized_choices(choices):
    return [(code, _(label)) for code, label in choices]
from django.core.validators import URLValidator
from .catalog_models import CATEGORIES, KINDS

class ContentRequestForm(forms.Form):
    category = forms.ChoiceField(label=_('Catégorie'), choices=localized_choices(CATEGORIES))
    kind = forms.ChoiceField(label=_('Contenu demandé'), choices=localized_choices(KINDS))
    title = forms.CharField(label=_('Titre du film ou de la série'), max_length=250)
    original_title = forms.CharField(label=_('Titre original (facultatif)'), max_length=250, required=False)
    year = forms.IntegerField(label=_('Année de sortie du film ou de la série'), min_value=1888, max_value=2200, required=False)
    season_number = forms.IntegerField(label=_('Numéro de saison (0 pour les spéciaux)'), min_value=0, max_value=9999, required=False)
    episode_number = forms.IntegerField(label=_('Numéro d’épisode'), min_value=0, max_value=99999, required=False)
    private_comment = forms.CharField(label=_('Précisions privées (facultatif)'), max_length=2000, required=False, widget=forms.Textarea(attrs={'rows':4}), help_text=_('Visibles uniquement par toi et les administrateurs.'))
    reference_url = forms.URLField(label=_('Lien descriptif privé (facultatif)'), max_length=500, required=False, assume_scheme='https', validators=[URLValidator(schemes=['http','https'])])

    def clean(self):
        d = super().clean()
        cat, kind = d.get('category'), d.get('kind')
        if cat in ('films','anime') and kind != 'movie' or cat in ('series','manga') and kind not in ('show','season','episode'):
            self.add_error('kind',_('Ce type de contenu ne correspond pas à cette catégorie.'))
        season, episode = d.get('season_number'), d.get('episode_number')
        if kind in ('season','episode') and season is None:
            self.add_error('season_number',_('Indique le numéro de saison.'))
        if kind == 'episode' and episode is None:
            self.add_error('episode_number',_('Indique le numéro d’épisode.'))
        if kind in ('movie','show') and season is not None:
            self.add_error('season_number',_('Laisse ce champ vide pour un film ou une série entière.'))
        if kind != 'episode' and episode is not None:
            self.add_error('episode_number',_('Laisse ce champ vide sauf pour un épisode.'))
        return d


from .request_models import REQUEST_STATUSES, NOTE_SCOPES

class RequestStatusForm(forms.Form):
    status = forms.ChoiceField(label=_('Statut'), choices=localized_choices(REQUEST_STATUSES))
    catalog_id = forms.IntegerField(label=_('Identifiant de la fiche catalogue (facultatif, pour Disponible)'), min_value=1, required=False)

class RequestNoteForm(forms.Form):
    scope = forms.ChoiceField(label=_('Visibilité'), choices=localized_choices(NOTE_SCOPES))
    recipient = forms.IntegerField(label=_('Utilisateur destinataire (privé uniquement)'), min_value=1, required=False)
    text = forms.CharField(label=_('Commentaire'), max_length=2000, widget=forms.Textarea(attrs={'rows':4}))

class RequestCorrectionForm(forms.Form):
    title = forms.CharField(label=_('Titre public'), max_length=250)
    original_title = forms.CharField(label=_('Titre original (privé)'), max_length=250, required=False)
    year = forms.IntegerField(label=_('Année'), min_value=1888, max_value=2200, required=False)

class RequestMergeForm(forms.Form):
    target_id = forms.IntegerField(label=_('Identifiant de la demande à conserver'), min_value=1)
    confirm = forms.BooleanField(label=_('Je confirme qu’il s’agit du même contenu et souhaite fusionner les intérêts.'))
