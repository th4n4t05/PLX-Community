# Security / Sécurité

PLX Community Edition is an experimental beta candidate. No production support or security certification is claimed. Do not expose a preview instance to the Internet without an isolated security review.

Report suspected vulnerabilities privately to the repository maintainer. Do not post passwords, session cookies, Plex tokens, backup contents or exploit details in public issues. Include the affected version, a minimal reproduction with synthetic data, and the expected security boundary.

Use HTTPS for remote access, a trusted reverse proxy, unique credentials and administrator TOTP. Keep secrets and signing keys outside Git. Keep independent encrypted backups. Never install a release signed with an unexpected Android certificate.

Projet indépendant, non affilié à Plex. Conception : Anthony Pastore.

## Android distribution boundary

The server validates manifest metadata and file presence/size; it does not certify APK signing identity. Android checks the downloaded bytes, installed package, version and signing certificate before requesting OS installation. Operators must verify the release APK with apksigner and the dedicated Community certificate before uploading it. Never reuse a personal signing key. A malformed manifest is not offered for download; this is not protection against a compromised host or malicious administrator.
