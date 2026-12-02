import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest
from contextlib import closing
from recovery_bundle import write_tar, read_tar, digest, VERSION, fresh_snapshot
from unittest.mock import patch
from types import SimpleNamespace

class RecoveryBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.files={n:self.root/n for n in ('instance.env','django_key','plex_token','catalogue.db')}
        self.files['instance.env'].write_text('PLX_DATA_ROOT=/srv/plx-community-test\nPLX_PORT=8766\nPLX_LIBRARY_FILMS=2,5\n')
        self.files['django_key'].write_text('fixture-'*10)
        self.files['plex_token'].write_text('fake-token-for-tests')
        with closing(sqlite3.connect(self.files['catalogue.db'])) as c:
            c.execute('CREATE TABLE sample(id INTEGER PRIMARY KEY, title TEXT)');c.execute('INSERT INTO sample VALUES (1,?)',('demo',));c.commit()
    def target(self):
        return Path(tempfile.mkdtemp(dir=self.root))
    def archive(self):
        out=io.BytesIO();write_tar(out,self.files);out.seek(0);return out
    @patch('recovery_bundle.compose')
    def test_fresh_snapshot_uses_backup_service(self, compose):
        name='plx-20261201T010203123456Z.db'
        compose.return_value=SimpleNamespace(stdout='Verified snapshot: '+name)
        self.assertEqual(fresh_snapshot(), name)
        compose.assert_called_once_with('exec','-T','backup','python','scripts/db_tools.py','backup')
    @patch('recovery_bundle.compose')
    def test_fresh_snapshot_rejects_unexpected_output(self, compose):
        for output in ('no snapshot', 'plx-20261201T010203123456Z.db plx-20261201T010203123457Z.db'):
            compose.return_value=SimpleNamespace(stdout=output)
            with self.assertRaises(ValueError): fresh_snapshot()
    def test_roundtrip(self):
        restored=read_tar(self.archive(),self.target())
        self.assertEqual({k:digest(v) for k,v in restored.items()},{k:digest(v) for k,v in self.files.items()})
    def test_roundtrip_apk(self):
        apk=self.root/'example.apk';apk.write_bytes(b'fake apk fixture, not distributable')
        meta=self.root/'current.json';meta.write_text(json.dumps({'sha256':digest(apk),'size':apk.stat().st_size}))
        self.files.update({'android/PLX.apk':apk,'android/current.json':meta})
        self.assertEqual(digest(read_tar(self.archive(),self.target())['android/PLX.apk']),digest(apk))
    def test_missing_apk_pair(self):
        self.files['android/PLX.apk']=self.files['plex_token']
        with self.assertRaises(ValueError): self.archive()
    def test_damaged_db(self):
        self.files['catalogue.db'].write_bytes(b'invalid')
        with self.assertRaises((ValueError,sqlite3.Error)):self.archive()
    def test_path_escape(self):
        target=self.target();out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w') as t:
            info=tarfile.TarInfo('../outside');info.size=1;t.addfile(info,io.BytesIO(b'x'))
        out.seek(0)
        with self.assertRaises(ValueError):read_tar(out,target)
        self.assertFalse((target.parent/'outside').exists())
    def test_link_refused(self):
        out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w') as t:
            info=tarfile.TarInfo('django_key');info.type=tarfile.SYMTYPE;info.linkname='/etc/passwd';t.addfile(info)
        out.seek(0)
        with self.assertRaises(ValueError):read_tar(out,self.target())
    def test_digest_mismatch(self):
        out=io.BytesIO();original=self.archive()
        with tarfile.open(fileobj=original) as src,tarfile.open(fileobj=out,mode='w') as dst:
            for member in src:
                data=src.extractfile(member).read()
                if member.name=='django_key':data=b'x'*len(data)
                dst.addfile(member,io.BytesIO(data))
        out.seek(0)
        with self.assertRaises(ValueError):read_tar(out,self.target())
    def test_duplicate_refused(self):
        out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w') as t:
            for _ in range(2):
                info=tarfile.TarInfo('django_key');info.size=1;t.addfile(info,io.BytesIO(b'x'))
        out.seek(0)
        with self.assertRaises(ValueError):read_tar(out,self.target())
    def test_other_instance_directory_refused(self):
        self.files['instance.env'].write_text('PLX_DATA_ROOT=/srv/unrelated\n')
        with self.assertRaises(ValueError):self.archive()

if __name__=='__main__':unittest.main()
