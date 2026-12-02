# PLX Community Edition

**Public beta candidate 1.0.0-beta.1 — Server 2.0-preview3 / Android 3.0-preview2. Experimental; not recommended for production.**

Independent self-hosted catalogue and community request manager for Plex. No streaming or automatic acquisition. Created by Anthony Pastore. Not affiliated with Plex.

## Français — démarrage rapide

Utiliser une VM Linux vierge dédiée (Docker Engine, Compose v2, Python 3.11+ avec zoneinfo). Ne pas installer sur une instance PLX existante. Le déploiement utilise un projet Docker distinct, une base vierge et le port loopback 8766. La sélection des bibliothèques et les secrets sont configurés sur la machine, pas dans Git.

```sh
cd server
sh scripts/preflight.sh
sudo python3 install.py --language fr
```

Le programme vérifie Docker, demande le domaine, l'adresse de Plex et le jeton sans affichage, liste les bibliothèques disponibles et demande leur ID. Il initialise SQLite, crée le compte administrateur et prépare son TOTP. Ne jamais partager le code d'association. L'installateur refuse les instances existantes. Si une installation échoue après création de données, inspecter l'instance de test au lieu de supprimer ses fichiers.

Mode HTTPS : configurer un reverse proxy de confiance sur l'hôte (vers `127.0.0.1:8766`), conserver Host, écraser l'en-tête X-Forwarded-Proto par https uniquement après terminaison TLS. Ne pas exposer le port interne sur Internet. Cloudflare facultatif. En mode local, accès depuis l'hôte ou tunnel SSH ; l'application Android exige un certificat HTTPS valide. Une ou plusieurs bibliothèques par catégorie (40 au total au maximum), au moins une sélection requise. Les bibliothèques sélectionnées doivent contenir des médias. L'API mobile est proposée à l'installation HTTPS.

### Sauvegardes

Une tâche dédiée, sans réseau ni secrets, produit une sauvegarde SQLite quotidienne vérifiée dans `backups/daily`, avec rétention de 30 jours. Les sauvegardes manuelles sont conservées séparément. Le service Backup est seul autorisé à écrire dans le volume des sauvegardes ; le service Web ne peut que lire leur état et les fichiers accessibles en lecture seule. Cela ne remplace pas un export chiffré hors hôte. Vérifier depuis le dossier serveur :

```sh
docker compose exec -T backup python scripts/daily_backup.py once
docker compose exec -T backup python scripts/daily_backup.py verify
```

La seconde commande restaure une copie temporaire isolée et vérifie SQLite et ses clés étrangères. Elle ne modifie pas la base réelle. Pour une reprise complète il faut aussi sauvegarder séparément et de manière chiffrée la configuration `.env`, la clé Django, le jeton Plex, les APK publiés éventuels et les accès au proxy ; les affiches sont régénérables. Aucun secret sur GitHub. La restauration en production et la rotation des sessions/révisions après restauration restent à finaliser et valider.

Pour une sauvegarde manuelle : `sh scripts/backup.sh`. Pour un export complet, suivre le guide de récupération.

### Android et iOS

Ouvrir `android/` dans Android Studio (Gradle 8.13, JDK 17, SDK 36). L'application Community utilise un identifiant distinct. Au premier lancement choisir l'origine HTTPS et confirmer le domaine. Pour changer de serveur, se déconnecter en ligne puis effacer les données locales de l'application Community dans Android. Tester sur une instance isolée avant de signer un APK. Le site conserve la web app iOS (installation manuelle via Safari, recette sur appareil Apple en attente).

Voir [configuration](docs/COMMUNITY-PREVIEW.md), [contrôles](docs/VALIDATION.md), [publication HTTPS](docs/HTTPS.md), [export chiffré et test de reprise](docs/RECOVERY.md) et [Android](android/README.md). Voir aussi les [conditions de publication](docs/RELEASE-GATES.md).

## English — quick start

Use a fresh dedicated Linux VM with Docker Engine, Compose v2 and Python 3.11+. Run `sh scripts/preflight.sh` from `server/`, then `sudo python3 install.py --language en` only after a successful preflight. Configure a trusted HTTPS reverse proxy for Android, with the backend bound to loopback. The installer generates secrets locally and discovers Plex libraries. Keep the token and administrator enrollment code private. The backup sidecar uses SQLite online backup and retains daily copies for 30 days. The Web service mounts the backup volume read-only; only the Backup service can write there. An encrypted off-host copy remains necessary. It does not back up the runtime secrets or proxy credentials. The Android preview asks for an HTTPS instance and uses a separate package ID. Sign out and clear its app storage before changing servers. The web portal and Android app support French and English; final linguistic, accessibility and device acceptance remains open. The disposable Linux installer, synthetic Plex integration, local TLS and encrypted offline recovery drill, and Android debug compilation passed in GitHub CI run #18. Real Plex and external HTTPS acceptance, interactive recovery, physical device testing, translations, and security/asset review remain release gates. Public availability is not a production-readiness guarantee. Real Plex, physical-device and independent security acceptance remain open. No signed distribution APK is available yet.

## Maintenance / Maintenance

- [Dépendances et limites de l'audit / Dependencies and audit limits](docs/DEPENDENCIES.md)
- [Qualification des mises à jour et retours arrière / Upgrade and rollback qualification](docs/UPGRADE.md)

- [Guide utilisateur FR/EN / User guide](docs/USER-GUIDE.md)
- [Recette de prépublication / Private candidate acceptance](docs/RC-ACCEPTANCE.md)

- [Inventaire des actifs et droits / Asset review](docs/ASSET-REVIEW.md)

- [Guide administrateur FR/EN / Administrator guide](docs/ADMIN-GUIDE.md)

## Licence / License

**PolyForm Noncommercial 1.0.0** — SPDX: `PolyForm-Noncommercial-1.0.0`.

### Français

PLX Community Edition est un projet communautaire indépendant, non affilié à Plex. Les marques et ressources appartenant à des tiers restent la propriété de leurs titulaires respectifs et sont soumises à leurs propres conditions d'utilisation.

Le code source original de PLX Community Edition est mis à disposition sous la licence PolyForm Noncommercial 1.0.0. Chacun peut l'utiliser, le modifier, l'améliorer et le redistribuer à des fins non commerciales, conformément aux conditions de la licence. Les contributions de la communauté sont les bienvenues.

Toute exploitation commerciale non prévue par la licence nécessite une autorisation distincte des titulaires des droits concernés. Le [texte officiel de la licence](LICENSE) ou son URL ainsi que les mentions obligatoires du fichier [NOTICE](NOTICE) doivent accompagner les copies redistribuées.

### English

PLX Community Edition is an independent community project, not affiliated with Plex. Third-party trademarks and resources remain the property of their respective owners and are subject to their own terms of use.

The original PLX Community Edition source code is made available under the PolyForm Noncommercial 1.0.0 License. Anyone may use, modify, improve and redistribute it for noncommercial purposes, in accordance with the licence terms. Community contributions are welcome.

Commercial exploitation not permitted by the licence requires separate permission from the relevant rights holders. Redistributed copies must include the [official licence terms](LICENSE) or their URL and the required notices in [NOTICE](NOTICE).
