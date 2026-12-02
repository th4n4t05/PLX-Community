#!/usr/bin/env python3
"""Fresh, single-instance Linux installer. No changes to existing instances."""
import argparse
import getpass
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from portal.community_config import public_host, plex_url, timezone_name, selected_libraries

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.env'
PROJECT = 'plx-community'
LANGUAGE = 'en'
FR = {
    "Refusing symlink .env": "Lien symbolique .env refusé.",
    "Unsafe configuration value": "Valeur de configuration non autorisée.",
    "Run as root on a dedicated Linux test host.": "Exécuter en root sur un hôte Linux de test dédié.",
    "Existing configuration: fresh install refused.": "Configuration existante : nouvelle installation refusée.",
    "Existing Community containers: fresh install refused.": "Conteneurs Community existants : nouvelle installation refusée.",
    "New directory under /srv": "Nouveau répertoire sous /srv",
    "Choose a dedicated plx-community directory.": "Choisir un répertoire plx-community dédié.",
    "Existing data directory: fresh install refused.": "Répertoire de données existant : nouvelle installation refusée.",
    "Expected real /srv directory.": "Le répertoire /srv doit être un répertoire réel.",
    "Loopback port": "Port local (loopback)",
    "Invalid port": "Port non valide",
    "Mode local or https (existing trusted reverse proxy)": "Mode local ou https (proxy inverse de confiance existant)",
    "Invalid mode": "Mode non valide",
    "Public DNS hostname": "Nom DNS public",
    "Timezone": "Fuseau horaire",
    "Plex origin (http(s)://host:port)": "Origine Plex (http(s)://hôte:port)",
    "Plex token (not displayed): ": "Jeton Plex (non affiché) : ",
    "Invalid token format": "Format de jeton non valide",
    "Administrator username": "Identifiant administrateur",
    "Invalid username": "Identifiant non valide",
    "Creating new isolated data only:": "Création de nouvelles données isolées uniquement :",
    "Type INSTALL to confirm": "Saisir INSTALL pour confirmer",
    "Select library IDs separated by commas (e.g. 2,5); blank skips a category. Movie categories: films/anime; show categories: series/manga.": "Sélectionner les identifiants de bibliothèques séparés par des virgules (ex. 2,5) ; laisser vide pour ignorer une catégorie. Films : films/anime ; séries : series/manga.",
    " library IDs": " : identifiants de bibliothèques",
    "Enable authenticated Android API? yes/no": "Activer l’API Android authentifiée ? yes/no",
    "Local port:": "Port local :",
    "; complete TOTP enrollment privately. Daily local SQLite backups are enabled. Verify them and configure independent off-host backups before production use.": "; terminer l’association TOTP en privé. Les sauvegardes SQLite locales quotidiennes sont activées. Les vérifier et configurer des sauvegardes indépendantes hors hôte avant la mise en production.",
    "Universal Android preview sources are in the android directory. Do not publish a personal APK.": "Les sources Android de préversion universelle se trouvent dans le répertoire android. Ne pas publier un APK personnel.",
    "Installation interrupted. No automatic deletion; inspect the dedicated instance before resuming.": "Installation interrompue. Aucune suppression automatique ; examiner l’instance dédiée avant de reprendre."
}


def tr(message):
    return FR.get(message, message) if LANGUAGE == 'fr' else message


def run(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def compose(*args):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('PLX_', 'COMPOSE_'))}
    run('docker', 'compose', '--project-name', PROJECT, '--env-file', str(ENV), '-f', str(ROOT/'compose.yaml'), *args, env=env)


def ask(label, default=''):
    return input(label + (f' [{default}]' if default else '') + ': ').strip() or default


