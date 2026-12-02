from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from plx import public_settings as prod
from .tests import configure_admin, otp_for

HOST = 'plx.example.invalid'
@override_settings(ALLOWED_HOSTS=[HOST], CSRF_TRUSTED_ORIGINS=['https://'+HOST],
    SECURE_PROXY_SSL_HEADER=prod.SECURE_PROXY_SSL_HEADER, SECURE_SSL_REDIRECT=True,
    SECURE_HSTS_SECONDS=prod.SECURE_HSTS_SECONDS, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)
class PublicTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.pw='Long!Public-Test-42'
        cls.user=get_user_model().objects.create_user('reader',password=cls.pw)
        cls.admin=get_user_model().objects.create_superuser('operator',password=cls.pw)
    def client_https(self, csrf=False):
        return Client(enforce_csrf_checks=csrf, HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO='https')
    def test_http_redirect(self):
        r=Client(HTTP_HOST=HOST).get('/login/')
        self.assertEqual(r.status_code,301)
        self.assertEqual(r['Location'],'https://'+HOST+'/login/')
    def test_bad_host(self):
        self.assertEqual(Client(HTTP_HOST='invalid.example',HTTP_X_FORWARDED_PROTO='https').get('/login/').status_code,400)
    def test_https_headers(self):
        r=self.client_https().get('/login/')
        self.assertEqual(r.status_code,200)
        self.assertIn('max-age=86400',r['Strict-Transport-Security'])
        self.assertIn('no-store',r['Cache-Control'])
        self.assertEqual(r['Cloudflare-CDN-Cache-Control'],'no-store')
        self.assertIn('noindex',r['X-Robots-Tag'])
        self.assertTrue(r.cookies['plx_csrf']['secure'])
        self.assertTrue(r.cookies['plx_csrf']['httponly'])
    def test_user_secure_session(self):
        c=self.client_https()
        r=c.post('/login/',{'username':'reader','password':self.pw})
        self.assertEqual(r.status_code,302)
        self.assertTrue(r.cookies['plx_session']['secure'])
        self.assertTrue(r.cookies['plx_session']['httponly'])
        self.assertEqual(c.get('/administration/').status_code,403)
    def test_csrf_origin(self):
        c=self.client_https(True)
        c.get('/login/')
        data={'username':'reader','password':self.pw,'csrfmiddlewaretoken':c.cookies['plx_csrf'].value}
        self.assertEqual(c.post('/login/',data,HTTP_ORIGIN='https://invalid.example').status_code,403)
        self.assertEqual(c.post('/login/',data,HTTP_ORIGIN='https://'+HOST).status_code,302)
    def test_private_routes_and_posters(self):
        c=self.client_https()
        for path in ('/','/catalogue/','/catalogue/1/affiche/','/demandes/','/notifications/','/administration/'):
            r=c.get(path)
            self.assertEqual(r.status_code,302)
            self.assertIn('/login/',r['Location'])
            self.assertIn('no-store',r['Cache-Control'])
    def test_mfa_required(self):
        configure_admin(self.admin)
        c=self.client_https()
        self.assertEqual(c.post('/login/',{'username':'operator','password':self.pw})['Location'],'/verification/')
        self.assertEqual(c.get('/administration/').status_code,302)
        self.assertEqual(c.post('/verification/',{'code':otp_for(self.admin)}).status_code,302)
        self.assertEqual(c.get('/administration/').status_code,200)
