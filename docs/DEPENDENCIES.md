# Dépendances / Dependencies

## Français

`server/requirements.txt` déclare les contraintes directes ; `server/requirements.lock` fixe les versions Python directes et transitives observées dans le build validé par GitHub Actions #72 (236 tests Django, aucune migration manquante, aucune vulnérabilité connue signalée par pip-audit à cette date). Le Dockerfile installe les deux fichiers ensemble afin de refuser des contraintes incompatibles.

Avant une mise à jour : examiner les notes de version et alertes de sécurité, mettre à jour le verrou dans une branche de travail, reconstruire une image neuve, exécuter l'intégralité des contrôles CI et réaliser la recette sur une instance isolée. Ne jamais modifier les dépendances directement dans un conteneur en production.

Limites : le verrou fixe les versions, pas les empreintes des distributions. L'image de base Docker et les paquets système ne sont pas figés par digest. L'audit pip-audit porte sur Python, pas sur l'ensemble du système, les actions GitHub, le JDK ou les dépendances Gradle. Un résultat sans alerte ne garantit pas l'absence de vulnérabilité.

## English

`server/requirements.txt` declares direct constraints and `server/requirements.lock` pins the direct and transitive Python versions resolved in the successful CI run #72. The Dockerfile installs both together so incompatible constraints fail. Review release notes and advisories, update the lock on a working branch, rebuild and run all CI and isolated acceptance tests. Do not patch dependencies inside production containers.

The lock pins versions, not distribution hashes; the base image and OS packages are not digest-locked. The existing pip-audit checks Python packages only, not the complete OS, GitHub actions, JDK or Gradle dependencies. No reported vulnerability is not a guarantee of security.

Source evidence: CI run #72 (internal CI record).

## Redistribution review evidence / Justificatifs de redistribution

CI now exports installed Python package names, versions, declared licence expressions/classifiers and candidate licence file paths from the tested image, along with installed OS package versions and the image ID. Android exports the resolved release runtime dependency tree. No additional scanner dependencies or runtime volumes are used. These reports are private and retained for seven days. They are an inventory, not a complete SBOM or a determination of licensing obligations; inspect actual licence texts, native libraries bundled in wheels, OS packages, Gradle/build tools, trademarks, assets and required notices before distribution. New CI validation pending.
