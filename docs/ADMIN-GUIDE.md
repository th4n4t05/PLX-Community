# Administration / Administrator guide

Private Community Edition preview; use a dedicated test instance only. An administrator must complete TOTP. All shell examples assume the exact Community source checkout, its server directory and a trusted local terminal. Check the Compose project and data root before running any command; never use these on Personal Edition.

## Français

- **État de l'instance** : Administration → Configuration et état de l'instance. Vérifier les bibliothèques sélectionnées, le dernier import, la planification, l'état des sauvegardes et l'activation mobile. Le tableau de bord n'affiche pas les secrets.
- **Comptes** : créer un compte par utilisateur, réinitialiser son mot de passe si nécessaire, révoquer ses sessions ou désactiver son accès. Ne pas partager le compte administrateur. Les mots de passe et codes TOTP ne doivent jamais figurer dans les tickets ni les journaux.
- **Synchronisation** : contrôler le dernier import valide, les ajouts/retraits et les erreurs. Une anomalie d'identité Plex nécessite une décision explicite après vérification ; ne pas contourner les protections contre un retrait massif.
- **Demandes** : traiter les demandes, rapprocher les titres du catalogue, distinguer commentaires publics et privés. Le nettoyage des demandes terminées est définitif ; contrôler le récapitulatif avant confirmation.
- **Sauvegardes** : surveiller les sauvegardes quotidiennes, réaliser des exports chiffrés hors hôte et tester leur reprise isolée. Voir [RECOVERY.md](RECOVERY.md). Les opérations de restauration réelle et de mise à jour restent à qualifier.
- **Distribution Android** : conserver les versions de développement privées. Ne publier sur une instance que des APK vérifiés et signés avec une clé Community dédiée lorsque la recette de distribution aura été validée. Les clients vérifient le paquet et le certificat ; les versions debug ne constituent pas une chaîne de mises à jour stable.

### Récupération administrateur (instance de recette)

Les commandes suivantes exigent un accès de confiance à l'hôte et un administrateur actif. Remplacer `ADMIN_USERNAME` par son identifiant réel. La commande de mot de passe conserve le TOTP ; la préparation TOTP refuse normalement de remplacer un TOTP actif. Ne recourir à `--reset` que pour une récupération volontaire : il invalide l'ancien TOTP et ses codes de secours.

```sh
sudo docker compose --env-file .env exec web python manage.py reset_admin_password ADMIN_USERNAME --language fr
sudo docker compose --env-file .env exec web python manage.py prepare_admin_totp ADMIN_USERNAME --language fr
```

Ne pas exécuter systématiquement ces deux commandes ensemble. Choisir uniquement l'opération nécessaire. Ne pas coller le code d'association dans un chat. Vérifier ensuite l'accès, la révocation des anciennes sessions et les nouveaux codes de secours en privé.

## English

Use Administration → instance configuration and status to review selected libraries, last successful import, schedule, backups and mobile availability. Create individual accounts, reset passwords or revoke access only when necessary. Keep admin credentials and TOTP private. Review identity conflicts and preserve mass-removal safeguards. Manage request statuses and public/private comments; completed-request purge is permanent. Maintain independent encrypted off-host backups and test recovery on isolated copies. Never publish debug builds as stable signed updates.

For an active administrator, the trusted host commands shown above support `--language en`. Use password reset only when needed; TOTP is preserved. Prepare TOTP enrollment only when needed; an active TOTP is not replaced unless the explicit recovery flag `--reset` is used. That flag invalidates the existing TOTP and recovery codes. Verify the new login and keep enrollment/recovery material private.

See [HTTPS.md](HTTPS.md), [RECOVERY.md](RECOVERY.md), [UPGRADE.md](UPGRADE.md), and [RC-ACCEPTANCE.md](RC-ACCEPTANCE.md) before deployment. No real-host production acceptance is asserted.
