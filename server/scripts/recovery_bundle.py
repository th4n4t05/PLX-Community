#!/usr/bin/env python3
"""Encrypted export and isolated drill. No production restore command exists."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
VERSION = '2.0-preview3'
IMAGE = 'plx-community:' + VERSION
MAX_DB = 1024**3
LIMITS = {'instance.env': 8192, 'django_key': 4096, 'plex_token': 4096,
          'catalogue.db': MAX_DB, 'android/current.json': 8192, 'android/PLX.apk': 30*1024**2,
          'manifest.json': 8192}
REQUIRED = {'instance.env','django_key','plex_token','catalogue.db'}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def validate_file(path, maximum):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= maximum:
        raise ValueError('Unexpected recovery file')


def config(path):
    validate_file(path, LIMITS['instance.env'])
    values = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith('#'): continue
        key, sep, value = line.partition('=')
        if not sep or not re.fullmatch(r'PLX_[A-Z_]+', key) or key in values or not re.fullmatch(r'[A-Za-z0-9_+.,/:\[\]-]*', value):
            raise ValueError('Unexpected instance configuration')
        values[key] = value
    data = values.get('PLX_DATA_ROOT','')
    if not re.fullmatch(r'/srv/plx-community(?:-[a-z0-9]+)*', data):
        raise ValueError('Not a dedicated Community data directory')
    return values


def check_db(path):
    validate_file(path, MAX_DB)
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
        if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Invalid SQLite recovery data')


def check_members(files):
    if not REQUIRED <= set(files) or set(files) - (set(LIMITS)-{'manifest.json'}):
        raise ValueError('Unexpected recovery members')
    if ('android/current.json' in files) != ('android/PLX.apk' in files):
        raise ValueError('Incomplete APK pair')
    for name, path in files.items(): validate_file(path, LIMITS[name])
    config(files['instance.env'])
    if len(files['django_key'].read_text().strip()) < 50: raise ValueError('Invalid Django key')
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,256}', files['plex_token'].read_text().strip()): raise ValueError('Invalid Plex token')
    check_db(files['catalogue.db'])
    if 'android/PLX.apk' in files:
        meta = json.loads(files['android/current.json'].read_text())
        apk = files['android/PLX.apk']
        if meta['sha256'] != digest(apk) or meta['size'] != apk.stat().st_size:
            raise ValueError('APK publication digest mismatch')


def write_tar(stream, files):
    check_members(files)
    manifest = {'format': 1, 'release': VERSION, 'created_utc': datetime.now(timezone.utc).isoformat(),
                'files': {name: {'sha256': digest(path), 'size': path.stat().st_size} for name,path in files.items()}}
    import io
    data = json.dumps(manifest,sort_keys=True).encode()
    with tarfile.open(fileobj=stream,mode='w|',format=tarfile.USTAR_FORMAT) as tar:
        for name,path in sorted(files.items()):
            info=tarfile.TarInfo(name); info.size=path.stat().st_size; info.mode=0o600
            with path.open('rb') as f: tar.addfile(info,f)
        info=tarfile.TarInfo('manifest.json'); info.size=len(data); info.mode=0o600
        tar.addfile(info,io.BytesIO(data))


def read_tar(stream, target):
    files = {}
    with tarfile.open(fileobj=stream,mode='r|') as tar:
        for entry in tar:
            if entry.name not in LIMITS or entry.name in files or entry.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or not 0 < entry.size <= LIMITS[entry.name]:
                raise ValueError('Unsafe or unexpected archive member')
            path = target / entry.name
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as out, tar.extractfile(entry) as src:
                shutil.copyfileobj(src,out,1024*1024)
            if path.stat().st_size != entry.size: raise ValueError('Truncated archive member')
            files[entry.name]=path
    manifest=json.loads(files.pop('manifest.json').read_text())
    if manifest.get('format')!=1 or manifest.get('release')!=VERSION or set(manifest['files'])!=set(files):
        raise ValueError('Wrong recovery format or release')
    for name,path in files.items():
        if manifest['files'][name] != {'size':path.stat().st_size,'sha256':digest(path)}: raise ValueError('Recovery digest mismatch')
    check_members(files)
    return files


def compose(*args):
    env={k:v for k,v in os.environ.items() if not k.startswith(('PLX_','COMPOSE_'))}
    return subprocess.run(['docker','compose','--project-name','plx-community','--env-file',str(ROOT/'.env'),'-f',str(ROOT/'compose.yaml'),*args],cwd=ROOT,env=env,check=True,text=True,capture_output=True)


def fresh_snapshot():
    """The web container has no write access to the backup volume."""
    result=compose('exec','-T','backup','python','scripts/db_tools.py','backup')
    matches=re.findall(r'plx-\d{8}T\d{12}Z\.db',result.stdout)
    if len(matches)!=1: raise ValueError('Backup filename not found')
    return matches[0]


@contextmanager
def export_files():
    values=config(ROOT/'.env'); base=Path(values['PLX_DATA_ROOT'])
    if base.resolve()!=base or not base.is_dir(): raise ValueError('Unexpected data directory')
    # Snapshot through the running container (no root-owned SQLite sidecars).
    snapshot=fresh_snapshot()
    files={'instance.env':ROOT/'.env','django_key':base/'secrets/django_key',
           'plex_token':base/'plex-secret/token','catalogue.db':base/'backups'/snapshot}
    for path in files.values():
        if path.resolve()!=path: raise ValueError('Symlink in recovery source')
    release=base/'data/android-releases'
    if not release.exists():
        yield files; return
    if release.resolve()!=release or not release.is_dir(): raise ValueError('Unexpected release directory')
    # Share the publication lock so manifest and APK cannot change while copied.
    lock=release/'.lock'
    if lock.is_symlink() or not lock.is_file(): raise ValueError('Unexpected APK lock')
    with lock.open('rb') as f:
        fcntl.flock(f,fcntl.LOCK_SH)
        meta=release/'current.json'
        if meta.exists():
            validate_file(meta,LIMITS['android/current.json'])
            sha=json.loads(meta.read_text())['sha256']
            if not re.fullmatch(r'[0-9a-f]{64}',sha): raise ValueError('Invalid APK digest')
            files.update({'android/current.json':meta,'android/PLX.apk':release/(sha+'.apk')})
        yield files


def gpg_env():
    env=os.environ.copy()
    try:
        fd=os.open('/dev/tty',os.O_RDWR)
        try: env['GPG_TTY']=os.ttyname(fd)
        finally: os.close(fd)
    except OSError: raise ValueError('Run interactively with a terminal for the GPG passphrase') from None
    return env


def export(output):
    output=output.parent.resolve(strict=True)/output.name
    if output.suffix!='.gpg' or output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError('Choose a new .gpg filename in an existing private directory')
    if ROOT.parent in output.parents or Path('/srv') in output.parents:
        raise ValueError('Export outside the source tree and runtime data')
    with tempfile.TemporaryDirectory(prefix='.plx-export-',dir=output.parent) as tmp:
        encrypted=Path(tmp)/'bundle.gpg'
        with export_files() as files:
            proc=subprocess.Popen(['gpg','--symmetric','--cipher-algo','AES256','--output',str(encrypted)],stdin=subprocess.PIPE,env=gpg_env())
            try:
                with proc.stdin as stream: write_tar(stream,files)
                if proc.wait()!=0: raise RuntimeError('Encryption failed')
            finally:
                if proc.poll() is None: proc.kill();proc.wait()
        os.chmod(encrypted,0o600)
        os.link(encrypted,output)  # exclusive destination, no overwrite
    print('Encrypted export created. Verify with drill and copy off-host. No signing key included.')


def drill(archive):
    validate_file(archive,MAX_DB+64*1024**2)
    with tempfile.TemporaryDirectory(prefix='plx-recovery-') as tmp:
        staging=Path(tmp)/'source'; staging.mkdir(mode=0o700)
        proc=subprocess.Popen(['gpg','--decrypt',str(archive.resolve())],stdout=subprocess.PIPE,env=gpg_env())
        try:
            with proc.stdout as stream:
                files=read_tar(stream,staging)
                while stream.read(1024*1024): pass
            if proc.wait()!=0: raise RuntimeError('GPG integrity verification failed')
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
        # Only the copy and original key are mounted. No live instance paths,
        # no Plex token, no published port, no network.
        work=Path(tmp)/'drill'; work.mkdir(mode=0o700)
        shutil.copyfile(files['catalogue.db'],work/'restore.db')
        shutil.copyfile(files['django_key'],work/'django_key')
        (work/'.isolated-plx-recovery').touch()
        for p in (work,*work.iterdir()): os.chown(p,10001,10001)
        for p in work.iterdir(): p.chmod(0o600)
        image=subprocess.check_output(['docker','image','inspect',IMAGE,'--format','{{.Id}}'],text=True).strip()
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',image): raise ValueError('Unexpected image ID')
        subprocess.run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user','10001:10001','--memory','512m','--tmpfs','/tmp:rw,noexec,nosuid,size=64m,mode=1777','--mount',f'type=bind,source={work},target=/drill','-e','PLX_RECOVERY_DRILL=1','-e','PLX_DB_PATH=/drill/restore.db','-e','PLX_SECRET_FILE=/drill/django_key',image,'python','manage.py','recovery_drill'],check=True)
    print('Drill completed; production untouched. Recovery codes and mobile generation were changed only on the disposable copy.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['export','drill']); p.add_argument('file',type=Path); args=p.parse_args()
    if os.geteuid()!=0: p.error('Run as root on the Community test host')
    os.umask(0o077)
    try:
        (export if args.action=='export' else drill)(args.file)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,tarfile.TarError,sqlite3.Error,subprocess.CalledProcessError) as exc:
        # Do not log paths/secret values from parsing exceptions.
        p.exit(1,'Recovery operation failed: '+type(exc).__name__+'\n')
