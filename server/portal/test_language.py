from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse


class LanguageTests(TestCase):
    def test_explicit_default_and_switch(self):
        c = Client()
        response = c.get('/login/', HTTP_ACCEPT_LANGUAGE='en-US')
        self.assertContains(response, 'Nom d’utilisateur')
        self.assertEqual(response['Content-Language'], 'fr')
        self.assertRedirects(c.post(reverse('set_plx_language'), {'language': 'en'}), '/login/')
        response = c.get('/login/')
        self.assertContains(response, 'Username')
        self.assertContains(response, 'Sign in')
        self.assertEqual(response['Content-Language'], 'en')
        self.assertIn('no-store', response['Cache-Control'])
        c.post(reverse('set_plx_language'), {'language': 'fr'})
        self.assertContains(c.get('/login/'), 'Nom d’utilisateur')

    def test_post_csrf_and_allowlist(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.get(reverse('set_plx_language')).status_code, 405)
        self.assertEqual(c.post(reverse('set_plx_language'), {'language':'en'}).status_code, 403)
        c.get('/login/')
        token = c.cookies['plx_csrf'].value
        response = c.post(reverse('set_plx_language'), {'language':'de', 'csrfmiddlewaretoken':token})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('plx_language', response.cookies)
        response = c.post(reverse('set_plx_language'), {'language':'en', 'csrfmiddlewaretoken':token, 'next':'https://example.invalid/'})
        self.assertEqual(response['Location'], '/login/')
        self.assertTrue(response.cookies['plx_language']['httponly'])

    @override_settings(SESSION_COOKIE_SECURE=True)
    def test_secure_cookie_and_auth(self):
        u = get_user_model().objects.create_user('localization-reader', password='Example!Aa12')
        self.client.force_login(u)
        response = self.client.post(reverse('set_plx_language'), {'language':'en'}, secure=True)
        self.assertEqual(response['Location'], '/compte/')
        self.assertTrue(response.cookies['plx_language']['secure'])
        self.assertContains(self.client.get('/compte/', secure=True), 'My account')
        self.assertEqual(self.client.get('/administration/', secure=True).status_code, 403)
        self.client.post('/logout/', secure=True)
        self.assertContains(self.client.get('/login/', secure=True), 'Sign in')

    def test_english_home_and_forbidden(self):
        u = get_user_model().objects.create_user('localization-home', password='Example!Aa12')
        self.client.force_login(u)
        self.client.post(reverse('set_plx_language'), {'language':'en'})
        self.assertContains(self.client.get('/'), 'Welcome to the Plex catalogue')
        self.assertContains(self.client.get('/administration/'), 'Access denied', status_code=403)
        self.assertContains(self.client.get('/compte/'), 'Help — My account')

    def test_english_catalogue_and_history(self):
        u = get_user_model().objects.create_user('localization-catalogue', password='Example!Aa12')
        self.client.force_login(u)
        self.client.post(reverse('set_plx_language'), {'language':'en'})
        self.assertContains(self.client.get('/catalogue/'), 'Search title or actor')
        self.assertContains(self.client.get('/catalogue/'), 'Help — Catalogue')
        self.assertContains(self.client.get('/historique/'), 'No events match this selection.')
        self.assertContains(self.client.get('/nouveautes/'), 'New additions')
        self.assertContains(self.client.get('/suppressions/'), 'Removed items')

    def test_request_form_and_native_api_language(self):
        from portal.mobile_models import MobileState
        from portal.request_models import ContentRequest
        u = get_user_model().objects.create_user('localization-requests', password='Example!Aa12')
        self.client.force_login(u)
        self.client.post(reverse('set_plx_language'), {'language':'en'})
        self.assertContains(self.client.get('/demandes/nouvelle/'), 'Film or show title')
        self.assertContains(self.client.get('/demandes/'), 'My requests')
        MobileState.objects.create(pk=1, enabled=True)
        ContentRequest.objects.create(creator=u,title='Titre inchangé',normalized_title='titre inchange',category='series',kind='show')
        row = self.client.get('/api/v2/mobile/requests/', HTTP_X_PLX_LANGUAGE='en').json()['items'][0]
        self.assertEqual(row['title'], 'Titre inchangé')
        self.assertEqual(row['category'], 'TV shows')
        self.assertEqual(row['category_code'], 'series')
        self.assertEqual(row['status'], 'Pending')
        row = self.client.get('/api/v2/mobile/requests/', HTTP_X_PLX_LANGUAGE='fr').json()['items'][0]
        self.assertEqual(row['status'], 'En attente')
        self.assertContains(self.client.get('/demandes/'), 'My requests')

    def test_english_administrator_and_avatar_forms(self):
        from portal.tests import verified_client
        admin = get_user_model().objects.create_superuser('localization-admin', password='Example!Aa12')
        verified_client(self.client, admin)
        self.client.post(reverse('set_plx_language'), {'language':'en'})
        self.assertContains(self.client.get('/administration/'), 'Access management'.upper())
        self.assertContains(self.client.get('/administration/instance/'), 'Instance configuration and status')
        self.assertContains(self.client.get('/administration/comptes/creer/'), 'Temporary password')
        self.assertContains(self.client.get('/administration/catalogue/'), 'Automatic scheduling')
        self.assertContains(self.client.get('/administration/avatars/'), 'Add images')
        self.assertContains(self.client.get('/compte/avatar/'), 'Upload a personal image')

    def test_english_advanced_pages(self):
        from portal.tests import verified_client
        admin = get_user_model().objects.create_superuser('localization-advanced', password='Example!Aa12')
        verified_client(self.client, admin)
        self.client.post(reverse('set_plx_language'), {'language':'en'})
        self.assertContains(self.client.get('/administration/catalogue/anomalies/'), 'Synchronization conflicts')
        self.assertContains(self.client.get('/administration/demandes/nettoyage/'), 'Permanent cleanup of completed requests')
        self.assertContains(self.client.get('/administration/demandes/rapprochements/'), 'Potential matches')
        self.assertContains(self.client.get('/administration/android/'), 'Android releases')
        self.assertContains(self.client.get('/applications/'), 'Install on iPhone / iPad')

    def test_language_errors_and_upload_limits_in_both_languages(self):
        for language, invalid_message, size_message in (
            ('fr', 'Langue non autorisée.', 'Taille de la requête non autorisée.'),
            ('en', 'Language is not allowed.', 'Request size is not allowed.'),
        ):
            with self.subTest(language=language):
                self.client.post(reverse('set_plx_language'), {'language': language})
                response = self.client.post(reverse('set_plx_language'), {'language': 'de'})
                self.assertContains(response, invalid_message, status_code=400)
                self.assertEqual(response['Content-Language'], language)
                self.assertNotIn('plx_language', response.cookies)
                response = self.client.post('/api/v2/mobile/avatars/choose/', data=b'x',
                                            content_type='application/octet-stream',
                                            CONTENT_LENGTH=str(3 * 1024 * 1024),
                                            HTTP_X_PLX_LANGUAGE=language)
                self.assertContains(response, size_message, status_code=413)
                self.assertEqual(response['Content-Language'], language)

    def test_android_webview_locale_is_separate_from_browser_choice(self):
        c = Client()
        c.cookies['plx_language'] = 'fr'
        c.cookies['plx_android_language'] = 'en'
        agent = 'Mozilla/5.0 PLXAndroid/3.0-preview2'
        web = c.get('/login/', HTTP_USER_AGENT=agent)
        self.assertContains(web, 'Username')
        self.assertNotContains(web, 'id="plx-language"')
        self.assertEqual(web['Content-Language'], 'en')
        self.assertIn('no-store', web['Cache-Control'])
        browser = c.get('/login/')
        self.assertContains(browser, 'Nom d’utilisateur')
        self.assertContains(browser, 'id="plx-language"')
        self.assertEqual(browser['Content-Language'], 'fr')
        c.cookies['plx_android_language'] = 'invalid'
        self.assertContains(c.get('/login/', HTTP_USER_AGENT=agent), 'id="plx-language"')
        c.cookies['plx_android_language'] = 'fr'
        c.cookies['plx_language'] = 'en'
        self.assertContains(c.get('/login/', HTTP_USER_AGENT=agent), 'Nom d’utilisateur')
        self.assertEqual(c.get('/api/v2/mobile/profile/', HTTP_USER_AGENT=agent,
                               HTTP_X_PLX_LANGUAGE='en')['Content-Language'], 'en')

    def test_android_webview_cookie_does_not_grant_access(self):
        c = Client()
        c.cookies['plx_android_language'] = 'en'
        agent = 'Mozilla/5.0 PLXAndroid/3.0-preview2'
        normal = Client().get('/administration/')
        native = c.get('/administration/', HTTP_USER_AGENT=agent)
        self.assertEqual(native.status_code, normal.status_code)
        self.assertEqual(native.get('Location'), normal.get('Location'))

    def test_operator_command_languages(self):
        from io import StringIO
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from django.contrib.sessions.models import Session
        from django.utils import timezone
        from portal.models import LibraryAvatar, AvatarProfile
        avatar_count = LibraryAvatar.objects.count() + AvatarProfile.objects.exclude(personal=b'').count()
        for language, avatars, sessions, reset_error in (
            ('fr', f'Avatars vérifiés : {avatar_count}', '1 session(s) révoquée(s).', 'Administrateur actif requis.'),
            ('en', f'Avatars verified: {avatar_count}', '1 session(s) revoked.', 'An active administrator is required.'),
        ):
            with self.subTest(language=language):
                output = StringIO()
                call_command('check_avatars', language=language, stdout=output)
                self.assertIn(avatars, output.getvalue())
                Session.objects.all().delete()
                Session.objects.create(session_key='localization-test', session_data='', expire_date=timezone.now())
                output = StringIO()
                call_command('revoke_plx_sessions', language=language, stdout=output)
                self.assertIn(sessions, output.getvalue())
                self.assertFalse(Session.objects.exists())
                with self.assertRaisesMessage(CommandError, reset_error):
                    call_command('reset_admin_password', 'missing-localization-admin', language=language)

    def test_accessible_navigation_and_language_options(self):
        for language in ('fr', 'en'):
            with self.subTest(language=language):
                c = Client()
                c.cookies['plx_language'] = language
                login = c.get('/login/')
                self.assertContains(login, f'<html lang="{language}">')
                self.assertContains(login, 'value="fr" lang="fr"')
                self.assertContains(login, 'value="en" lang="en"')
                self.assertNotContains(login, 'autofocus')
        u = get_user_model().objects.create_user('accessible-reader', password='Example!Aa12')
        self.client.force_login(u)
        self.client.cookies['plx_language'] = 'en'
        home = self.client.get('/')
        self.assertContains(home, 'href="#content"')
        self.assertContains(home, 'id="content" class="main" tabindex="-1"')
        self.assertContains(home, 'aria-current="page"')
        notices = self.client.get(reverse('notifications'))
        self.assertContains(notices, '<nav class="pagination" aria-label="Pages">')
