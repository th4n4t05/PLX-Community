# Recette de prépublication / Private release-candidate acceptance

Status: candidate preparation only. Runtime versions remain Server 2.0-preview3 / Android 3.0-preview2 (301). No RC tag, public release, licence grant or release signature is created by CI. The private candidate now includes a separate unsigned release build for controlled offline signing; new CI validation pending.

## Evidence and isolation
The private push workflow packages the exact tested Git commit only after history, server, installer and Android jobs succeed. Download the private candidate artifact containing the exact source archive and debug APK from the same run. Verify COMMIT.txt and SHA256SUMS for both files (on Linux run `sha256sum -c SHA256SUMS` after extracting the outer artifact). CI verifies the debug APK signature, package identity, version and debuggable flag before packaging. The per-run debug signing certificate may change, so do not assume two independently built debug APKs can update each other. The APK is debug-signed, not a distribution APK. Never install on a Personal Edition server. Use dedicated accounts, synthetic media and separate infrastructure. Do not copy real secrets into test reports.

## Checklist / grille de recette

Record date, tested commit, platform/version, test instance alias, result (pass/fail/not tested), and redacted evidence. All cases below remain manual until evidenced.

| ID | Test | Expected result |
|---|---|---|
| R01 | Clean Linux installation FR and EN with real dedicated Plex | TOTP enrollment and first catalogue succeed; no overwrite |
| R02 | Real TLS reverse proxy, external network | Valid certificate, secure cookies, no anonymous catalogue, no backend access |
| R03 | Standard, locked, disabled and admin accounts | Correct permission gates, MFA, revocation |
| R04 | Multi-library import and catalogue changes | Correct categories, deltas, no Plex writes, failed import preserves last catalogue |
| R05 | Requests, votes, private notes and notifications | Correct visibility, isolation and status changes |
| R06 | Keyboard, zoom, forced colors and screen reader FR/EN | Usable focus, headings, labels, no inaccessible key operation |
| R07 | Android two distinct HTTPS instances and accounts | Origin isolation; sign out and clear storage before switching |
| R08 | Android offline, expiry, server revocation, reconnect | Limited read-only cache, revoked sessions not revived |
| R09 | Android correct/incorrect package, cert and version | Only correct newer signed update accepted |
| R10 | Android requests, avatars, notifications, native/WebView FR/EN | Consistent state and language; no cross-account exposure |
| R11 | iPhone/iPad Safari install and sign-in/out FR/EN | Authenticated icon/manifest, online-only operation |
| R12 | Interactive GPG export and isolated drill | Backup decrypts, database and TOTP valid; sessions revoked on copy only |
| R13 | Upgrade rehearsal and rollback on disposable copies | Compatible image/database pair; no live data changes |
| R14 | Full offline recovery rehearsal, then external checks | Account/security reconciliation before reopening |
| R15 | Independent history/security, asset and licence review | Documented approval and no unresolved release blockers |

## Décision de sortie / release decision
Automated green checks are necessary, not sufficient. Record explicit approval for public visibility, licence, assets and signed distribution only after remaining release gates are satisfied. Use a dedicated Community signing key, never the personal key. Keep all test artifacts private. See [RELEASE-GATES.md](RELEASE-GATES.md), [INSTALLATION-ACCEPTANCE.md](INSTALLATION-ACCEPTANCE.md), [RECOVERY.md](RECOVERY.md) and [UPGRADE.md](UPGRADE.md).

## Candidate evidence

Run #77 (internal CI record), commit f00d71f280bbdd9737c50227087c16021c114f0a, completed all five jobs including combined source and debug APK packaging. The private candidate artifact is available for seven days. This is not a tagged release. No manual gate is closed by the packaging result.

Run #85 (internal CI record) passed all five jobs for commit 4f1110df36abea8c3528fbe15e574851413d6278, including 21 catalogue/cache JVM checks, 30 origin checks and APK v2 signature verification. The next candidate adds the unsigned non-debuggable release build. Do not mistake it for a signed distribution.

Run #87 (internal CI record), commit bb469b75789d64e1e94606e6cdf9c2f4b55daf54, passed all five jobs including unsigned release APK validation and packaging. This is a private baseline suitable for device testing. No signed release or publication is authorized by CI alone. Subsequent dependency evidence collection is preparation for manual redistribution review.

Project licensing decision: the creator approved PolyForm Noncommercial 1.0.0 for original PLX Community code and public source beta visibility. Third-party rights, signed distribution and physical acceptance remain separate.
