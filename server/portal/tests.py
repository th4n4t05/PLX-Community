from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
import time
from django_otp.oath import hotp
from .models import LoginBucket, AccountSecurity
from .otp import new_secret, secret_bytes


def configure_admin(user):
    state, _ = AccountSecurity.objects.get_or_create(user=user)
    state.otp_enabled = True
    state.otp_secret = new_secret()
    state.save()
    return state


def otp_for(user, step=None):
    state = AccountSecurity.objects.get(user=user)
    return f'{hotp(secret_bytes(state), int(time.time()) // 30 if step is None else step):06d}'


def verified_client(client, user):
    state = configure_admin(user)
    client.force_login(user)
    session = client.session
    session['plx_generation'] = state.generation
    session['plx_mfa_generation'] = state.generation
    session['plx_mfa_until'] = int(time.time()) + 3600
    session.save()

from .throttle import GLOBAL_LIMIT, permit_attempt

class PortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.password = 'Long!Sample-Test-42'
        cls.user = User.objects.create_user('lecteur', password=cls.password)
        cls.admin = User.objects.create_superuser('gestionnaire', password=cls.password)

    def sign_in(self, username='lecteur', remember=False):
        data = {'username': username, 'password': self.password}
        if remember:
            data['remember'] = '1'
        return self.client.post(reverse('login'), data)

    def test_private_routes(self):
        for name in ('home', 'account', 'administration'):
            self.assertRedirects(self.client.get(reverse(name)), '/login/?next=' + reverse(name), fetch_redirect_response=False)

    def test_neutral_login_and_headers(self):
        r = self.client.get(reverse('login'))
        self.assertContains(r, '<title>Connexion</title>')
        self.assertNotContains(r, 'Plex')
        self.assertNotContains(r, 'PLX')
        self.assertIn('noindex', r['X-Robots-Tag'])
        self.assertIn('no-store', r['Cache-Control'])
        self.assertEqual(r['X-Frame-Options'], 'DENY')

    def test_standard_permissions(self):
        self.assertRedirects(self.sign_in(), '/')
        self.assertEqual(self.client.get('/administration/').status_code, 403)
        self.assertNotContains(self.client.get('/'), 'Administration')
        self.assertEqual(self.client.get('/compte/').status_code, 200)

    def test_admin(self):
        configure_admin(self.admin)
        self.assertRedirects(self.sign_in('gestionnaire'), '/verification/')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertRedirects(self.client.post('/verification/', {'code': otp_for(self.admin)}), '/')
        self.assertEqual(self.client.get('/administration/').status_code, 200)

    def test_remember(self):
        self.sign_in(remember=True)
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertGreater(self.client.session.get_expiry_age(), 89 * 86400)
        self.assertTrue(self.client.cookies['plx_session']['httponly'])

    def test_browser_session_and_logout(self):
        self.sign_in()
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.assertEqual(self.client.get('/logout/').status_code, 405)
        self.assertRedirects(self.client.post('/logout/'), '/login/')
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_generic_error(self):
        for name in ('lecteur', 'absent'):
            r = self.client.post('/login/', {'username': name, 'password': 'incorrect'})
            self.assertContains(r, 'Connexion impossible.')
            self.assertNotIn('_auth_user_id', self.client.session)

    def test_throttle(self):
        for _ in range(GLOBAL_LIMIT):
            self.assertTrue(permit_attempt('lecteur'))
        self.assertFalse(permit_attempt('LECTEUR'))
        self.assertTrue(LoginBucket.objects.exists())

    def test_csrf(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post('/login/', {'username': 'lecteur', 'password': self.password}).status_code, 403)

    def test_password_change_revokes_other_session(self):
        other = Client()
        self.assertTrue(other.login(username='lecteur', password=self.password))
        self.sign_in()
        new = 'Different!Password-83'
        r = self.client.post('/compte/', {'old_password': self.password, 'new_password1': new, 'new_password2': new})
        self.assertRedirects(r, '/compte/')
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(other.get('/').status_code, 302)

    def test_deactivated_user(self):
        self.sign_in()
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_files_are_not_served(self):
        for path in ('/data/plx.db', '/.env', '/backups/plx.db', '/api/catalogue/'):
            self.assertEqual(self.client.get(path).status_code, 404)


class AccountAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.password = 'Long!Sample-Test-42'
        cls.admin = User.objects.create_superuser('gestionnaire', password=cls.password)
        cls.user = User.objects.create_user('lecteur', password=cls.password)

    def setUp(self):
        verified_client(self.client, self.admin)

    def action(self, action, user=None):
        return self.client.post(reverse('account_action', args=[(user or self.user).pk]), {'action': action})

    def test_admin_list_and_private(self):
        self.assertContains(self.client.get(reverse('administration')), 'lecteur')
        other = Client()
        other.force_login(self.user)
        for name, args in [('administration', []), ('create_account', []), ('edit_account', [self.admin.pk]), ('reset_password', [self.admin.pk]), ('account_action', [self.admin.pk])]:
            url = reverse(name, args=args)
            self.assertEqual(other.post(url, {'action': 'disable'}).status_code, 405 if name == 'administration' else 403)
            if name != 'account_action':
                self.assertEqual(other.get(url).status_code, 403)

    def test_create_and_force_password(self):
        from .models import AdminEvent
        pw = 'Unique!Temporary-983'
        response = self.client.post(reverse('create_account'), {'username': 'nouveau', 'password1': pw, 'password2': pw, 'must_change': 'on'})
        self.assertRedirects(response, reverse('administration'))
        user = get_user_model().objects.get(username='nouveau')
        self.assertTrue(user.check_password(pw))
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.email, '')
        self.assertTrue(AdminEvent.objects.filter(target=user, action='Création').exists())
        other = Client()
        self.assertRedirects(other.post('/login/', {'username': 'nouveau', 'password': pw}), '/compte/')
        self.assertRedirects(other.get('/'), '/compte/')
        new = 'Final!Different-483'
        self.assertRedirects(other.post('/compte/', {'old_password': pw, 'new_password1': new, 'new_password2': new}), '/compte/')
        self.assertEqual(other.get('/').status_code, 200)

    def test_duplicate_and_weak_password(self):
        for name, pw in [('LECTEUR', 'Unique!Temporary-983'), ('nouveau', '123')]:
            r = self.client.post(reverse('create_account'), {'username': name, 'password1': pw, 'password2': pw})
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context['form'].errors)
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_revoke_sessions(self):
        other = Client()
        other.force_login(self.user)
        self.assertRedirects(self.action('revoke'), reverse('administration'))
        self.assertRedirects(other.get('/'), '/login/')
        self.assertRedirects(other.post('/login/', {'username': self.user.username, 'password': self.password}), '/')
        self.assertEqual(other.get('/').status_code, 200)

    def test_disable_reenable_no_session_revival(self):
        other = Client()
        other.force_login(self.user)
        self.assertRedirects(self.action('disable'), reverse('administration'))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertRedirects(self.action('enable'), reverse('administration'))
        self.assertRedirects(other.get('/'), '/login/')
        self.assertRedirects(other.post('/login/', {'username': self.user.username, 'password': self.password}), '/')

    def test_protect_own_admin(self):
        for action in ('disable', 'revoke'):
            self.assertEqual(self.action(action, self.admin).status_code, 403)
        for name in ('edit_account', 'reset_password'):
            self.assertEqual(self.client.post(reverse(name, args=[self.admin.pk]), {}).status_code, 403)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active and self.admin.is_superuser)

    def test_promote_and_rename(self):
        other = Client()
        other.force_login(self.user)
        self.assertRedirects(self.client.post(reverse('edit_account', args=[self.user.pk]), {'username': 'lecteur2', 'is_admin': 'on'}), reverse('administration'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'lecteur2')
        self.assertTrue(self.user.is_superuser and self.user.is_staff)
        self.assertRedirects(other.get('/'), '/login/')

    def test_reset_password(self):
        other = Client()
        other.force_login(self.user)
        pw = 'Temporary!New-529'
        self.assertRedirects(self.client.post(reverse('reset_password', args=[self.user.pk]), {'password1': pw, 'password2': pw, 'must_change': 'on'}), reverse('administration'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(pw))
        self.assertEqual(other.get('/').status_code, 302)
        self.assertRedirects(other.post('/login/', {'username': self.user.username, 'password': pw}), '/compte/')

    def test_csrf_browser_origin_and_admin_post(self):
        c = Client(enforce_csrf_checks=True)
        r = c.get('/login/')
        self.assertEqual(r['Referrer-Policy'], 'same-origin')
        token = c.cookies['plx_csrf'].value
        payload = {'username': self.admin.username, 'password': self.password, 'csrfmiddlewaretoken': token}
        self.assertEqual(c.post('/login/', payload, HTTP_ORIGIN='null').status_code, 403)
        self.assertRedirects(c.post('/login/', payload, HTTP_ORIGIN='http://testserver'), '/verification/')
        token = c.cookies['plx_csrf'].value
        self.assertRedirects(c.post('/verification/', {'code': otp_for(self.admin), 'csrfmiddlewaretoken': token}, HTTP_ORIGIN='http://testserver'), '/')
        url = reverse('account_action', args=[self.user.pk])
        self.assertEqual(c.post(url, {'action': 'disable'}).status_code, 403)
        self.assertEqual(c.get(url).status_code, 405)
        token = c.cookies['plx_csrf'].value
        self.assertRedirects(c.post(url, {'action': 'disable', 'csrfmiddlewaretoken': token}, HTTP_ORIGIN='http://testserver'), reverse('administration'))
