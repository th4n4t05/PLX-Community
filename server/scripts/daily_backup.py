#!/usr/bin/env python3
"""Isolated SQLite backup worker. Separate retention from manual / upgrade backups."""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import fcntl
import time
import sys
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from db_tools import copy_db

DB=Path(os.environ.get('PLX_DB_PATH','/data/plx.db'))
ROOT=Path(os.environ.get('PLX_BACKUP_DIR','/backups'))
OUT=ROOT/'daily'
STATUS=ROOT/'daily-status.json'
PATTERN=re.compile(r'daily-(\d{8}T\d{12}Z)\.db')

def safe_dir(path):
    if path.is_symlink() or not path.is_dir():
        raise RuntimeError('Répertoire de sauvegarde absent ou inattendu')

def prune(directory, now):
    removed=0
    for path in directory.iterdir():
        match=PATTERN.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        try:
            stamp=datetime.strptime(match[1],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if stamp < now-timedelta(days=30):
            path.unlink(); removed+=1
    return removed

def status(last, result):
    fd,temp=tempfile.mkstemp(prefix='.daily-status-',dir=STATUS.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump({'last_success':last,'result':result},f)
            f.flush(); os.fsync(f.fileno())
        os.chmod(temp,0o644)
        os.replace(temp,STATUS)
    finally:
        if os.path.exists(temp): os.unlink(temp)

def main():
    os.umask(0o077)
    for directory in (ROOT,DB.parent): safe_dir(directory)
    OUT.mkdir(mode=0o700,exist_ok=True)
    safe_dir(OUT)
    if DB.is_symlink() or not DB.is_file(): raise RuntimeError('Base inattendue')
    last=None
    try:
        if not STATUS.is_symlink() and STATUS.is_file():
            last=json.loads(STATUS.read_text()[:4096]).get('last_success')
    except (ValueError,OSError,AttributeError): pass
    try:
        if shutil.disk_usage(OUT).free < 2*1024**3+2*DB.stat().st_size:
            raise RuntimeError('Réserve disque insuffisante')
        now=datetime.now(timezone.utc)
        dest=OUT/f'daily-{now.strftime("%Y%m%dT%H%M%S%fZ")}.db'
        copy_db(DB,dest)
        # Check referential integrity as well as SQLite physical integrity.
        with closing(sqlite3.connect(dest.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
            if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                dest.unlink()
                raise RuntimeError('Clés étrangères invalides')
        last=now.isoformat()
        n=prune(OUT,now)
        status(last,'ok')
        print(f'Sauvegarde quotidienne vérifiée : {dest.name} ; anciennes sauvegardes supprimées : {n}')
    except Exception:
        status(last,'error')
        raise
def run_once():
    safe_dir(ROOT)
    with (ROOT/'.daily.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()


def due(now):
    try:
        data=json.loads(STATUS.read_text()[:4096])
        last=datetime.fromisoformat(data['last_success'])
        elapsed=(now-last).total_seconds()
        return data.get('result') != 'ok' or elapsed < 0 or elapsed >= 24*3600
    except (OSError,ValueError,TypeError,KeyError):
        return True


def verify_latest():
    safe_dir(OUT)
    files=sorted(p for p in OUT.iterdir() if PATTERN.fullmatch(p.name) and not p.is_symlink() and p.is_file())
    if not files: raise RuntimeError('No daily backup')
    with tempfile.TemporaryDirectory(dir=ROOT) as work:
        target=Path(work)/'restore.db'
        copy_db(files[-1],target)
        with closing(sqlite3.connect(target)) as conn:
            if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise RuntimeError('Foreign key check failed')
    print('Isolated SQLite restoration verified:',files[-1].name)


if __name__=='__main__':
    action=sys.argv[1:] or ['once']
    if action==['once']: run_once()
    elif action==['verify']: verify_latest()
    elif action==['worker']:
        while True:
            try:
                if due(datetime.now(timezone.utc)): run_once()
            except Exception as exc:
                print('Daily backup failed:',type(exc).__name__,file=sys.stderr,flush=True)
            time.sleep(3600)
    else: raise SystemExit('Use once, verify or worker')

