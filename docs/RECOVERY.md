# Sauvegarde externe et test de reprise / External backup and recovery drill

**Preview 3 — test instance only.** Never use these commands against an existing Personal Edition deployment. The local SQLite backup service remains enabled. Manual and export snapshots are created by the Backup service, not the Web service. The Web mount is read-only; this is not immutable or off-host storage. The new bundle includes a fresh verified SQLite snapshot, instance configuration, Django key, Plex token and the current published APK (if present). The cache of Plex posters is regenerable; proxy credentials and the Android signing keystore are deliberately not included. Keep those separately in secure storage. Limit: 1 GiB SQLite database, 30 MiB APK.

## FR — Export chiffré

Sur l'hôte Linux Community, installer GnuPG et créer un dossier privé hors dépôt et hors `/srv`. Depuis le dossier `server`, en terminal interactif :

```sh
sudo install -d -m 700 /root/plx-recovery
sudo python3 scripts/recovery_bundle.py export /root/plx-recovery/plx-preview3.tar.gpg
sudo python3 scripts/recovery_bundle.py drill /root/plx-recovery/plx-preview3.tar.gpg
```

Choisir une phrase secrète forte dans le dialogue GPG. Ne pas la placer dans une commande, un fichier de configuration ou Git. Choisir un nouveau nom d'archive à chaque export. Aucun tar non chiffré n'est écrit lors de l'export ; une copie SQLite locale vérifiée est conservée dans le dossier des sauvegardes. Le test déchiffre dans un dossier temporaire privé, contrôle les noms, limites et empreintes des fichiers, puis démarre un conteneur **sans réseau**, uniquement avec une copie de la base et la clé Django. Il contrôle la version du schéma, SQLite et les secrets TOTP, puis révoque les sessions, les jetons et les révisions mobiles dans la copie. Le test efface également les anciens codes de récupération TOTP et associations en attente dans cette copie ; ils peuvent avoir déjà été utilisés après la date de sauvegarde. Il ne modifie pas la base réelle.

Copier ensuite le fichier `.gpg` vers un support externe sécurisé. Conserver séparément la phrase secrète, le ZIP des sources exactes, la clé de signature Android, la configuration et les accès au proxy. Le test ne valide pas les accès au proxy ni l'authentification Plex. **La restauration en production n'est pas automatisée dans cette préversion** : un changement de données, de mots de passe et de droits postérieur à la sauvegarde doit être réconcilié avant remise en service. Prévoir un renouvellement des codes TOTP de récupération et une reconstruction du cache mobile lors d'une restauration réelle.

## EN — Export and isolated drill

Install GnuPG on the dedicated Community Linux host. Run the above commands from `server/` using an interactive terminal. Choose a new archive filename each time and a strong passphrase in the GPG prompt. The archive is encrypted while being written; no plaintext tar is created. The drill uses a disposable, offline Docker container, verifies the database and TOTP secrets, and invalidates restored sessions, enrollment/recovery codes and mobile generation on the copy only. Keep the encrypted archive off-host, along with the exact source release and separate proxy credentials and Android signing key. Production restoration is intentionally not automated yet; review all account and permission changes made since the backup before putting a restored instance online.

## Additional restored-access safeguards / Protections supplémentaires

The isolated drill compares business-object counts before and after revocation (including requests, votes, notes, notifications, catalogue history, avatars and audit events). It invalidates restored pending synchronization jobs, mobile credentials and old recovery codes. Enrolled TOTP secrets remain intact, but the replay counter advances to at least the end of the current acceptance window. Wait for a fresh authenticator code (up to about one minute with synchronized clocks) after an actual future restoration; never roll the counter back to make an old code work. This does not reconcile password or permission changes since the snapshot. Production restoration remains unqualified.

FR : le test isolé vérifie aussi la conservation des volumes de demandes, votes, notes, notifications, historiques, avatars et journaux. Les anciens codes TOTP de la fenêtre courante sont refusés après la reprise ; attendre un nouveau code de l'authentificateur (environ une minute au maximum avec des horloges synchronisées). Les secrets TOTP sont conservés. Une restauration réelle impose toujours de réconcilier les droits et mots de passe modifiés depuis la sauvegarde.
