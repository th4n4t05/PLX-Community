import uuid
from datetime import datetime, timezone as utc
from unittest.mock import patch
from django_otp.oath import hotp
from django.utils import timezone
from .catalog_models import SyncJob
from .otp import check_totp
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from .models import AccountSecurity
from .mobile_models import MobileState, MobileChange, MobileDevice
from .otp import new_secret, secret_bytes
from .recovery import invalidate_restored_access

class RecoveryTests(TestCase):
    def test_revocation_preserves_totp_and_rotates_mobile(self):
        user = get_user_model().objects.create_user('sample_admin', password='Long!Sample-42')
        account = AccountSecurity.objects.create(user=user, otp_enabled=True, otp_secret=new_secret(),
                                                generation=5, recovery_hashes=['old'], enrollment_hash='old', enrollment_until=42)
        secret = secret_bytes(account)
        session = SessionStore(); session['example'] = 1; session.save()
        mobile = MobileState.objects.create(pk=1, enabled=True, generation=uuid.uuid4(), revision=7, floor=2)
        generation = mobile.generation
        MobileChange.objects.create(revision=7, item_id=1, payload=None, created_at='2026-01-01T00:00:00Z', job_id=1)
        self.assertEqual(invalidate_restored_access(), 1)
        account.refresh_from_db(); mobile.refresh_from_db()
        self.assertEqual(account.generation, 6)
        self.assertEqual(secret_bytes(account), secret)
        self.assertEqual(account.recovery_hashes, [])
        self.assertEqual(account.enrollment_hash, '')
        self.assertFalse(Session.objects.exists())
        self.assertFalse(MobileChange.objects.exists())
        self.assertFalse(MobileDevice.objects.exists())
        self.assertNotEqual(mobile.generation, generation)
        self.assertEqual((mobile.revision, mobile.floor, mobile.enabled), (0,0,True))

    def test_command_refuses_normal_database(self):
        with self.assertRaises(CommandError): call_command('recovery_drill')


    def test_restore_rejects_codes_from_current_window(self):
        user = get_user_model().objects.create_user('restore-replay', password='Long!Replay-42')
        now = 1800000000
        step = now // 30
        account = AccountSecurity.objects.create(user=user, otp_enabled=True, otp_secret=new_secret(),
                                                otp_last_step=step-100)
        future = get_user_model().objects.create_user('future-counter', password='Long!Future-42')
        future_state = AccountSecurity.objects.create(user=future, otp_enabled=True, otp_secret=new_secret(),
                                                     otp_last_step=step+10)
        with patch('portal.recovery.timezone.now', return_value=datetime.fromtimestamp(now, tz=utc.utc)):
            invalidate_restored_access()
        account.refresh_from_db()
        future_state.refresh_from_db()
        self.assertEqual(account.otp_last_step, step+1)
        self.assertEqual(future_state.otp_last_step, step+10)
        key = secret_bytes(account)
        for previous in (step-1, step, step+1):
            self.assertFalse(check_totp(account, f'{hotp(key, previous):06d}', now))
        self.assertTrue(check_totp(account, f'{hotp(key, step+2):06d}', now+60))

    def test_pending_jobs_and_tokens_are_invalidated_on_copy(self):
        user = get_user_model().objects.create_user('restore-device', password='Long!Device-42')
        MobileDevice.objects.create(user=user,label='fixture',digest='a'*64,account_generation=0,
                                    expires_at=timezone.now())
        jobs = [SyncJob.objects.create(requested_by='test',status=status) for status in ('queued','running','success')]
        invalidate_restored_access()
        self.assertFalse(MobileDevice.objects.exists())
        for job in jobs:
            job.refresh_from_db()
        self.assertEqual([job.status for job in jobs], ['failed','failed','success'])
        self.assertTrue(all(job.finished_at for job in jobs[:2]))
