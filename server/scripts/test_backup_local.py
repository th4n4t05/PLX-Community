import sqlite3
import subprocess
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from contextlib import closing
from db_tools import copy_db
from daily_backup import prune

class LocalBackupTests(unittest.TestCase):
    def test_online_wal_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'source.db'; dest=root/'backup.db'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('PRAGMA journal_mode=WAL')
                conn.execute('CREATE TABLE test (id INTEGER PRIMARY KEY, value TEXT)')
                conn.execute('INSERT INTO test VALUES (1,?)',('PLX',)); conn.commit()
                copy_db(db,dest)
                conn.execute('UPDATE test SET value=?',('nouveau',)); conn.commit()
                with closing(sqlite3.connect(dest)) as copied:
                    self.assertEqual(copied.execute('SELECT value FROM test').fetchone(),('PLX',))
                    self.assertEqual(copied.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
                copy_db(dest,root/'restore.db')
                with closing(sqlite3.connect(root/'restore.db')) as restored:
                    self.assertEqual(restored.execute('SELECT value FROM test').fetchone(),('PLX',))
    def test_prune_only_old_daily(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); now=datetime(2026,11,29,tzinfo=timezone.utc)
            old=root/f'daily-{(now-timedelta(days=31)).strftime("%Y%m%dT%H%M%S%fZ")}.db'
            recent=root/f'daily-{(now-timedelta(days=29)).strftime("%Y%m%dT%H%M%S%fZ")}.db'
            manual=root/'plx-20261001T000000000000Z.db'; malformed=root/'daily-incorrect.db'; link=root/'daily-20200101T000000000000Z.db'
            for f in (old,recent,manual,malformed): f.touch()
            link.symlink_to(manual)
            self.assertEqual(prune(root,now),1)
            self.assertFalse(old.exists())
            for f in (recent,manual,malformed,link): self.assertTrue(f.exists())
    def test_worker_and_isolated_restore(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work); data=root/'data'; data.mkdir(); backups=root/'backups'; backups.mkdir()
            db=data/'plx.db'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE sample(value TEXT)');conn.execute('INSERT INTO sample VALUES (?)',('example',));conn.commit()
            env={**os.environ,'PLX_DB_PATH':str(db),'PLX_BACKUP_DIR':str(backups)}
            worker=Path(__file__).with_name('daily_backup.py')
            for action in ('once','verify'):
                subprocess.run([sys.executable,str(worker),action],env=env,check=True,capture_output=True)
            self.assertEqual(json.loads((backups/'daily-status.json').read_text())['result'],'ok')
            self.assertEqual(len(list((backups/'daily').glob('*.db'))),1)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT value FROM sample').fetchall(),[('example',)])

if __name__=='__main__': unittest.main()
