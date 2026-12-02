import io
from PIL import Image
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from .accounts import revoke
from .models import AccountSecurity
from .tests import verified_client


class IOSAppTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.reader = User.objects.create_user('ios_reader', password='Long!Reader-42')
        cls.admin = User.objects.create_superuser('ios_admin', password='Long!Admin-42')

    def setUp(self):
        self.client.force_login(self.reader)

    def paths(self):
        return [reverse('ios_manifest')] + [reverse('ios_icon', args=[n]) for n in (180, 192, 512)]

    def test_manifest(self):
        response = self.client.get(reverse('ios_manifest'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/manifest+json')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response['Cloudflare-CDN-Cache-Control'], 'no-store')
        self.assertIn('noindex', response['X-Robots-Tag'])
        m = response.json()
        self.assertEqual((m['id'], m['start_url'], m['scope'], m['display']), ('/', '/', '/', 'standalone'))
        self.assertEqual((m['name'], m['short_name']), ('PLX', 'PLX'))
        self.assertEqual({(i['src'], i['sizes']) for i in m['icons']},
                         {(reverse('ios_icon', args=[n]), f'{n}x{n}') for n in (192, 512)})

    def test_icon_dimensions_and_headers(self):
        for n in (180, 192, 512):
            with self.subTest(n=n):
                response = self.client.get(reverse('ios_icon', args=[n]))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], 'image/png')
                self.assertIn('no-store', response['Cache-Control'])
                with Image.open(io.BytesIO(b''.join(response.streaming_content))) as im:
                    self.assertEqual((im.format, im.size, im.mode), ('PNG', (n, n), 'RGB'))
                response.close()
        self.assertEqual(self.client.get(reverse('ios_icon', args=[999])).status_code, 404)

    def test_anonymous_and_neutral_login(self):
        c = Client()
        for path in self.paths():
            with self.subTest(path=path):
                response = c.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn('/login/', response['Location'])
                self.assertIn('no-store', response['Cache-Control'])
        response = c.get(reverse('login'))
        self.assertNotContains(response, 'apple-touch-icon')
        self.assertNotContains(response, 'rel="manifest"')
        self.assertNotContains(response, 'PLX')

    def test_links_and_csp(self):
        for name in ('home', 'mobile_apps', 'catalogue'):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, f'rel="manifest" href="{reverse("ios_manifest")}" crossorigin="use-credentials"')
                self.assertContains(response, f'rel="apple-touch-icon" sizes="180x180" href="{reverse("ios_icon", args=[180])}"')
                self.assertContains(response, 'name="apple-mobile-web-app-capable" content="yes"')
                self.assertIn("manifest-src 'self'", response['Content-Security-Policy'])
                self.assertIn("frame-ancestors 'none'", response['Content-Security-Policy'])
                self.assertNotContains(response, 'serviceWorker.register')
        self.assertContains(self.client.get(reverse('home')), reverse('mobile_apps') + '#installer-ios')
        response = self.client.get(reverse('mobile_apps'))
        self.assertContains(response, 'href="#installer-ios"')
        self.assertContains(response, 'id="installer-ios"')
        self.assertContains(response, 'Ouvrir comme app web')
        self.assertContains(response, 'Connexion Internet requise')
        self.assertContains(response, 'Aide — Applications mobiles')

    def test_revocation_and_password_change(self):
        revoke(self.reader, force_change=True)
        for path in self.paths():
            self.assertNotEqual(self.client.get(path).status_code, 200)
        c = Client(); c.force_login(self.reader)
        session = c.session
        session['plx_generation'] = AccountSecurity.objects.get(user=self.reader).generation
        session.save()
        for path in self.paths():
            self.assertEqual(c.get(path)['Location'], reverse('account'))

    def test_admin_totp_required(self):
        c = Client(); c.force_login(self.admin)
        self.assertNotEqual(c.get(reverse('ios_manifest')).status_code, 200)
        verified_client(c, self.admin)
        self.assertEqual(c.get(reverse('ios_manifest')).status_code, 200)

    def test_native_android_shell_unchanged(self):
        response = self.client.get(reverse('home'), HTTP_USER_AGENT='PLXAndroid/2.0.1')
        self.assertNotContains(response, 'rel="manifest"')
        self.assertNotContains(response, 'apple-touch-icon')
        self.assertNotContains(response, 'class="mobile-menu"')
        self.assertNotContains(response, 'Installer PLX sur iPhone / iPad')

    def test_read_only(self):
        for path in self.paths():
            self.assertEqual(self.client.post(path).status_code, 405)

    def test_manifest_language_follows_explicit_locale(self):
        for language in ('fr', 'en'):
            self.client.cookies['plx_language'] = language
            response = self.client.get(reverse('ios_manifest'))
            self.assertEqual(response.json()['lang'], language)
            self.assertIn('no-store', response['Cache-Control'])
