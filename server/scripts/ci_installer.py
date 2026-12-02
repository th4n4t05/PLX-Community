#!/usr/bin/env python3
"""Exercise the actual interactive fresh installer on an isolated GitHub-hosted VM."""
import errno
import ipaddress
import json
import os
from pathlib import Path
import pty
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

from ci_smoke import Fixture, TOKEN, SERVER


def main(language='en'):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise SystemExit('Installer acceptance requires a disposable GitHub-hosted runner.')
    if os.environ.get('DOCKER_HOST') or os.environ.get('DOCKER_CONTEXT'):
        raise SystemExit('Explicit Docker endpoint overrides are forbidden in installer acceptance.')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PLX_', 'COMPOSE_'))}
    local = subprocess.check_output(['docker','context','inspect','--format','{{.Endpoints.docker.Host}}'],
                                    env=env, text=True).strip()
    if local not in ('unix:///var/run/docker.sock', 'unix:///run/docker.sock'):
        raise SystemExit('Non-local Docker daemon refused.')
    for args in (['docker','ps','-aq','--filter','label=com.docker.compose.project=plx-community'],
                 ['docker','network','ls','-q','--filter','label=com.docker.compose.project=plx-community'],
                 ['docker','volume','ls','-q','--filter','label=com.docker.compose.project=plx-community']):
        if subprocess.check_output(args, env=env, text=True).strip():
            raise SystemExit('Unexpected existing Community Docker project.')
    net = json.loads(subprocess.check_output(['docker','network','inspect','bridge'],env=env,text=True))[0]
    gateways = [ipaddress.ip_address(row['Gateway']) for row in net['IPAM']['Config'] if row.get('Gateway')]
    gateway = next(str(ip) for ip in gateways if ip.version == 4 and ip.is_private)
    work = Path(tempfile.mkdtemp(prefix='plx-installer-ci-'))
    source = work / 'server'
    name = 'plx-community-ci-' + secrets.token_hex(5)
    data = Path('/srv') / name
    password = secrets.token_urlsafe(24) + '!aA1'
    if data.exists() or data.is_symlink():
        raise SystemExit('Unexpected existing acceptance directory.')
    fixture = None
    thread = None
    pid = None
    fd = None
    reaped = False
    transcript = bytearray()
    pending = bytearray()
    phase = 'setup'

    def run(*args, check=True, timeout=180):
        return subprocess.run(args,cwd=source,env=env,text=True,capture_output=True,check=check,timeout=timeout)

    def dc(*args, check=True):
        return run('sudo','-n','docker','compose','--project-name','plx-community',
                   '--env-file',str(source/'.env'),'-f',str(source/'compose.yaml'),*args,check=check)

    def read_more(deadline):
        while time.monotonic() < deadline:
            ready, _, _ = select.select([fd], [], [], min(1, max(0,deadline-time.monotonic())))
            if not ready:
                continue
            try:
                chunk = os.read(fd, 16384)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    return False
                raise
            if not chunk:
                return False
            transcript.extend(chunk)
            pending.extend(chunk)
            return True
        raise TimeoutError('Installer prompt timeout: ' + phase)

    def expect(prompt, response=None, timeout=30):
        nonlocal phase
        phase = prompt.decode('utf-8')
        deadline = time.monotonic() + timeout
        while prompt not in pending:
            if not read_more(deadline):
                raise RuntimeError('Installer exited before prompt: ' + phase)
        del pending[:pending.index(prompt)+len(prompt)]
        if response is not None:
            os.write(fd, (response+'\n').encode())

    def shell(code):
        return dc('exec','-T','web','python','manage.py','shell','-c',code).stdout.strip().splitlines()[-1]

    try:
        # The checked-out source is not modified: the installer gets a fresh copy.
        shutil.copytree(SERVER, source, ignore=shutil.ignore_patterns('.env','__pycache__','.env.new'))
        phase_file = work/'phase'
        phase_file.write_text('initial')
        fixture = ThreadingHTTPServer((gateway,0),Fixture)
        fixture.phase_path = phase_file
        thread = threading.Thread(target=fixture.serve_forever,daemon=True)
        thread.start()
        origin = f'http://{gateway}:{fixture.server_port}'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(source)
            os.execvpe('sudo',['sudo','-n','python3','install.py','--language',language],env)
        expect(("Nouveau répertoire sous /srv" if language == 'fr' else "New directory under /srv").encode('utf-8'), name)
        expect(("Port local (loopback)" if language == 'fr' else "Loopback port").encode('utf-8'), str(port))
        expect(("Mode local ou https" if language == 'fr' else "Mode local or https").encode('utf-8'), 'local')
        expect(("Fuseau horaire" if language == 'fr' else "Timezone").encode('utf-8'),'UTC')
        expect(("Origine Plex" if language == 'fr' else "Plex origin").encode('utf-8'),origin)
        expect(("Jeton Plex (non affiché)" if language == 'fr' else "Plex token (not displayed)").encode('utf-8'),TOKEN)
        expect(("Identifiant administrateur" if language == 'fr' else "Administrator username").encode('utf-8'),'ci-installer-admin')
        expect(("Saisir INSTALL pour confirmer" if language == 'fr' else "Type INSTALL to confirm").encode('utf-8'),'INSTALL')
        # Actual installer executes its own full preflight before persistent state.
        expect(("FILMS : identifiants de bibliothèques" if language == 'fr' else "FILMS library IDs").encode('utf-8'),'101,102',timeout=300)
        expect(("SERIES : identifiants de bibliothèques" if language == 'fr' else "SERIES library IDs").encode('utf-8'),'')
        expect(("ANIME : identifiants de bibliothèques" if language == 'fr' else "ANIME library IDs").encode('utf-8'),'')
        expect(("MANGA : identifiants de bibliothèques" if language == 'fr' else "MANGA library IDs").encode('utf-8'),'')
        expect(("Mot de passe (" if language == 'fr' else "Password (").encode('utf-8'),password,timeout=120)
        expect(("Confirmer le mot de passe" if language == 'fr' else "Confirm password").encode('utf-8'),password)
        expect(("Port local :" if language == 'fr' else "Local port:").encode('utf-8'),timeout=180)
        deadline = time.monotonic()+30
        while read_more(deadline):
            pass
        _, status = os.waitpid(pid,0)
        reaped = True
        if os.waitstatus_to_exitcode(status) != 0:
            raise RuntimeError('Installer returned nonzero after final output.')
        # Verify the generated configuration and secret permissions without
        # printing their contents or the administrator enrollment code.
        assert run('sudo','-n','stat','-c','%a:%u:%g',str(source/'.env')).stdout.strip() == '600:0:0'
        for secret in (data/'secrets/django_key',data/'plex-secret/token'):
            assert run('sudo','-n','stat','-c','%a:%u:%g',str(secret)).stdout.strip() == '440:0:10001'
        account = json.loads(shell(
            "import json; from portal.models import AccountSecurity; from portal.otp import secret_bytes; "
            "s=AccountSecurity.objects.get(user__username='ci-installer-admin'); "
            "print(json.dumps([s.user.is_superuser,s.user.is_active,s.otp_enabled,bool(s.enrollment_hash),len(secret_bytes(s))]))"))
        assert account == [True,True,False,True,20]
        deadline = time.monotonic()+90
        while time.monotonic() < deadline:
            count = int(shell("from portal.catalog_models import CatalogItem; print(CatalogItem.objects.filter(active=True).count())"))
            if count == 8:
                break
            time.sleep(2)
        else:
            raise AssertionError('Fresh automatic synchronization did not publish eight fixture titles.')
        web_id = dc('ps','-q','web').stdout.strip()
        ports = json.loads(run('docker','inspect',web_id).stdout)[0]['NetworkSettings']['Ports']
        assert ports['8000/tcp'] == [{'HostIp':'127.0.0.1','HostPort':str(port)}]
        before = run('sudo','-n','sha256sum',str(source/'.env')).stdout
        retry = run('sudo','-n','python3','install.py',check=False,timeout=30)
        assert retry.returncode != 0
        assert run('sudo','-n','sha256sum',str(source/'.env')).stdout == before
        assert dc('ps','-q','web').stdout.strip() == web_id
        print('Actual interactive installer: fresh setup, root-only config, secrets, admin enrollment, automatic catalogue and refusal of reinstall: OK',flush=True)
    except Exception:
        # Synthetic credentials are not useful diagnostics. Redact even if a
        # terminal accidentally echoed them, plus any long enrollment-like token.
        tail = transcript[-16000:].decode('utf-8','replace')
        tail = tail.replace(password,'[redacted]').replace(TOKEN,'[redacted]')
        tail = re.sub(r'[A-Za-z0-9_-]{24,}','[redacted-long-value]',tail)
        print('Installer transcript tail (synthetic values redacted):\n'+tail,flush=True)
        if (source/'.env').exists():
            print(dc('ps','-a',check=False).stdout,flush=True)
        raise
    finally:
        if pid and not reaped:
            try: os.killpg(pid,signal.SIGTERM)
            except ProcessLookupError: pass
            try: os.waitpid(pid,0)
            except ChildProcessError: pass
        if fd is not None:
            os.close(fd)
        if (source/'.env').exists():
            dc('down','--volumes','--remove-orphans',check=False)
        if fixture is not None:
            fixture.shutdown()
            fixture.server_close()
        if thread:
            thread.join(timeout=5)
        # Exact unique directories on this GitHub-hosted runner only.
        subprocess.run(['sudo','-n','rm','-rf','--',str(data),str(work)],env=env,check=False,timeout=30)


if __name__ == '__main__':
    main('en')
    main('fr')
