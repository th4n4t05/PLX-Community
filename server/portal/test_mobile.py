import hashlib
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from .mobile_models import MobileState, MobileDevice, MobileChange
from .catalog_models import SyncJob, CatalogItem
from .plex_sync import run_job
from .test_catalog import FakePlex
from .accounts import revoke

class MobileTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('mobile',password='Mobile!Test123')
        self.state=MobileState.objects.create(pk=1,enabled=True)
        self.token='A'*43
        MobileDevice.objects.create(user=self.user,label='test',digest=hashlib.sha256(self.token.encode()).hexdigest(),account_generation=0,expires_at=timezone.now()+timedelta(hours=1))
    def get(self,**params):
        return self.client.get('/api/v1/mobile/sync/',params,HTTP_AUTHORIZATION='Bearer '+self.token)
    def sync(self,p):
        job=SyncJob.objects.create(status='running',requested_by='test');run_job(job.pk,lambda:p);job.refresh_from_db();self.assertEqual(job.status,'success',job.message)
    def test_auth_and_revoke(self):
        self.assertEqual(self.client.get('/api/v1/mobile/sync/').status_code,401)
        self.assertEqual(self.get().status_code,200);revoke(self.user);self.assertEqual(self.get().status_code,401)
    def test_delta_and_noop(self):
        p=FakePlex();self.sync(p); head=self.get().json()['head'];self.assertGreater(head,0)
        self.sync(p);self.assertEqual(self.get().json()['head'],head)
        p.data[('1',1)].pop(0);self.sync(p)
        r=self.get(mode='delta',cursor=head,generation=str(self.state.generation)).json()
        self.assertEqual(len(r['changes']),1);self.assertIsNone(r['changes'][0]['item'])
    def test_wrong_generation(self):
        self.assertEqual(self.get(mode='delta',cursor=0,generation='old').status_code,409)
    def test_disabled_and_admin(self):
        self.state.enabled=False;self.state.save();self.assertEqual(self.get().status_code,503)
        self.user.is_superuser=True;self.user.save();self.assertEqual(self.get().status_code,401)
