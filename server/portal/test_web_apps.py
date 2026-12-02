import io
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.urls import reverse
from . import mobile_release
from .accounts import revoke
from .mobile_models import MobileState
from .tests import verified_client


class WebAppsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.reader = User.objects.create_user('appsreader', password='Long!Reader-42')
        cls.admin = User.objects.create_superuser('appsadmin', password='Long!Admin-42')
        cls.state = MobileState.objects.create(pk=1, enabled=True)

    def setUp(self):
        self.client.force_login(self.reader)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        override = patch('portal.mobile_release.root', return_value=Path(folder.name))
        override.start()
        self.addCleanup(override.stop)

    def publish(self, version='2.0.1', code='201'):
        # Structural fixture for HTTP distribution, not an actual signed Android APK.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as archive:
            archive.writestr('AndroidManifest.xml', b'test')
            archive.writestr('classes.dex', version.encode())
        data = buf.getvalue()
        mobile_release.publish(SimpleUploadedFile('plx.apk', data), version, code, 'Nouvelle icône')
        return data, mobile_release.manifest()

    def test_anonymous_download_and_brand_denied(self):
        _, m = self.publish()
        c = Client()
        for route in ('mobile_apps', 'brand_logo'):
            r = c.get(reverse(route))
            self.assertEqual(r.status_code, 302)
            self.assertIn('/login/', r['Location'])
            self.assertIn('no-store', r['Cache-Control'])
        r = c.get(reverse('mobile_release_apk'), {'sha256': m['sha256']})
        self.assertEqual(r.status_code, 401)
        self.assertIn('no-store', r['Cache-Control'])
        self.assertNotContains(c.get(reverse('login')), 'identite/logo.png')
        self.assertNotContains(c.get(reverse('login')), 'Applications mobiles')

    def test_brand_and_help(self):
        r = self.client.get(reverse('home'))
        self.assertContains(r, 'Bienvenue dans le catalogue Plex')
        self.assertContains(r, reverse('brand_logo'))
        self.assertContains(r, reverse('mobile_apps'))
        r = self.client.get(reverse('brand_logo'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/png')
        self.assertIn('no-store', r['Cache-Control'])
        self.assertTrue(b''.join(r.streaming_content).startswith(b'\x89PNG\r\n\x1a\n'))
        r.close()
        r = self.client.get(reverse('mobile_apps'))
        self.assertContains(r, 'Aide — Applications mobiles')
        self.assertContains(r, 'PLX · Community 2.0-preview3 · espace privé')
        self.assertNotContains(r, '<details class="context-help" open')

    def test_no_release(self):
        r = self.client.get(reverse('mobile_apps'))
        self.assertContains(r, 'Aucune version Android disponible')
        self.assertNotContains(r, reverse('mobile_release_apk'))
        self.assertNotContains(self.client.get(reverse('home')), reverse('mobile_release_apk'))

    def test_published_download_and_home(self):
        data, m = self.publish()
        link = reverse('mobile_release_apk') + '?sha256=' + m['sha256']
        for route in ('home', 'mobile_apps'):
            r = self.client.get(reverse(route))
            self.assertContains(r, link)
            self.assertContains(r, '2.0.1')
        r = self.client.get(link)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/vnd.android.package-archive')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertIn('no-store', r['Cache-Control'])
        self.assertEqual(b''.join(r.streaming_content), data)
        r.close()

    def test_latest_release_and_withdraw(self):
        _, old = self.publish()
        _, new = self.publish('2.0.2', '202')
        r = self.client.get(reverse('mobile_apps'))
        self.assertContains(r, new['sha256'])
        self.assertNotContains(r, old['sha256'])
        self.assertEqual(self.client.get(reverse('mobile_release_apk'), {'sha256':old['sha256']}).status_code, 404)
        c = Client(); verified_client(c, self.admin)
        self.assertEqual(c.post(reverse('mobile_release_admin'), {'action':'withdraw'}).status_code,302)
        self.assertNotContains(self.client.get(reverse('mobile_apps')), reverse('mobile_release_apk'))

    def test_disabled_and_revoked(self):
        _, m = self.publish()
        MobileState.objects.filter(pk=1).update(enabled=False)
        self.assertNotContains(self.client.get(reverse('mobile_apps')), reverse('mobile_release_apk'))
        self.assertEqual(self.client.get(reverse('mobile_release_apk'), {'sha256':m['sha256']}).status_code,503)
        MobileState.objects.filter(pk=1).update(enabled=True)
        revoke(self.reader)
        self.assertNotEqual(self.client.get(reverse('mobile_apps')).status_code,200)
        self.assertNotEqual(self.client.get(reverse('mobile_release_apk'), {'sha256':m['sha256']}).status_code,200)

    def test_standard_cannot_publish(self):
        self.assertEqual(self.client.post(reverse('mobile_release_admin'), {'action':'withdraw'}).status_code,403)
