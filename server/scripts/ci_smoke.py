#!/usr/bin/env python3
"""GitHub-hosted CI only: boot a disposable Compose stack against a fake Plex API."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

TOKEN = 'synthetic-ci-token'
SERVER = Path(__file__).resolve().parent.parent  # also safe for /ci-fixture.py in the fixture container
SECTIONS = [
    {'key': '101', 'title': 'Fixture HD', 'type': 'movie'},
    {'key': '102', 'title': 'Fixture UHD', 'type': 'movie'},
]


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get('X-Plex-Token') != TOKEN:
            self.send_error(401)
            return
        url = urlsplit(self.path)
        if url.path == '/identity':
            data = {'machineIdentifier': 'synthetic-ci-plex'}
        elif url.path == '/library/sections':
            data = {'Directory': SECTIONS}
        elif url.path in ('/library/sections/101/all', '/library/sections/102/all'):
            query = parse_qs(url.query)
            if query.get('type') != ['1']:
                self.send_error(400)
                return
            section = int(url.path.split('/')[3])
            phase = getattr(self.server, 'phase_path', Path('/fixture-control/phase')).read_text().strip()
            indexes = [1, 2, 3, 4]
            if section == 101 and phase == 'changed':
                indexes = [2, 3, 4, 5]
            rows = [
                {'ratingKey': str(section * 10 + i), 'type': 'movie',
                 'title': f'Fixture {section}-{i}', 'year': 2020,
                 'guid': f'plex://movie/fixture-{section}-{i}'}
                for i in indexes
            ]
            start = int(query.get('X-Plex-Container-Start', ['0'])[0])
            limit = int(query.get('X-Plex-Container-Size', ['200'])[0])
            page = rows[start:start + limit]
            data = {'Metadata': page, 'size': len(page), 'offset': start, 'totalSize': len(rows)}
        else:
            self.send_error(404)
            return
        body = json.dumps({'MediaContainer': data}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def host_http(port, path, expected):
    try:
        response = build_opener(NoRedirect()).open(f'http://127.0.0.1:{port}{path}', timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        assert response.code == expected, (path, response.code, expected)
        assert 'no-store' in response.headers.get('Cache-Control', '')
        assert 'noindex' in response.headers.get('X-Robots-Tag', '')



def https_checks(run, dc, web_shell, work, envfile, port):
    """Use a real TLS socket with a disposable trusted certificate, not a public DNS name."""
    import http.client
    import ssl
    import threading
    from http.cookies import SimpleCookie
    from urllib.parse import urlencode

    host = 'plx-ci.example.invalid'
    origin = 'https://' + host
    env = envfile.read_text().replace('PLX_WEB_SETTINGS=plx.settings', 'PLX_WEB_SETTINGS=plx.public_settings')
    envfile.write_text(env.replace('PLX_PUBLIC_HOST=\n', 'PLX_PUBLIC_HOST=' + host + '\n'))
    dc('up', '-d', '--no-build', '--force-recreate', '--wait', '--wait-timeout', '90', 'web')
    password = secrets.token_urlsafe(24) + '!aA1'
    web_shell(
        "from django.contrib.auth import get_user_model; from portal.models import AccountSecurity; "
        "from portal.otp import new_secret; "
        f"U=get_user_model(); U.objects.create_user('ci-member',password={password!r}); "
        f"a=U.objects.create_superuser('ci-admin',password={password!r}); "
        "AccountSecurity.objects.create(user=a,otp_enabled=True,otp_secret=new_secret()); print('created')"
    )
    dc('exec', '-T', 'web', 'python', 'manage.py', 'mobile_pilot', 'enable')
    cert, key = work / 'tls.crt', work / 'tls.key'
    run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
        '-subj', '/CN=' + host, '-addext', 'subjectAltName=DNS:' + host,
        '-keyout', str(key), '-out', str(cert), capture=True)

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def forward(self):
            if self.headers.get('Host') != host:
                self.send_error(400)
                return
            body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            # Only explicitly allowed headers are passed through. Forwarded scheme
            # and Host are set by the trusted TLS terminator, never the caller.
            headers = {k: self.headers[k] for k in ('Cookie', 'Content-Type', 'Origin', 'Referer', 'Accept')
                       if k in self.headers}
            headers.update({'Host': host, 'X-Forwarded-Proto': 'https'})
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
            try:
                connection.request(self.command, self.path, body=body, headers=headers)
                reply = connection.getresponse()
                payload = reply.read()
                self.send_response(reply.status)
                for k, v in reply.getheaders():
                    if k.lower() not in ('connection', 'transfer-encoding', 'content-length', 'server', 'date'):
                        self.send_header(k, v)
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            finally:
                connection.close()

        do_GET = do_POST = forward

    proxy = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    proxy.socket = ctx.wrap_socket(proxy.socket, server_side=True)
    thread = threading.Thread(target=proxy.serve_forever, daemon=True)
    thread.start()
    trust = ssl.create_default_context(cafile=str(cert))

    class LocalTLS(http.client.HTTPSConnection):
        def connect(self):
            raw = socket.create_connection(('127.0.0.1', proxy.server_port), timeout=10)
            try:
                self.sock = self._context.wrap_socket(raw, server_hostname=host)
            except Exception:
                raw.close()
                raise

    def request(path, cookies, expected, form=None, bad_origin=False):
        headers = {'Host': host, 'X-Forwarded-Proto': 'http'}  # must be overwritten
        if cookies:
            headers['Cookie'] = '; '.join(k + '=' + v for k, v in cookies.items())
        body = None
        if form is not None:
            body = urlencode(form)
            headers.update({'Content-Type': 'application/x-www-form-urlencoded',
                            'Origin': 'https://other.example.invalid' if bad_origin else origin,
                            'Referer': origin + path})
        conn = LocalTLS(host, context=trust, timeout=15)
        try:
            conn.request('POST' if form is not None else 'GET', path, body=body, headers=headers)
            reply = conn.getresponse()
            payload = reply.read()
            assert reply.status == expected, (path, reply.status, expected)
            assert 'no-store' in reply.getheader('Cache-Control', '')
            assert 'noindex' in reply.getheader('X-Robots-Tag', '')
            assert 'max-age=86400' in reply.getheader('Strict-Transport-Security', '')
            for name, value in reply.getheaders():
                if name.lower() == 'set-cookie':
                    jar = SimpleCookie()
                    jar.load(value)
                    for k, morsel in jar.items():
                        if k in ('plx_csrf', 'plx_session'):
                            assert morsel['secure'] and morsel['httponly']
                            assert morsel['samesite'].lower() == 'lax'
                        if morsel.value:
                            cookies[k] = morsel.value
                        else:
                            cookies.pop(k, None)
            return reply.getheader('Location'), payload
        finally:
            conn.close()

    try:
        # The certificate must fail with the normal public trust store.
        conn = LocalTLS(host, context=ssl.create_default_context(), timeout=10)
        try:
            conn.request('GET', '/login/', headers={'Host':host})
            raise AssertionError('Untrusted CI certificate accepted')
        except ssl.SSLCertVerificationError:
            pass
        finally:
            conn.close()
        for supplied_host, status in ((host, 301), ('bad.example.invalid', 400)):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            try:
                conn.request('GET', '/login/', headers={'Host': supplied_host})
                response = conn.getresponse()
                response.read()
                assert response.status == status, (supplied_host, response.status)
            finally:
                conn.close()
        member = {}
        request('/login/', member, 200)
        request('/catalogue/', member, 302)
        request('/api/v1/mobile/session/', member, 401)
        form = {'username':'ci-member', 'password':password, 'csrfmiddlewaretoken':member['plx_csrf']}
        request('/login/', member, 403, form, bad_origin=True)
        request('/login/', member, 302, form)
        request('/catalogue/', member, 200)
        request('/administration/instance/', member, 403)
        request('/api/v1/mobile/session/', member, 200)
        admin = {}
        request('/login/', admin, 200)
        loc, _ = request('/login/', admin, 302, {'username':'ci-admin', 'password':password,
                                                  'csrfmiddlewaretoken':admin['plx_csrf']})
        assert loc == '/verification/'
        request('/administration/instance/', admin, 302)
        request('/verification/', admin, 200)
        code = web_shell("import time; from django_otp.oath import hotp; from portal.otp import secret_bytes; "
                         "from portal.models import AccountSecurity; "
                         "print('%06d' % hotp(secret_bytes(AccountSecurity.objects.get(user__username='ci-admin')),int(time.time())//30))")
        request('/verification/', admin, 302, {'code':code, 'csrfmiddlewaretoken':admin['plx_csrf']})
        request('/administration/instance/', admin, 200)
        print('TLS, trusted proxy, Host rejection, secure cookies, CSRF, user and TOTP admin: OK', flush=True)
    finally:
        proxy.shutdown()
        proxy.server_close()
        thread.join(timeout=5)


def recovery_checks(run, dc, web_shell, work, data, envfile):
    """Round-trip a real test instance snapshot and revoke sessions on an offline copy."""
    import hashlib
    import re
    import shutil
    from recovery_bundle import write_tar, read_tar
    result = dc('run', '--rm', '--no-deps', '-T', 'backup', 'python', 'scripts/db_tools.py', 'backup', capture=True)
    names = re.findall(r'plx-\d{8}T\d{12}Z\.db', result.stdout)
    assert len(names) == 1
    source = work / 'archive-source'
    source.mkdir(mode=0o700)
    # Archive validator expects a dedicated production-style root. The actual CI
    # paths are random disposable directories; normalize this metadata only.
    env = envfile.read_text().replace('PLX_DATA_ROOT=' + str(data), 'PLX_DATA_ROOT=/srv/plx-community-ci')
    (source / 'instance.env').write_text(env)
    files = {'instance.env': source / 'instance.env'}
    for name, src in [('django_key', data / 'secrets/django_key'),
                      ('plex_token', data / 'plex-secret/token'),
                      ('catalogue.db', data / 'backups' / names[0])]:
        dest = source / name
        run('sudo', '-n', 'cp', '--', str(src), str(dest))
        run('sudo', '-n', 'chown', str(os.getuid()) + ':' + str(os.getgid()), str(dest))
        dest.chmod(0o600)
        files[name] = dest
    archive = work / 'synthetic.tar'
    with archive.open('wb') as stream:
        write_tar(stream, files)
    # Test-only batch GPG. Passphrase delivered on stdin, not CLI or logs.
    # This is not a test of interactive pinentry on a real host.
    gpg_home = work / 'gpg'
    gpg_home.mkdir(mode=0o700)
    encrypted = work / 'synthetic.tar.gpg'
    decrypted = work / 'decrypted.tar'
    passphrase = secrets.token_urlsafe(32) + '\n'
    cmd = ['gpg', '--homedir', str(gpg_home), '--batch', '--pinentry-mode', 'loopback', '--passphrase-fd', '0']
    subprocess.run([*cmd, '--symmetric', '--cipher-algo', 'AES256', '--output', str(encrypted), str(archive)],
                   input=passphrase, text=True, check=True, capture_output=True, timeout=60)
    subprocess.run([*cmd, '--decrypt', '--output', str(decrypted), str(encrypted)],
                   input=passphrase, text=True, check=True, capture_output=True, timeout=60)
    staging = work / 'archive-restored'
    staging.mkdir(mode=0o700)
    with decrypted.open('rb') as stream:
        restored = read_tar(stream, staging)
    assert all(hashlib.sha256(p.read_bytes()).digest() == hashlib.sha256(restored[n].read_bytes()).digest()
               for n, p in files.items())
    drill = work / 'drill'
    drill.mkdir(mode=0o700)
    shutil.copyfile(restored['catalogue.db'], drill / 'restore.db')
    shutil.copyfile(restored['django_key'], drill / 'django_key')
    (drill / '.isolated-plx-recovery').touch()
    for p in drill.iterdir():
        p.chmod(0o600)
    run('sudo', '-n', 'chown', '-R', '10001:10001', str(drill))
    before = web_shell("from django.contrib.sessions.models import Session; print(Session.objects.count())")
    assert int(before) >= 2
    run('docker', 'run', '--rm', '--network', 'none', '--read-only', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges', '--user', '10001:10001',
        '--tmpfs', '/tmp:rw,noexec,nosuid,size=64m,mode=1777',
        '--mount', f'type=bind,source={drill},target=/drill',
        '-e', 'PLX_RECOVERY_DRILL=1', '-e', 'PLX_DB_PATH=/drill/restore.db',
        '-e', 'PLX_SECRET_FILE=/drill/django_key', 'plx-community:2.0-preview3',
        'python', 'manage.py', 'recovery_drill')
    assert web_shell("from django.contrib.sessions.models import Session; print(Session.objects.count())") == before
    print('Encrypted test-instance archive and offline recovery drill: OK; live CI sessions unchanged', flush=True)


def smoke():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise SystemExit('This disposable integration test is restricted to GitHub-hosted Actions.')
    work = Path(tempfile.mkdtemp(prefix='plx-ci-'))
    project = 'plx-ci-' + secrets.token_hex(5)
    data = work / 'instance'
    control = work / 'control'
    envfile = work / 'instance.env'
    override = work / 'compose.json'
    started = False

    def run(*args, capture=False, check=True):
        return subprocess.run(args, cwd=SERVER, check=check, text=True,
                              capture_output=capture, timeout=180)

    def dc(*args, **kwargs):
        return run('docker', 'compose', '--project-name', project, '--env-file',
                   str(envfile), '-f', str(SERVER / 'compose.yaml'),
                   '-f', str(override), *args, **kwargs)

    def web_shell(code):
        return dc('exec', '-T', 'web', 'python', 'manage.py', 'shell', '-c', code,
                  capture=True).stdout.strip().splitlines()[-1]

    def queue():
        return int(web_shell("from portal.catalog_models import SyncJob; print(SyncJob.objects.create(requested_by='CI').pk)"))

    def await_job(job):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            raw = web_shell(
                f"import json; from portal.catalog_models import SyncJob; j=SyncJob.objects.get(pk={job}); "
                "print(json.dumps([j.status,j.added,j.removed,j.message]))"
            )
            state, added, removed, message = json.loads(raw)
            if state == 'success':
                return added, removed
            if state not in ('queued', 'running'):
                raise AssertionError((state, message))
            time.sleep(2)
        raise TimeoutError('Fixture synchronization did not finish')

    try:
        # All paths and credentials below are freshly generated test-only values.
        work.chmod(0o755)
        data.mkdir(mode=0o755)
        control.mkdir(mode=0o755)
        (control / 'phase').write_text('initial')
        (control / 'phase').chmod(0o644)
        for directory in ('data', 'backups', 'secrets', 'plex-secret'):
            (data / directory).mkdir(mode=0o700)
        key = data / 'secrets/django_key'
        token = data / 'plex-secret/token'
        key.write_text(secrets.token_urlsafe(64) + '\n')
        token.write_text(TOKEN + '\n')
        key.chmod(0o400)
        token.chmod(0o400)
        run('sudo', '-n', 'chown', '-R', '10001:10001', str(data))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        envfile.write_text(
            f'PLX_DATA_ROOT={data}\nPLX_PORT={port}\nPLX_TIME_ZONE=UTC\n'
            'PLX_WEB_SETTINGS=plx.settings\nPLX_PUBLIC_HOST=\n'
            'PLX_PLEX_URL=http://plex-fixture:32400\nPLX_LIBRARY_FILMS=101,102\n'
            'PLX_LIBRARY_SERIES=\nPLX_LIBRARY_ANIME=\nPLX_LIBRARY_MANGA=\n'
        )
        override.write_text(json.dumps({'services': {
            'plex-fixture': {
                'image': 'plx-community:2.0-preview3',
                'command': ['python', '/ci-fixture.py', '--fixture'],
                'user': '10001:10001', 'read_only': True, 'cap_drop': ['ALL'],
                'security_opt': ['no-new-privileges:true'],
                'volumes': [str(Path(__file__).resolve()) + ':/ci-fixture.py:ro',
                            str(control) + ':/fixture-control:ro'],
                'healthcheck': {'test': ['CMD', 'python', '-c',
                    "import socket; socket.create_connection(('127.0.0.1',32400),3).close()"],
                    'interval': '2s', 'timeout': '5s', 'retries': 20}
            }
        }}))
        started = True
        dc('up', '-d', '--no-build', '--wait', '--wait-timeout', '90', 'plex-fixture')
        dc('run', '--rm', '--no-deps', '-T', 'sync', 'python', 'manage.py', 'discover_plex')
        dc('run', '--rm', '--no-deps', '-T', 'sync', 'python', 'manage.py', 'validate_plex_selection')
        dc('run', '--rm', '--no-deps', '-T', 'web', 'python', 'manage.py', 'migrate', '--noinput')
        dc('run', '--rm', '--no-deps', '-T', 'web', 'python', 'manage.py', 'shell', '-c',
           "from portal.automation_models import SyncSchedule; from portal.catalog_models import SyncJob; "
           "SyncSchedule.objects.update_or_create(pk=1, defaults={'enabled':False}); "
           "SyncJob.objects.create(requested_by='CI')")
        dc('up', '-d', '--no-build', '--wait', '--wait-timeout', '90')
        host_http(port, '/login/', 200)
        host_http(port, '/catalogue/', 302)
        host_http(port, '/api/v1/mobile/session/', 401)
        first = int(web_shell("from portal.catalog_models import SyncJob; print(SyncJob.objects.first().pk)"))
        assert await_job(first) == (8, 0)
        assert web_shell("from portal.catalog_models import CatalogItem; print(CatalogItem.objects.filter(active=True).count())") == '8'
        assert await_job(queue()) == (0, 0)
        (control / 'phase').write_text('changed')
        assert await_job(queue()) == (1, 1)
        assert web_shell("from portal.catalog_models import CatalogItem; print(CatalogItem.objects.filter(active=True).count())") == '8'
        print('Multi-library initial, unchanged and changed synchronization: OK', flush=True)
        # Inspect actual runtime mounts and namespace, not just YAML.
        web_id = dc('ps', '-q', 'web', capture=True).stdout.strip()
        backup_id = dc('ps', '-q', 'backup', capture=True).stdout.strip()
        web, backup = json.loads(run('docker', 'inspect', web_id, backup_id, capture=True).stdout)
        assert any(m['Destination'] == '/backups' and not m['RW'] for m in web['Mounts'])
        assert all(m['Destination'] != '/run/plx-plex/token' for m in web['Mounts'])
        assert backup['HostConfig']['NetworkMode'] == 'none'
        assert any(m['Destination'] == '/data' and not m['RW'] for m in backup['Mounts'])
        assert all(not m['Destination'].startswith('/run/plx') for m in backup['Mounts'])
        dc('stop', 'backup')
        dc('run', '--rm', '--no-deps', '-T', 'backup', 'python', 'scripts/daily_backup.py', 'once')
        dc('run', '--rm', '--no-deps', '-T', 'backup', 'python', 'scripts/daily_backup.py', 'verify')
        print('Disposable Compose integration and backup isolation: OK', flush=True)
        https_checks(run, dc, web_shell, work, envfile, port)
        recovery_checks(run, dc, web_shell, work, data, envfile)
    except Exception:
        if started:
            dc('ps', '-a', check=False)
            dc('logs', '--no-color', '--tail', '120', check=False)
        raise
    finally:
        if started:
            dc('down', '--volumes', '--remove-orphans', check=False)
        # Only the unique disposable CI directory created by this process.
        run('sudo', '-n', 'rm', '-rf', '--', str(work), check=False)


if __name__ == '__main__':
    if sys.argv[1:] == ['--fixture']:
        ThreadingHTTPServer(('0.0.0.0', 32400), Fixture).serve_forever()
    elif not sys.argv[1:]:
        smoke()
    else:
        raise SystemExit('Unexpected arguments')
