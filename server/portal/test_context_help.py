from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .catalog_models import CatalogItem
from .request_models import ContentRequest, RequestVote
from .tests import verified_client


class ContextHelpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.reader = User.objects.create_user('help_reader')
        cls.admin = User.objects.create_superuser('help_admin', password='Long!Help-Admin-42')
        now = timezone.now()
        cls.movie = CatalogItem.objects.create(plex_key='123', section_key='1', category='films', kind='movie', title='Film aide test', sort_title='film aide test', first_seen=now, last_seen=now)
        cls.item = ContentRequest.objects.create(creator=cls.reader, category='films', kind='movie', title='Film demandé aide', normalized_title='film demande aide')
        RequestVote.objects.create(request=cls.item, user=cls.reader)

    def setUp(self):
        self.client.force_login(self.reader)

    def check_help(self, client, route, heading, args=()):
        r = client.get(reverse(route, args=args))
        self.assertContains(r, '<details class="context-help">', count=1)
        self.assertContains(r, '<summary class="help-toggle">', count=1)
        self.assertNotContains(r, '<details class="context-help" open')
        self.assertContains(r, 'Aide — ' + heading)
        self.assertContains(r, 'Conception : Anthony Pastore')
        self.assertContains(r, 'PLX · Community 2.0-preview3 · espace privé')
        self.assertIn('no-store', r['Cache-Control'])
        return r

    def test_user_tabs(self):
        for route, title in [('home','Accueil'),('catalogue','Catalogue'),('new_items','Nouveautés'),('removed_items','Suppressions'),('history','Historique'),('my_requests','Mes demandes'),('community_requests','Communauté'),('notifications','Notifications'),('account','Mon compte')]:
            with self.subTest(route=route): self.check_help(self.client,route,title)

    def test_user_detail_and_create(self):
        self.check_help(self.client,'catalog_detail','Fiche du catalogue',[self.movie.pk])
        r=self.check_help(self.client,'create_request','Nouvelle demande')
        self.assertContains(r,'Numéro de saison et d’épisode')
        self.check_help(self.client,'my_request_detail','Détail d’une demande',[self.item.pk])
        self.check_help(self.client,'community_request_detail','Détail d’une demande',[self.item.pk])

    def test_admin_pages(self):
        c=Client(); verified_client(c,self.admin)
        for route,title in [('administration','Gestion des comptes'),('create_account','Créer un compte'),('catalog_admin','Synchronisation Plex'),('sync_conflicts','Anomalies Plex'),('request_admin','Administration des demandes'),('review_matches','Correspondances potentielles'),('purge_requests','Nettoyage définitif')]:
            with self.subTest(route=route): self.check_help(c,route,title)

    def test_admin_detail_pages(self):
        c=Client(); verified_client(c,self.admin)
        for route,title,pk in [('edit_account','Modifier un compte',self.reader.pk),('reset_password','Réinitialiser un mot de passe',self.reader.pk),('request_admin_detail','Gérer une demande',self.item.pk),('catalog_picker','Associer une fiche catalogue',self.item.pk),('merge_picker','Fusionner des demandes',self.item.pk)]:
            with self.subTest(route=route): self.check_help(c,route,title,[pk])

    def test_privacy(self):
        anon=Client()
        r=anon.get(reverse('login'))
        self.assertNotContains(r,'context-help'); self.assertNotContains(r,'Anthony Pastore'); self.assertNotContains(r,'PLX')
        r=self.client.get(reverse('administration'))
        self.assertNotContains(r,'context-help',status_code=403)
        self.assertNotContains(r,'Anthony Pastore',status_code=403)
        r=self.client.get(reverse('home'))
        self.assertNotContains(r,'Aide — Gestion des comptes')
        self.assertNotContains(r,'Aide — Nettoyage définitif')

    def test_help_does_not_require_script_or_modify_filters(self):
        r=self.client.get(reverse('catalogue'),{'q':'film aide test','category':'films'})
        self.assertContains(r,'value="film aide test"')
        self.assertContains(r,'<details class="context-help">')
        self.assertNotContains(r,'help.js')
        r=self.client.get(reverse('home'))
        self.assertNotIn('script-src',r['Content-Security-Policy'])
