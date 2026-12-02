# PLX Community Android 3.0-preview2

Private development preview; not the personal APK. Application ID `org.plx.community`, version code 301. Android 8+, SDK 36, Gradle 8.13, JDK 17. Open this directory in Android Studio and build a debug APK for isolated testing. No signing key is supplied. For release, sign with a dedicated Community key; protect it offline.

At first launch enter the HTTPS origin of a Community instance (a valid DNS hostname, optional port, no path). Confirm it before login. A single origin is stored per installation. Changing server requires clearing application storage in Android settings; this wipes cookies, cache and preferences and stops scheduled work. Sign out while online before clearing. The personal edition is not overwritten. TLS verification remains Android default; never accept an invalid certificate. Do not enter credentials on an untrusted instance.

Native catalogue, deltas, cached images, requests, votes, avatars and notifications are inherited from Android 2.0.1. Login/TOTP and complex admin forms still use embedded Web views. Background alerts are periodic, not instant push. Updates are offered by the configured server and verified against the installed package and signing certificate; Android confirms installation. Native and embedded web screens support French and English. Physical-device language, accessibility and update acceptance are still open.

## Automated logic checks

`gradle :logic-tests:check` compiles and executes the pure Kotlin origin and catalogue tests with the same pinned Kotlin and Java toolchain. The CI job also builds the debug APK. Full Gradle execution and debug APK assembly passed in CI run #18 (internal CI record). Physical device acceptance remains open.

## Required acceptance tests
- Compile and install alongside personal edition; no data transfer between apps.
- Two different HTTPS test instances, with overlapping user IDs, first sync and delta. Sign out and clear storage before switching. Test invalid URL, TLS failure and external links.
- Standard and admin accounts (TOTP), authorization, revocation, offline expiry, catalogue, requests/votes, avatars, notifications, update rejection with wrong package/certificate. Test authentic signed update with higher version code.
- Confirm no personal infrastructure reference is displayed or contacted.

Creator: Anthony Pastore. Independent project, not affiliated with Plex. Original project code is licensed under [PolyForm Noncommercial 1.0.0](../LICENSE); third-party rights and signed distribution remain separate.

Offline cache acceptance now requires the same verified Django session, a successful synchronization within 24 hours, and a standard (non-admin) account at the last verification. Old caches without the new session fingerprint require online sync. Only a SHA-256 fingerprint is stored alongside cache metadata; the raw session is not copied into SQLite. A verified administrator profile never falls back to member offline access. Offline revocation cannot be immediate while disconnected, and device clock integrity and rooted-device resistance are not guaranteed. Physical acceptance remains required.

## Private unsigned release candidate

The candidate workflow also builds a non-debuggable, unsigned release APK, checks its package/version, verifies ZIP alignment and verifies that no valid signature is present. This APK is not installable until signed. CI does not contain a release signing key. Keep it private; do not sign with the Personal Edition key. On an offline trusted workstation verify the candidate SHA256SUMS first, then use the installed Android SDK build-tools to sign with a dedicated Community key (interactive password prompts only), for example:

```sh
apksigner sign --ks /secure/offline/community.jks --ks-key-alias plx-community --out PLX-Community-signed.apk PLX-Community-release-UNSIGNED.apk
apksigner verify --verbose --print-certs PLX-Community-signed.apk
```

The path and alias are examples, not credentials or existing keys. Independently compare the printed certificate fingerprint to the expected Community certificate, keep the key and encrypted backup offline, and re-check the signed APK's package and version. Do not distribute before release gates are satisfied. Device tests of signed updates remain required. CI validation of the new release build is pending.
