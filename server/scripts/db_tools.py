"""SQLite online backup and offline restore, run inside the PLX image."""
import argparse
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path

DB = Path(os.environ.get('PLX_DB_PATH', '/data/plx.db'))
BACKUPS = Path(os.environ.get('PLX_BACKUP_DIR', '/backups'))

def copy_db(source, dest):
    if not source.is_file():
        raise FileNotFoundError(source)
    fd, temp = tempfile.mkstemp(prefix='.plx-', dir=dest.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True, timeout=15)) as src, closing(sqlite3.connect(temp)) as dst:
            src.backup(dst, pages=128, sleep=0.1)
            if dst.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError('Vérification SQLite échouée')
            dst.commit()
        # Connections are closed before the atomic replacement.
        with open(temp, 'rb') as f:
            os.fsync(f.fileno())
        os.replace(temp, dest)
        dir_fd = os.open(dest.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def backup():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest = BACKUPS / f'plx-{stamp}.db'
    copy_db(DB, dest)
    print(f'Sauvegarde vérifiée : {dest.name}')
    return dest

def restore(name):
    if Path(name).name != name or not name.startswith('plx-') or not name.endswith('.db'):
        raise ValueError('Nom de sauvegarde invalide')
    source = BACKUPS / name
    if not source.is_file():
        raise FileNotFoundError(source)
    if any(Path(str(DB) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
        raise RuntimeError('Fichiers SQLite auxiliaires présents. Ne rien effacer; demander un diagnostic.')
    if DB.exists():
        backup()
    copy_db(source, DB)
    print('Restauration terminée. Ne démarrer que la version compatible.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['backup', 'restore'])
    parser.add_argument('name', nargs='?')
    parser.add_argument('--confirm-offline', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == 'backup':
        backup()
    elif args.confirm_offline and args.name:
        restore(args.name)
    else:
        parser.error('Arrêter PLX, vérifier son arrêt, puis indiquer le fichier et --confirm-offline.')
