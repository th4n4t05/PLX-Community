from io import StringIO
import time
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, Client
from django.urls import reverse
from .models import AccountSecurity, AdminEvent
from .otp import digest, make_recovery, secret_bytes
from .tests import configure_admin, otp_for, verified_client


class SecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.pw = 'Long!Sample-Test-42'
        cls.user = User.objects.create_user('Reader', password=cls.pw)
        cls.admin = User.objects.create_superuser('admin', password=cls.pw)

    def password(self, client, name='reader', pw=None):
        return client.post('/login/', {'username': name, 'password': self.pw if pw is None else pw})

    def state(self, user=None):
        return AccountSecurity.objects.get(user=user or self.user)

    def failures(self, n=3, name='reader', client=None):
        client = client or Client()
        for _ in range(n):
            self.assertContains(self.password(client, name, 'wrong'), 'Connexion impossible.')

    def test_consecutive_failures_and_casefold(self):
        self.failures(2)
        self.assertEqual(self.state().password_failures, 2)
        self.assertRedirects(self.password(Client(), 'READER'), '/')
        self.assertEqual(self.state().password_failures, 0)
        self.failures(2, 'rEaDeR')
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertEqual(self.state().password_failures, 2)

    def test_successes_do_not_increment(self):
        for _ in range(9):
            self.assertRedirects(self.password(Client()), '/')
        self.assertEqual(self.state().password_failures, 0)

    def test_block_revoke_reset_and_reactivate(self):
        existing = Client()
        self.assertRedirects(self.password(existing), '/')
        self.failures()
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertFalse(self.user.has_usable_password())
        self.assertTrue(self.state().security_blocked)
        self.assertEqual(self.state().password_failures, 3)
        self.assertEqual(existing.get('/').status_code, 302)
        self.assertTrue(AdminEvent.objects.filter(target=self.user, action='Blocage sécurité utilisateur').exists())
        operator = Client()
        verified_client(operator, self.admin)
        self.assertRedirects(operator.post(reverse('account_action', args=[self.user.pk]), {'action': 'enable'}), reverse('reset_password', args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        temp = 'Different!Temporary-983'
        self.assertRedirects(operator.post(reverse('reset_password', args=[self.user.pk]), {'password1': temp, 'password2': temp}), '/administration/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.check_password(self.pw))
        self.assertFalse(self.state().security_blocked)
        self.assertTrue(self.state().must_change_password)
        self.assertEqual(self.state().password_failures, 0)
        self.assertContains(self.password(Client()), 'Connexion impossible.')
        new_session = Client()
        self.assertRedirects(self.password(new_session, pw=temp), '/compte/')
        self.assertEqual(self.state().password_failures, 0)
        self.assertRedirects(new_session.get('/'), '/compte/')
        final = 'Unique!Final-729'
        self.assertRedirects(new_session.post('/compte/', {'old_password': temp, 'new_password1': final, 'new_password2': final}), '/compte/')
        self.assertEqual(new_session.get('/').status_code, 200)
        self.assertEqual(existing.get('/').status_code, 302)

    def test_manual_reactivation_resets_count(self):
        self.failures(2)
        operator = Client()
        verified_client(operator, self.admin)
        url = reverse('account_action', args=[self.user.pk])
        operator.post(url, {'action': 'disable'})
        self.failures(2)
        operator.post(url, {'action': 'enable'})
        self.assertEqual(self.state().password_failures, 0)
        self.assertRedirects(self.password(Client()), '/')

    def test_admin_lock_expiry_no_extension_and_existing_session(self):
        operator = Client()
        verified_client(operator, self.admin)
        now = int(time.time())
        with patch('portal.views.time.time', return_value=now):
            self.failures(name='ADMIN')
            until = self.state(self.admin).password_locked_until
            self.assertEqual(until, now + 600)
            self.admin.refresh_from_db()
            self.assertTrue(self.admin.is_active and self.admin.check_password(self.pw))
            self.assertEqual(operator.get('/administration/').status_code, 200)
        with patch('portal.views.time.time', return_value=now+599):
            self.assertContains(self.password(Client(), 'admin'), 'Connexion impossible.')
            self.assertEqual(self.state(self.admin).password_locked_until, until)
        with patch('portal.views.time.time', return_value=now+600):
            c = Client()
            self.assertRedirects(self.password(c, 'admin'), '/verification/')
            self.assertEqual(self.state(self.admin).password_failures, 0)
            self.assertNotIn('_auth_user_id', c.session)
            self.assertRedirects(c.post('/verification/', {'code': otp_for(self.admin)}), '/')

    def test_old_or_forged_admin_session_denied(self):
        c = Client()
        configure_admin(self.admin)
        c.force_login(self.admin)
        self.assertRedirects(c.get('/administration/'), '/login/')
        c = Client()
        self.assertRedirects(self.password(c, 'admin'), '/verification/')
        self.assertEqual(c.get('/administration/').status_code, 302)
        self.assertNotIn('_auth_user_id', c.session)

    def test_enrollment_requires_server_grant_and_qr_private(self):
        out = StringIO()
        call_command('prepare_admin_totp', 'ADMIN', stdout=out)
        code = out.getvalue().splitlines()[1]
        self.assertEqual(self.state(self.admin).enrollment_hash, digest('enrollment', self.admin.pk, code))
        self.assertNotEqual(self.state(self.admin).otp_secret, secret_bytes(self.state(self.admin)).hex())
        c = Client()
        self.assertEqual(c.get('/verification/qr/').status_code, 404)
        self.assertRedirects(self.password(c, 'admin'), '/verification/')
        self.assertEqual(c.get('/verification/qr/').status_code, 404)
        self.assertContains(c.post('/verification/', {'code': 'incorrect'}), 'Vérification impossible.')
        self.assertRedirects(c.post('/verification/', {'code': code}), '/verification/')
        qr = c.get('/verification/qr/')
        self.assertEqual(qr.status_code, 200)
        self.assertIn('no-store', qr['Cache-Control'])
        self.assertEqual(qr['Content-Type'], 'image/svg+xml')
        r = c.post('/verification/', {'code': otp_for(self.admin)})
        self.assertContains(r, 'Codes de récupération')
        self.assertEqual(len(r.context['codes']), 10)
        state = self.state(self.admin)
        self.assertTrue(state.otp_enabled)
        self.assertFalse(state.enrollment_hash)
        self.assertEqual(len(state.recovery_hashes), 10)
        self.assertNotIn(r.context['codes'][0], state.recovery_hashes)
        self.assertEqual(c.get('/verification/qr/').status_code, 404)
        self.assertEqual(c.get('/administration/').status_code, 200)
        with self.assertRaises(CommandError):
            call_command('prepare_admin_totp', 'admin', stdout=StringIO())

    def test_totp_replay_and_independent_lock(self):
        configure_admin(self.admin)
        now = int(time.time())
        with patch('portal.mfa_views.time.time', return_value=now):
            code = otp_for(self.admin)
            c = Client()
            self.password(c, 'admin')
            self.assertRedirects(c.post('/verification/', {'code': code}), '/')
            c2 = Client()
            self.password(c2, 'admin')
            for _ in range(3):
                c2.post('/verification/', {'code': code})
            state = self.state(self.admin)
            self.assertEqual(state.otp_failures, 3)
            self.assertEqual(state.otp_locked_until, now+600)
            self.assertEqual(state.password_failures, 0)
            self.assertEqual(c.get('/administration/').status_code, 200)
        with patch('portal.mfa_views.time.time', return_value=now+600):
            c3 = Client()
            self.password(c3, 'admin')
            self.assertRedirects(c3.post('/verification/', {'code': otp_for(self.admin)}), '/')
            self.assertEqual(self.state(self.admin).otp_failures, 0)

    def test_recovery_single_use_and_cli_reset(self):
        state = configure_admin(self.admin)
        codes = make_recovery(state)
        state.save()
        c = Client()
        self.password(c, 'admin')
        self.assertRedirects(c.post('/verification/', {'code': codes[0]}), '/')
        self.assertEqual(len(self.state(self.admin).recovery_hashes), 9)
        other = Client()
        self.password(other, 'admin')
        self.assertContains(other.post('/verification/', {'code': codes[0]}), 'Vérification impossible.')
        call_command('prepare_admin_totp', 'admin', '--reset', stdout=StringIO())
        self.assertEqual(c.get('/administration/').status_code, 302)
        self.assertFalse(self.state(self.admin).otp_enabled)
        self.assertFalse(self.state(self.admin).recovery_hashes)
        self.assertEqual(other.get('/verification/').status_code, 302)

    def test_expired_admin_session(self):
        c = Client()
        verified_client(c, self.admin)
        session = c.session
        session['plx_mfa_until'] = int(time.time()) - 1
        session.save()
        self.assertRedirects(c.get('/administration/'), '/login/')

    def test_promoted_user_needs_totp(self):
        c = Client()
        verified_client(c, self.admin)
        c.post(reverse('edit_account', args=[self.user.pk]), {'username': 'Reader', 'is_admin': 'on'})
        other = Client()
        self.assertRedirects(self.password(other), '/verification/')
        self.assertEqual(other.get('/administration/').status_code, 302)
        self.assertEqual(other.get('/verification/qr/').status_code, 404)


class BlockedSessionTests(TestCase):
    def test_inconsistent_blocked_state_fails_closed(self):
        from django.contrib.auth import get_user_model
        from django.test import Client
        from .models import AccountSecurity
        from .tests import verified_client
        from .accounts import current_admin
        from django.test import RequestFactory
        User = get_user_model()
        for admin in (False, True):
            with self.subTest(admin=admin):
                user = User.objects.create_user(f'blocked-state-{admin}', password='Long!State-42', is_superuser=admin, is_staff=admin)
                c = Client()
                if admin:
                    verified_client(c, user)
                else:
                    c.force_login(user)
                AccountSecurity.objects.update_or_create(user=user, defaults={'security_blocked': True})
                self.assertNotEqual(c.get('/').status_code, 200)
                self.assertNotIn('_auth_user_id', c.session)
