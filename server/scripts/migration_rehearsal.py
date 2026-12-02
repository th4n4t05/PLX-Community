"""Offline migration and rollback rehearsal using ONLY generated test data.

Run in the preflight container, without network or host volumes. This tests
historical schema migrations with the current image, not a released old image.
"""
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import timedelta

from db_tools import copy_db

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def fingerprint(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rehearsal(root):
    # Override inherited settings BEFORE Django setup; never open a live DB.
    live = root / 'fixture.db'
    snapshot = root / 'baseline.db'
    rollback = root / 'rollback.db'
    os.environ['DJANGO_SETTINGS_MODULE'] = 'plx.settings'
    os.environ['PLX_BUILD_STATIC'] = '1'
    os.environ['PLX_DB_PATH'] = str(live)
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.hashers import make_password, check_password
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.utils import timezone
    from portal.otp import new_secret, secret_bytes
    from portal.recovery import verify_database
    from types import SimpleNamespace

    assert Path(settings.DATABASES['default']['NAME']) == live
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    targets = [node for node in latest if node[0] != 'portal']
    targets.append(('portal', '0006_content_requests'))
    executor.migrate(targets)
    old = executor.loader.project_state(targets).apps
    password = 'Synthetic!Migration42'
    user = old.get_model('auth', 'User').objects.create(
        username='fixture-owner', password=make_password(password),
        is_superuser=True, is_staff=True)
    secret = new_secret()
    original_secret = secret_bytes(SimpleNamespace(otp_secret=secret))
    old.get_model('portal', 'AccountSecurity').objects.create(
        user_id=user.pk, generation=4, otp_enabled=True, otp_secret=secret)
    now = timezone.now()
    movie = old.get_model('portal', 'CatalogItem').objects.create(
        plex_key='42', section_key='1', category='films', kind='movie',
        title='Fixture title', sort_title='Fixture title', first_seen=now,
        last_seen=now, added_at=now-timedelta(days=1))
    requests = []
    for status in ('pending', 'cancelled'):
        item = old.get_model('portal', 'ContentRequest').objects.create(
            creator_id=user.pk, category='films', kind='movie',
            title='Fixture '+status, normalized_title='fixture '+status,
            private_comment='Synthetic private note', status=status)
        requests.append(item.pk)
        old.get_model('portal', 'RequestEvent').objects.create(
            request_id=item.pk, actor_id=user.pk, status=status)
    connection.close()
    copy_db(live, snapshot)
    initial_hash = fingerprint(snapshot)

    # Rehearse forward migrations on the generated working copy.
    executor = MigrationExecutor(connection)
    executor.migrate(latest)
    from django.contrib.auth import get_user_model
    from portal.models import AccountSecurity, LibraryAvatar
    from portal.catalog_models import CatalogItem
    from portal.request_models import ContentRequest, RequestEvent, RequestVote
    from portal.mobile_models import MobileState
    counts = verify_database()
    assert counts['users'] == 1 and counts['totp'] == 1 and counts['catalogue'] == 1
    assert counts['requests'] == 2 and counts['request_events'] == 2
    assert get_user_model().objects.get(pk=user.pk).check_password(password)
    state = AccountSecurity.objects.get(user_id=user.pk)
    assert state.generation == 4 and secret_bytes(state) == original_secret
    assert CatalogItem.objects.get(pk=movie.pk).title == 'Fixture title'
    assert list(ContentRequest.objects.filter(pk__in=requests).order_by('pk').values_list(
        'private_comment', flat=True)) == ['Synthetic private note'] * 2
    assert RequestEvent.objects.filter(request_id__in=requests).count() == 2
    assert list(RequestVote.objects.filter(request_id__in=requests).order_by(
        'request_id').values_list('active', flat=True)) == [True, False]
    assert LibraryAvatar.objects.exists()
    assert not MobileState.objects.exists()
    assert not MigrationExecutor(connection).migration_plan(latest)
    connection.close()

    # Restore a separate copy of the pre-migration snapshot, not a reverse
    # migration. Verify old schema, business rows and credential fields.
    copy_db(snapshot, rollback)
    assert fingerprint(snapshot) == initial_hash
    with closing(sqlite3.connect(rollback.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        applied = db.execute("SELECT name FROM django_migrations WHERE app='portal'").fetchall()
        assert ('0006_content_requests',) in applied
        assert ('0012_mobile_pilot',) not in applied
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='portal_requestvote'").fetchone() is None
        restored = db.execute('SELECT password FROM auth_user WHERE id=?', (user.pk,)).fetchone()[0]
        assert check_password(password, restored)
        assert db.execute('SELECT generation, otp_secret FROM portal_accountsecurity WHERE user_id=?',
                          (user.pk,)).fetchone() == (4, secret)
        assert db.execute('SELECT status, private_comment FROM portal_contentrequest ORDER BY id').fetchall() == [
            ('pending', 'Synthetic private note'), ('cancelled', 'Synthetic private note')]
    print('Synthetic schema 0006 -> current: migration, data preservation and separate snapshot rollback OK.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='plx-migration-fixture-') as tmp:
        rehearsal(Path(tmp))
