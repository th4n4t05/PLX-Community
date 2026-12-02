# Validation report — preview 3-r1

## Executed locally on the source snapshot

- 13 Python configuration tests (including multi-library selection and duplicate/limit rejection).
- 3 SQLite daily-backup tests (online copy, retention, actual worker and isolated restore).
- 11 archive/recovery tests (the original 9 plus mocked routing of manual snapshots to the Backup service and rejection of unexpected output).
- GnuPG AES-256 encryption/decryption round trip using disposable synthetic data, not a production backup or interactive host export.
- 4 HTTP audit tests with simulated responses (generic proxy, caching, cross-origin redirect, anonymous API leak).
- 5 avatar tests; synthetic SQL pagination of 1,544 titles across all five page sizes.
- 30 Kotlin JVM origin/navigation checks and 9 Kotlin JVM catalogue logic checks.
- Python AST parsing, shell syntax, XML/YAML parsing, images and EXIF, targeted personal-infrastructure and common secret marker/file-type checks.

- Preview 3-r1: verified Compose YAML isolation (read-only backup mount in Web, read-only database mount and no network or secrets in Backup, no backup mount in Sync). Re-ran 36 Python unit tests, 39 Kotlin JVM checks, and SQL pagination. The local avatar tests used Pillow 12.3.0; the new preflight step will use the image's pinned dependency. The two new Gradle JavaExec checks are wired into CI but the Gradle invocation itself has not been tested here.

## Historical local-environment limitations (before GitHub CI)

215 Django test methods found statically; actual discovery count and results must be confirmed. Docker, Django dependencies and the Android SDK are unavailable in this environment (attempt to obtain the pinned Django dependency was unsuccessful). No full Django suite, migration runtime check, dependency audit, Docker deployment, Android APK build, real HTTPS audit, two-instance device test, Apple device test, actual Community backup export/drill or complete disaster recovery has been performed. GitHub Actions has not run yet; the branch must receive the full source snapshot. Targeted textual/file checks are not a comprehensive secret/history scan or security audit. Production recovery remains deliberately unautomated. See release gates before distribution.

## GitHub-hosted CI — 1 December 2026

The private branch was imported at `236e6ed`; draft review #6 (internal CI record) contains the source tree. No merge or public release.

- Run #4 (internal CI record), commit `1cdeb8a`: both server and Android jobs passed. Django reported 215/215 tests and no missing migrations; 36 supplemental Python checks passed; the dependency audit reported no known vulnerabilities in the tested Python image. Android JVM tasks, SQL pagination and debug APK assembly passed. The unsigned-for-release debug artifact was kept private.
- Run #8 (internal CI record): Android and existing server preflight passed. The newly added synthetic Plex fixture failed at startup, before catalogue import; fixed in `9e26668`.
- Run #10 (internal CI record), commit `9e26668`: both jobs passed, including a real disposable Compose stack with a synthetic Plex API, two libraries in one category, initial/unchanged/changed catalogue synchronization, anonymous access checks, backup mount/network isolation and SQLite backup plus isolated restoration. No real Plex instance or personal data was contacted.
- Run #12 (internal CI record), commit `98d4c0d`: adds a real TLS connection with a disposable trusted certificate, proxy header boundary, Host and CSRF rejection, secure cookies, authenticated standard/admin sessions and TOTP, plus encrypted synthetic-instance archive and offline recovery drill. Superseded by the successful runs #16 and #18 below.

- Run #18 (internal CI record), commit `32c607e`: all three jobs succeeded. Logs confirm 215 Django tests, 36 complementary Python tests, no known vulnerabilities in the audited Python image, Android debug assembly, multi-library synchronization, TLS with a disposable trusted certificate, CSRF/Host rejection, secure cookies, TOTP administrator login, encrypted archive and offline restore (2 accounts, 1 decryptable TOTP, 9 catalogue objects, 2 sessions revoked on copy only), and actual interactive fresh installation on a disposable GitHub-hosted VM with synthetic Plex. Installer tests covered root-only configuration, secrets, administrator enrollment preparation, automatic catalogue and refusal of reinstall.

**Remaining gates:** real Plex compatibility; external public-trust certificate and real reverse proxy; edge throttling and backend-port reachability; interactive GPG export/drill and full offline disaster recovery; native-device Android/iOS acceptance; full FR/EN localization; independent security, Git history, asset and licence review; creator approval before distribution. A passing CI is not production certification. The workflow logs report deprecation warnings; maintenance is still required.

