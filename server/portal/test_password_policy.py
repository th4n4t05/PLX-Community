from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from .password_policy import CompositionValidator
from .tests import verified_client

STRONG = 'Q7!mZ2rK'
OLD = 'legacy-only-phrase'


class PasswordPolicyTests(SimpleTestCase):
    def test_eight_characters_and_unicode(self):
        for password in (STRONG, 'Éç7€mZ2k', 'Q7😀mZ2rK'):
            with self.subTest(password=password):
                validate_password(password)

    def test_seven_characters_rejected(self):
        with self.assertRaises(ValidationError) as exc:
            validate_password(STRONG[:-1])
        self.assertIn('password_too_short', [e.code for e in exc.exception.error_list])

    def test_each_required_class(self):
        for password, code in [('q7!mz2rk','upper'), ('Q7!MZ2RK','lower'), ('Qa!mZrrK','digit'), ('Q7amZ2rK','special'), ('Q7 mZ2rK','special')]:
            with self.subTest(code=code), self.assertRaises(ValidationError) as exc:
                CompositionValidator().validate(password)
            self.assertIn('password_missing_'+code, [e.code for e in exc.exception.error_list])

    def test_all_errors_returned(self):
        with self.assertRaises(ValidationError) as exc:
            CompositionValidator().validate('        ')
        self.assertEqual(len(exc.exception.error_list),4)

    def test_common_and_similarity_maintained(self):
        with self.assertRaises(ValidationError) as exc:
            validate_password('password')
        self.assertIn('password_too_common',[e.code for e in exc.exception.error_list])
        user=get_user_model()(username=STRONG)
        with self.assertRaises(ValidationError) as exc:
            validate_password(STRONG,user)
        self.assertIn('password_too_similar',[e.code for e in exc.exception.error_list])


class PasswordFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader=get_user_model().objects.create_user('lecteur',password=OLD)
        cls.admin=get_user_model().objects.create_superuser('operateur',password=OLD)

    def test_existing_password_still_works(self):
        self.assertRedirects(self.client.post('/login/',{'username':'lecteur','password':OLD}),'/')
        self.assertEqual(self.client.get('/compte/').status_code,200)

    def test_change_password_server_validation(self):
        self.client.force_login(self.reader)
        for candidate in ('Q7amZ2rK',STRONG):
            response=self.client.post('/compte/',{'old_password':OLD,'new_password1':candidate,'new_password2':candidate})
            self.reader.refresh_from_db()
            if candidate==STRONG:
                self.assertRedirects(response,'/compte/')
                self.assertTrue(self.reader.check_password(STRONG))
            else:
                self.assertEqual(response.status_code,200)
                self.assertTrue(self.reader.check_password(OLD))
                self.assertTrue(response.context['form'].errors)

    def test_admin_create_validation(self):
        verified_client(self.client,self.admin)
        for candidate in ('q7!mz2rk',STRONG):
            response=self.client.post(reverse('create_account'),{'username':'nouveau','password1':candidate,'password2':candidate})
            if candidate==STRONG:
                self.assertRedirects(response,reverse('administration'))
                self.assertTrue(get_user_model().objects.get(username='nouveau').check_password(STRONG))
            else:
                self.assertEqual(response.status_code,200)
                self.assertFalse(get_user_model().objects.filter(username='nouveau').exists())

    def test_admin_reset_validation(self):
        verified_client(self.client,self.admin)
        url=reverse('reset_password',args=[self.reader.pk])
        for candidate in ('Q7!MZ2RK',STRONG):
            response=self.client.post(url,{'password1':candidate,'password2':candidate})
            self.reader.refresh_from_db()
            if candidate==STRONG:
                self.assertRedirects(response,reverse('administration'))
                self.assertTrue(self.reader.check_password(STRONG))
            else:
                self.assertEqual(response.status_code,200)
                self.assertTrue(self.reader.check_password(OLD))

    def test_cli_create_and_reset_enforce_policy(self):
        for command,name in [('create_plx_user','nouveau'),('reset_admin_password','operateur')]:
            with patch('portal.management.commands.'+command+'.getpass',side_effect=['Q7amZ2rK']*2):
                with self.assertRaises(CommandError):
                    call_command(command,name)
            with patch('portal.management.commands.'+command+'.getpass',side_effect=[STRONG]*2):
                call_command(command,name)
            self.assertTrue(get_user_model().objects.get(username=name).check_password(STRONG))

    def test_script_scope_and_private_form(self):
        anonymous=Client()
        self.assertNotContains(anonymous.get('/login/'),'password-policy.js')
        self.assertEqual(anonymous.get('/compte/').status_code,302)
        self.client.force_login(self.reader)
        r=self.client.get('/compte/')
        self.assertContains(r,'data-password-rules')
        self.assertIn("script-src 'self'",r['Content-Security-Policy'])
        self.assertNotIn('unsafe-inline',r['Content-Security-Policy'])
        self.assertNotIn('script-src',self.client.get('/')['Content-Security-Policy'])
        verified_client(self.client,self.admin)
        for url in (reverse('create_account'),reverse('reset_password',args=[self.reader.pk])):
            r=self.client.get(url)
            self.assertContains(r,'data-password-rules')
            self.assertIn("script-src 'self'",r['Content-Security-Policy'])
        r=self.client.get(reverse('edit_account',args=[self.reader.pk]))
        self.assertNotContains(r,'data-password-rules')
        self.assertNotIn('script-src',r['Content-Security-Policy'])
