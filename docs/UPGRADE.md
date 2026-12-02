# Mise à jour et retour arrière / Upgrade and rollback

**Draft — isolated Community instance only. No supported production upgrade yet.**
Never run the fresh installer over an existing instance. Never copy a Personal Edition database or signing key into Community.

## Français — procédure de qualification

1. Identifier la version source, le commit cible, la configuration Compose et les images réellement utilisées. Vérifier que la procédure cible est compatible avec le schéma SQLite et les données de l'instance.
2. Sur un environnement de recette distinct, construire l'image cible et exécuter le preflight complet. Conserver l'image et le code de la version précédente. Ne pas remplacer un tag d'image partagé avec un service en fonctionnement.
3. Vérifier la dernière sauvegarde SQLite puis produire un nouvel export chiffré hors hôte selon [RECOVERY.md](RECOVERY.md). Tester le déchiffrement et la reprise avec l'image de la version source. Conserver séparément les secrets du proxy et la clé Android Community.
4. Répéter la migration sur une copie isolée sans accès au Plex réel, sans port public et sans secrets de production. Vérifier les migrations, comptes, TOTP, catalogue, demandes, sauvegardes, langue et clients mobiles.
5. Avant toute intervention réelle, définir une fenêtre de maintenance, arrêter tous les services susceptibles d'écrire dans SQLite et prendre une sauvegarde finale vérifiée. Valider le plan de retour arrière et l'identité des conteneurs et chemins Community.
6. Si la recette échoue, ne pas forcer la migration. Après une migration incompatible, revenir au couple **image précédente + base compatible sauvegardée** et non à l'image seule. Prévoir la réconciliation des modifications postérieures à la sauvegarde. Révoquer les sessions et générations mobiles restaurées ; revalider les droits, mots de passe et codes TOTP avant toute réouverture.
7. Documenter les résultats et le point de retour arrière. Ne pas réouvrir l'accès externe avant validation des contrôles HTTPS et authentification.

## English — qualification procedure

Record the current and target commits, images and Compose configuration. Build and test the target on a separate environment. Preserve the previous image and source. Verify SQLite backup and make a fresh encrypted off-host export; exercise the recovery drill with the original release image. Rehearse migrations on an offline isolated copy and test accounts, TOTP, catalogue, requests, backup, languages and mobile clients.

Before a real change, define maintenance and rollback criteria, stop every database writer and take a verified final snapshot. Do not use the fresh installer to upgrade. If a migrated database is incompatible, roll back the previous image **and its compatible database**, reconcile subsequent changes and invalidate restored sessions and mobile generations. Check rights, password state and TOTP before bringing the instance back online.

## Status / État

The preflight, fresh installer and isolated recovery drill are exercised in CI. An automated production upgrade and rollback, migration rehearsal between two released versions and full real-host disaster recovery remain open. This procedure is a qualification checklist, not an instruction to perform a live migration. Do not publish or use it as an approved production runbook yet.

## Automated historical schema rehearsal

The preflight now exercises a generated historical schema at portal migration 0006, seeds synthetic accounts, encrypted TOTP, catalogue and pending/cancelled requests, snapshots the database, migrates to the current schema and verifies password, TOTP, business data, seeded votes and avatars. A separate copy of the original snapshot is restored and checked against the old schema. The rehearsal runs without network or host volumes. It is not a two-release image compatibility test or a production upgrade script; CI runs #83/#84 passed.

FR : la recette utilise uniquement une base synthétique au schéma 0006, vérifie la migration et la conservation des données, puis restaure une copie distincte de la sauvegarde initiale. Aucun volume de production n'est monté. Le test entre deux images de versions effectivement distribuées reste à réaliser.
