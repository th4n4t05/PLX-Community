# Community preview 3 — configuration et limites

Server 2.0-preview3; Android 3.0-preview2. Created by Anthony Pastore.

- Configuration installateur : `server/install.py`, `.env.example`, `compose.yaml`.
- Dashboard : Administration → Configuration et état de l’instance. Les paramètres sensibles restent gérés en terminal ; aucun token affiché dans le navigateur. La fréquence et le lancement d’une synchronisation sont accessibles depuis le dashboard ; les comptes et les autres fonctions métier restent dans leurs écrans existants.
- Plusieurs bibliothèques distinctes par catégorie (40 au total au maximum) (films/anime : movie ; séries/manga : show). Ne pas modifier le serveur Plex ou les bibliothèques après import sans procédure de migration validée.
- Le worker de sauvegarde fonctionne sans réseau, sans clé Django ni token Plex, et monte la base en lecture seule. La restauration isolée n'est pas une procédure de reprise intégrale.
- Android : origine HTTPS fixe par installation, changement uniquement après effacement des données locales. L'identifiant de paquet est distinct de la version personnelle. Notifications périodiques, pas de push instantané ; login/TOTP et formulaires administratifs complexes utilisent les vues Web sécurisées.
- La PWA iOS est héritée du serveur précédent ; pas de recette sur appareil Apple.
- Installation vierge FR/EN sur VM jetable, tests Django, audit Python et compilation Android validés en CI. Restent à valider : Plex réel, recette multi-instance, restauration complète, tests linguistiques et d'accessibilité sur appareils, audit indépendant, droits des actifs et licence.

No production data, private signing keys, tokens, backups or personal infrastructure configuration belong in this repository. Keep the repository private until explicit approval.