def secret_file(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(fd, 'w') as f:
        f.write(value + '\n')
    os.chown(path, 0, 10001)
    path.chmod(0o440)


def write_env(config, first=False):
    if ENV.is_symlink(): raise RuntimeError(tr('Refusing symlink .env'))
    temp = ENV if first else ROOT / '.env.new'
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        for k, v in config.items():
            if not re.fullmatch(r'[A-Za-z0-9_+.,/:\[\]-]*', v): raise ValueError(tr('Unsafe configuration value'))
            f.write(f'{k}={v}\n')
    if not first: os.replace(temp, ENV)


def main():
    global LANGUAGE
    parser = argparse.ArgumentParser(description='PLX Community installer / Installateur PLX Community')
    parser.add_argument('--language', choices=('fr', 'en'), default='en', help='Installer language / Langue de l’installation')
    LANGUAGE = parser.parse_args().language
    if os.geteuid() != 0: raise RuntimeError(tr('Run as root on a dedicated Linux test host.'))
    if ENV.exists() or ENV.is_symlink(): raise RuntimeError(tr('Existing configuration: fresh install refused.'))
    run('docker','compose','version')
    existing = run('docker','ps','-aq','--filter',f'label=com.docker.compose.project={PROJECT}',capture_output=True,text=True)
    if existing.stdout.strip(): raise RuntimeError(tr('Existing Community containers: fresh install refused.'))
    name = ask(tr('New directory under /srv'),'plx-community')
    if not re.fullmatch(r'plx-community(?:-[a-z0-9]+)*', name): raise ValueError(tr('Choose a dedicated plx-community directory.'))
    data = Path('/srv') / name
    if data.exists() or data.is_symlink(): raise RuntimeError(tr('Existing data directory: fresh install refused.'))
    if not Path('/srv').is_dir() or Path('/srv').is_symlink(): raise RuntimeError(tr('Expected real /srv directory.'))
    port = ask(tr('Loopback port'),'8766')
    if not port.isdecimal() or not 1024 <= int(port) <= 65535: raise ValueError(tr('Invalid port'))
    mode = ask(tr('Mode local or https (existing trusted reverse proxy)'),'local')
    if mode not in ('local','https'): raise ValueError(tr('Invalid mode'))
    host = public_host(ask(tr('Public DNS hostname'))) if mode == 'https' else ''
    zone = timezone_name(ask(tr('Timezone'),'UTC'))
    origin = plex_url(ask(tr('Plex origin (http(s)://host:port)')))
    token = getpass.getpass(tr('Plex token (not displayed): '))
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,256}',token): raise ValueError(tr('Invalid token format'))
    admin = ask(tr('Administrator username'),'admin')
    if not re.fullmatch(r'[A-Za-z0-9_.@+-]{1,150}', admin): raise ValueError(tr('Invalid username'))
    config = {'PLX_DATA_ROOT':str(data),'PLX_PORT':port,'PLX_TIME_ZONE':zone,'PLX_WEB_SETTINGS':'plx.public_settings' if host else 'plx.settings','PLX_PUBLIC_HOST':host,'PLX_PLEX_URL':origin}
    for key in ('FILMS','SERIES','ANIME','MANGA'): config['PLX_LIBRARY_'+key]=''
    print(tr('Creating new isolated data only:'), data)
    if ask(tr('Type INSTALL to confirm')) != 'INSTALL': return
    # Preflight before creating any persistent state.
    run('sh','scripts/preflight.sh')
    os.umask(0o077)
    data.mkdir(mode=0o750); os.chown(data,0,10001)
    for name in ('data','backups'):
        p=data/name; p.mkdir(mode=0o700); os.chown(p,10001,10001)
    for name in ('secrets','plex-secret'):
        p=data/name; p.mkdir(mode=0o750); os.chown(p,0,10001)
    secret_file(data/'secrets/django_key',secrets.token_urlsafe(64))
    secret_file(data/'plex-secret/token',token); del token
    write_env(config,first=True)
    compose('run','--rm','--no-deps','sync','python','manage.py','discover_plex','--language',LANGUAGE)
    print(tr('Select library IDs separated by commas (e.g. 2,5); blank skips a category. Movie categories: films/anime; show categories: series/manga.'))
    for key in ('FILMS','SERIES','ANIME','MANGA'): config['PLX_LIBRARY_'+key]=','.join(v.strip() for v in ask(key+tr(' library IDs')).split(','))
    selected_libraries(config)
    write_env(config)
    compose('run','--rm','--no-deps','sync','python','manage.py','validate_plex_selection','--language',LANGUAGE)
    compose('run','--rm','--no-deps','web','python','manage.py','migrate','--noinput')
    compose('run','--rm','--no-deps','web','python','manage.py','create_plx_user',admin,'--admin','--language',LANGUAGE)
    compose('run','--rm','--no-deps','web','python','manage.py','prepare_admin_totp',admin,'--language',LANGUAGE)
    if host and ask(tr('Enable authenticated Android API? yes/no'),'yes') == 'yes':
        compose('run','--rm','--no-deps','web','python','manage.py','mobile_pilot','enable')
    compose('up','-d','--no-build','--wait')
    print(tr('Local port:'),port,tr('; complete TOTP enrollment privately. Daily local SQLite backups are enabled. Verify them and configure independent off-host backups before production use.'))
    print(tr('Universal Android preview sources are in the android directory. Do not publish a personal APK.'))

if __name__ == '__main__':
    try: main()
    except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as exc:
        print(tr('Installation interrupted. No automatic deletion; inspect the dedicated instance before resuming.'),file=sys.stderr)
        print(type(exc).__name__,file=sys.stderr); sys.exit(1)
