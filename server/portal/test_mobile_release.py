import json
import hashlib
import io
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from .mobile_models import MobileState
from .models import AccountSecurity
from .accounts import revoke
from .tests import verified_client

class MobileReleaseTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.reader=U.objects.create_user('appreader',password='Long!Reader-42')
        self.admin=U.objects.create_superuser('appadmin',password='Long!Admin-42')
        self.state=MobileState.objects.create(pk=1,enabled=True)
        self.client.force_login(self.reader)
    def test_anonymous(self):
        c=Client()
        for path in ('session/','session/sync/','release/','release/apk/'):
            r=c.get('/api/v1/mobile/'+path);self.assertEqual(r.status_code,401);self.assertIn('no-store',r['Cache-Control'])
    def test_session_snapshot_and_delta(self):
        r=self.client.get('/api/v1/mobile/session/').json();self.assertEqual(r['user_id'],self.reader.pk);self.assertFalse(r['admin']);self.assertEqual(r['pending'],0)
        p='/api/v1/mobile/session/sync/'
        r=self.client.get(p).json();self.assertEqual(r['items'],[])
        self.assertEqual(self.client.get(p,{'mode':'delta','cursor':0,'generation':r['generation']}).json()['changes'],[])
    def test_revoke_and_password_change(self):
        revoke(self.reader);self.assertNotEqual(self.client.get('/api/v1/mobile/session/').status_code,200)
        self.client.force_login(self.reader);s=self.client.session;s['plx_generation']=1;s.save()
        AccountSecurity.objects.filter(user=self.reader).update(must_change_password=True)
        self.assertNotEqual(self.client.get('/api/v1/mobile/session/sync/').status_code,200)
    def test_admin_requires_mfa(self):
        c=Client();c.force_login(self.admin);self.assertNotEqual(c.get('/api/v1/mobile/session/').status_code,200)
        verified_client(c,self.admin);self.assertTrue(c.get('/api/v1/mobile/session/').json()['admin'])
        self.assertEqual(self.client.get('/administration/android/').status_code,403)
    def test_disabled(self):
        self.state.enabled=False;self.state.save();self.assertEqual(self.client.get('/api/v1/mobile/session/').status_code,503)
    def test_publication_and_download(self):
        c=Client();verified_client(c,self.admin)
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('AndroidManifest.xml',b'test');z.writestr('classes.dex',b'test')
        with tempfile.TemporaryDirectory() as d,patch('portal.mobile_release.root',return_value=Path(d)):
            p='/administration/android/'
            args={'version':'1.0.1','code':'101','notes':'Essai','apk':SimpleUploadedFile('app.apk',b.getvalue())}
            self.assertEqual(c.post(p,args).status_code,302)
            m=self.client.get('/api/v1/mobile/release/').json()['release'];self.assertEqual(m['version_code'],101)
            r=self.client.get('/api/v1/mobile/release/apk/',{'sha256':m['sha256']});self.assertEqual(r.status_code,200);self.assertEqual(b''.join(r.streaming_content),b.getvalue());r.close()
            self.assertEqual(self.client.get('/api/v1/mobile/release/apk/',{'sha256':'wrong'}).status_code,404)
            self.assertEqual(c.post(p,{'action':'withdraw'}).status_code,302)
            self.assertIsNone(self.client.get('/api/v1/mobile/release/').json()['release'])

    def test_invalid_release_manifest_fails_closed(self):
        data = b'test-apk'
        sha = hashlib.sha256(data).hexdigest()
        valid = dict(sha256=sha, size=len(data), version_code=101, version='1.0.1', notes='')
        with tempfile.TemporaryDirectory() as d, patch('portal.mobile_release.root', return_value=Path(d)):
            root = Path(d)
            apk = root / (sha + '.apk')
            apk.write_bytes(data)
            manifest = root / 'current.json'
            for changes in (
                {'sha256': '../invalid'}, {'size': True}, {'size': len(data)+1},
                {'version_code': True}, {'version_code': '101'}, {'version_code': 0},
                {'version': None}, {'notes': ['invalid']}, {'notes': 'x'*1001},
            ):
                with self.subTest(changes=list(changes)):
                    manifest.write_text(json.dumps({**valid, **changes}))
                    self.assertIsNone(self.client.get('/api/v1/mobile/release/').json()['release'])
                    self.assertEqual(self.client.get('/api/v1/mobile/release/apk/', {'sha256': sha}).status_code, 404)
            manifest.write_text(json.dumps({**valid, 'unexpected': 'not public metadata'}))
            self.assertEqual(self.client.get('/api/v1/mobile/release/').json()['release'], valid)
            apk.unlink()
            self.assertIsNone(self.client.get('/api/v1/mobile/release/').json()['release'])
