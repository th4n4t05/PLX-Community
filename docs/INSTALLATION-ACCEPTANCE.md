# Private installation acceptance / Recette d'installation privée

**Do not install this preview on a Personal Edition host.** Use a clean, disposable Linux VM and a synthetic or explicitly dedicated Plex test server. No existing catalogue, database, keys, or signing material.

## FR — Procédure de recette

1. Préparer une VM Linux dédiée (Docker Engine local, Compose v2, Python 3.11+, zoneinfo, GnuPG pour la récupération). Vérifier que le compte opérateur dispose de sudo. Le dépôt demeure privé.
2. Récupérer le commit exact de recette depuis la branche Community. Dans `server/`, lancer `sh scripts/preflight.sh`. Le script construit l'image, vérifie les migrations, exécute les tests Django et audite les dépendances.
3. Lancer `sudo python3 install.py --language fr` dans un terminal interactif. Choisir un nouveau répertoire `/srv/plx-community...`, un port loopback libre, le mode local et le fuseau. Saisir l'adresse de l'instance Plex de test et le jeton sans le transmettre. Sélectionner des bibliothèques de test existantes, séparées par des virgules par catégorie. Confirmer l'installation, définir le compte administrateur et conserver son code TOTP en privé.
4. Vérifier les conteneurs avec `sudo docker compose --env-file .env ps`. Depuis le même hôte, ouvrir le port local choisi. Depuis un autre poste, utiliser un tunnel SSH de confiance ou le proxy HTTPS validé ; ne jamais publier le port interne. Confirmer l'association TOTP, la connexion, la synchronisation initiale, les demandes/votes, les ajouts/retraits et l'état des sauvegardes.
5. Pour HTTPS, utiliser le mode `https` lors d'une nouvelle installation dédiée. Voir [HTTPS](HTTPS.md). Contrôler le certificat public, les redirections, les cookies, les accès anonymes et la non-exposition du backend depuis un réseau externe. Ne pas désactiver la validation des certificats.
6. Tester [l'export chiffré et la reprise](RECOVERY.md), puis les deux clients mobiles, exclusivement avec les données de test. Vérifier le refus d'une deuxième installation sur la même configuration.
7. Si une étape échoue, conserver les journaux expurgés et l'état de la VM ; ne pas effacer de répertoire ou forcer une réinstallation. N'utiliser des procédures de nettoyage que sur la VM de test, après identification des conteneurs et chemins Community.

## EN — Acceptance procedure

1. Prepare a dedicated fresh Linux VM (local Docker Engine, Compose v2, Python 3.11+, timezone data, GnuPG for recovery). Do not reuse a Personal Edition deployment.
2. Check out the exact approved Community commit. From `server/`, run `sh scripts/preflight.sh` and inspect the results.
3. Run `sudo python3 install.py --language en` interactively (English remains the installer default). Select a new dedicated data directory, available loopback port, local mode, time zone and the dedicated Plex test origin/token. Select the library IDs; use comma-separated IDs per category. Confirm, create the administrator and keep enrollment material private.
4. Check `sudo docker compose --env-file .env ps`. Access only via host loopback, trusted SSH forwarding, or validated HTTPS. Complete TOTP and verify catalogue sync, requests, votes, additions/removals and backup state.
5. For public-trust HTTPS acceptance, start a separate clean instance in HTTPS mode. Follow [HTTPS](HTTPS.md), verify certificates, redirects, cookies, anonymous protections and backend reachability from an external network.
6. Exercise [encrypted backup and recovery](RECOVERY.md) and Android/iOS device acceptance. Confirm a repeat installer invocation refuses an existing configuration.
7. On failure, retain redacted logs and inspect the dedicated test VM rather than deleting paths or forcing reinstall. Never use personal infrastructure for acceptance.

## Automated installer acceptance

The GitHub-hosted installer job drives the real interactive Linux installer from a disposable source copy in both French and English using a pseudo-terminal, a synthetic Plex fixture, a dedicated random data path and a loopback-only port. It checks generated configuration permissions, secret permissions, admin enrollment state, the initial automatic catalogue and refusal to overwrite the installed instance. This is not proof of compatibility with every Linux distribution, real Plex server, external proxy or physical mobile device. Both language paths passed CI, including runs #73/#74. Real-host and physical-device acceptance remain open.
