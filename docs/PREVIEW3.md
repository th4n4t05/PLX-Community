# PLX Community Edition — preview 3

Private development; server 2.0-preview3, Android 3.0-preview2 (version code 301). Not for production distribution.

- Multiple Plex libraries per category: 1–40 distinct IDs total, comma-separated. Compatibility with old single-ID catalogue states is retained. The selected libraries and Plex server identity remain locked after first publication. Each selected library must contain content; unsafe/empty snapshots remain rejected.
- Direct dashboard scheduling controls, existing admin/TOTP and CSRF gates retained. Sensitive Plex and HTTPS configuration remains privileged terminal configuration; no Docker socket or root command execution exposed to the Web application.
- Encrypted external backup with fresh SQLite snapshot, keys and optional current APK; isolated recovery validation and session/mobile revocation on the copy. No automated production restore.
- Generic HTTPS proxy guide and independent anonymous route audit. No Cloudflare requirement.
- Android same-origin defense in WebView; offline cache remains limited to 24 hours after last verified session. The public Android build must be signed with a dedicated Community key; instant push and biometrics are not included.
- CI workflow starts on pushes to the development branch after the complete source import; no secret signing material in CI.

Read [VALIDATION.md](VALIDATION.md), [HTTPS.md](HTTPS.md), [RECOVERY.md](RECOVERY.md) and [RELEASE-GATES.md](RELEASE-GATES.md).

Created by Anthony Pastore. Independent project, not affiliated with Plex.
