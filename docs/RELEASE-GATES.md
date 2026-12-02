# Release gates / Conditions de publication

This is a private development checklist, not evidence that the software is production-ready. Creator approved public source beta and PolyForm Noncommercial 1.0.0 for original code; outstanding third-party rights and release acceptance remain open.

- [x] Independent source snapshot: domain, Plex origin, selected libraries and data root configurable; no known personal infrastructure references in the tested snapshot.
- [x] Source-level configuration, backup, archive, HTTP audit, Android JVM, SQL pagination and asset checks locally performed. See validation report for exact scope.
- [x] Import the complete source tree into the private development branch; remote confirmed private. Targeted full reachable-history guard passed runs #67/#68 (49 commits, 479 content objects, zero targeted findings); independent review and any other refs remain open.
- [x] CI: full Django suite, migration check, Docker build, dependency audit and Android debug build green (run #18).
- [x] Disposable GitHub-hosted Linux VM: actual interactive fresh installer, arbitrary fixture libraries, TOTP enrollment preparation, automatic import and refusal of reinstall (run #18); separate integration verifies initial/unchanged/changed catalogue and TOTP login.
- [ ] Acceptance with a real Plex server and administrator enrollment on a dedicated test instance.
- [x] Local TLS integration with disposable trusted certificate, Host/CSRF checks, secure cookies and TOTP login (run #18).
- [ ] HTTPS mode on a real public-trust certificate and supported reverse proxy: external anonymous audit, backend port reachability, edge rate limiting, authenticated regression.
- [x] Synthetic-instance encrypted archive and offline recovery drill: TOTP decryption and session revocation on copy only (run #18).
- [ ] Interactive GPG export/drill on dedicated host, avatars, APK publication, mobile cache/revocation acceptance and full offline disaster recovery procedure.
- [ ] Android: two distinct test instances, isolation after reset, login/TOTP, deltas, offline expiry, revocation, avatar and requests, update acceptance and rejection with incorrect signature/package. Dedicated Community release signing key remains offline.
- [ ] iPhone/iPad real-device installation and session handling; authenticated icon/manifest behavior.
- [ ] Complete French and English interface localization, docs and troubleshooting. Web/native translations implemented; bilingual installer and Android/WebView locale alignment passed CI (#51–54). Remaining diagnostic strings, linguistic/accessibility review and physical-device acceptance are open.
- [x] Creator approved PolyForm Noncommercial 1.0.0 for original project code.
- [ ] Review Plex terms and marks, logo and avatar asset rights and dependency licensing.
- [ ] Run independent secret/history scan, vulnerability review and security assessment. Decide supported platform matrix and recovery/upgrade procedure.
- [x] Creator approves public source beta visibility.
- [ ] Signed APK, image redistribution rights and tagged release approval remain separate.

Never upload a personal database, configuration, tokens, private keys or backups. The public source can carry the creator credit only; runtime instance details are not part of it.

## Security regression checkpoint

Runs #69/#70 passed malformed Android release-manifest rejection. Added explicit fail-closed handling for blocked account state even if the session generation is unchanged, and regression coverage for all native write-route CSRF checks, account-bound review tokens, read-all notification isolation and disabled mobile mutations. iOS authenticated manifest follows explicit locale. Runs #71/#72 passed (236 Django tests, no missing migrations; pip-audit reported no known vulnerabilities in the tested Python image). Physical-device and real-host validation remain open.

Python direct/transitive versions resolved in #72 are now recorded in a lock file and enforced by Docker installation; runs #73/#74 passed. See [dependencies](DEPENDENCIES.md) for limits and [upgrade qualification](UPGRADE.md) for the draft, non-production procedure.

Private candidate source packaging is now wired to run after all four preflight jobs pass on Community branch pushes. No release or tag is created. See [RC acceptance](RC-ACCEPTANCE.md) for the manual test matrix. Initial source packaging passed #75 (all five jobs green; private ZIP and debug APK artifacts confirmed). Combined candidate source/APK packaging, APK signature and identity checks are now wired into CI; runs #77/#78 passed, and the combined source/debug APK artifact was verified in the run #77 artifact listing.

Asset inventory: [ASSET-REVIEW.md](ASSET-REVIEW.md). Provenance and redistribution rights remain unverified, and the project licence has been selected separately (see LICENSE).

The external anonymous audit was expanded to 38 Web and 12 API GET routes, with stricter cache and HSTS checks. Runs #79/#80 passed. Actual external HTTPS and authenticated acceptance are still open. See [administrator guide](ADMIN-GUIDE.md).

Recovery hardening: expanded preserved business-object counts, advanced restored TOTP replay counters past the current acceptance window, rejected a symlink drill marker, and added pending-job and mobile-token revocation tests. Runs #81/#82 passed; no live restore performed.

Historical migration rehearsal added to preflight: synthetic schema 0006 to current, then a separate old-schema snapshot rollback. Runs #83/#84 passed (238 Django tests, historical migration and separate snapshot rollback, no known Python vulnerabilities reported). Actual two-release and real-host upgrade/recovery acceptance remain open.

Android offline lease now requires the fingerprint of the previously verified Django session cookie; old unbound caches require an online synchronization. A verified admin profile cannot fall back to a previously allowed member cache after sync failure. JVM lease tests and Android debug build passed #85/#86 (21 catalogue/cache and 30 origin/navigation checks). Real-device revocation, session switching, clock changes and expiry remain manual gates.

Private unsigned Android release compilation and APK identity, non-debuggable and alignment checks added to CI. No release signing key is supplied or generated; signature and physical-device acceptance remain open. Runs #87/#88 passed, including unsigned release build identity, non-debuggable and alignment checks.

Dependency review evidence collection added for Python installed licence metadata, OS package versions and Android release runtime dependency tree. New CI pending. Actual licence terms, notices and asset rights remain open; the approved project licence does not grant rights to third-party material.
