# Changelog

## Private candidate preparation — 2026-12-01
- FR/EN portal, Android and installer; structural translation checks and first accessibility improvements.
- Targeted reachable Git history audit, malformed APK metadata rejection, mobile privacy/CSRF checks and blocked account session hardening.
- Audited Python version lock, maintenance and private acceptance guides; CI packaging of the tested source commit (no public release or signing).
- Runs #73/#74 passed before candidate packaging; packaging and real-host/device acceptance remain open.

## Community preview3-r1 — development hardening
- Web backup volume read-only; manual and recovery snapshots routed through the isolated Backup service.
- GitHub Actions also invokes the pure Kotlin origin/catalog checks using the pinned Gradle toolchain, and server preflight executes avatar checks in the built image.
- Two additional mocked recovery routing/error tests. Docker/Gradle execution and device acceptance remain pending.

## Community server 2.0-preview3 / Android 3.0-preview2
- Multiple Plex libraries per category, exact per-section parent validation and duplicate rejection.
- Direct dashboard scheduling controls, encrypted recovery bundle and isolated Django recovery drill.
- Generic HTTPS proxy documentation and anonymous route audit.
- Additional WebView origin defense and CI triggered on private development branch pushes.
- Still a development preview; no production/public release.

## Community server 2.0-preview2 / Android 3.0-preview1
- Daily isolated SQLite backup worker, retention and restore drill.
- Android first-run HTTPS origin configuration, exact origin validation and independent package identity.
- Bilingual introductory documentation and candidate CI workflow.
- Not production-ready: deployment, full backup recovery and device acceptance tests pending.

## Community server 2.0-preview1
- Instance-independent installer, library discovery and selection, protected status dashboard.
