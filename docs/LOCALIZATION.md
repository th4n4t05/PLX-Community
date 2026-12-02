# Localisation / Localization — FR / EN

Private development and acceptance plan. The web interface and Android native screens now have French/English resources; release acceptance remains open.

## Architecture

- French remains the default. English is optional, selected explicitly; no external translation service or telemetry.
- Django: use standard gettext and template i18n tags, with French source strings and English message catalogues. Translate presentation only, not URL names, database keys, API values, audit event identifiers, Plex IDs or user-entered titles.
- Translate dates, quantities and plural forms with locale-aware formatting. Keep time zone selection independent of language.
- Add a same-origin POST language selector protected by CSRF, with a fixed local redirect. Persist the choice without weakening authenticated access or cache rules. Check browser and PWA session behavior.
- Android: migrate visible strings to Android resources (French default, English alternative). Pass the chosen language consistently to WebView and API presentation; keep package ID, origin validation, cache schema, signing and security rules unchanged.
- Distinguish machine-readable error/status codes from display text. Where existing persisted messages are French, document fallback and plan a compatible transition, rather than rewriting historic records.
- Build message catalogues in CI and include them in the runtime image. Verify no untranslated keys, placeholder mismatch, HTML injection, unsafe redirects, or untranslated error pages.

## Work packages / Lots

| Lot | Scope | Validation |
|---|---|---|
| L1 | Login, navigation, account, language selector | FR default, EN opt-in, CSRF, session persistence |
| L2 | Home, catalogue, filters, item details, history | Labels, dates, plurals, empty states |
| L3 | Requests, votes, notifications | Status labels, errors, permissions unchanged |
| L4 | Administration, TOTP, recovery, contextual help | No secret disclosure, permission and enrollment regressions |
| L5 | Android native screens, notifications and WebView | FR/EN, origin isolation, offline and device acceptance |
| L6 | Installer, CLI diagnostics and operator docs | FR/EN instructions, stable exit codes |
| L7 | Final string inventory, accessibility and full regression | Both languages in CI and physical device review |

## Acceptance / Recette

Test each language with anonymous, standard, locked, password-change and TOTP administrator accounts. Check login, logout, error paths, catalogue pagination, requests and votes, management, backup status and mobile notifications. User content must remain unchanged. No translation may introduce HTML marked safe or change the authorization semantics. Test mixed-language devices and refresh/restart behavior. Test actual Android and iOS devices separately.

## Release boundary

Only ship the bilingual feature after code and translation review and green regression tests. No publication, licence selection, personal infrastructure access or release signing is authorized by this plan.

## Implementation checkpoint — 2026-12-01

- 873 non-header gettext messages, including one contextual translation; 173 Android string resources added for setup and native screens.
- The web language selector is explicit, CSRF-protected and limited to FR/EN. French remains the default. The native app uses Android locale resources and sends a display-language preference to API v2; internal codes and user content are preserved.
- Web coverage includes authentication, account, home, catalogue/history, requests/votes, administration, advanced management pages and all contextual help templates.
- Community preflight runs #30, #32, #34, #36, #38, #40 and #42 completed successfully, including server, installer and Android checks. Runs #44 and #46 cover the last contextual-help batches and were still executing when this checkpoint was written.
- Open: final string/placeholder review, remaining CLI and historical diagnostic messages, consistency of Android WebView and native locale, accessibility, actual Android/iOS device acceptance and the overall release gates. Existing user content is not translated. No personal installation, public release, signing or merge to main.

## Follow-up checkpoint — 2026-12-01

- Runs #49/#50: localized invalid-language and oversized-upload responses; both locales covered by server tests.
- Runs #51/#52: embedded Android WebView follows the native resource language through a dedicated presentation-only cookie; API v2 uses the same native language. Ordinary browser language selection remains independent. Physical-device behavior still needs acceptance.
- Runs #53/#54: actual fresh installer succeeds in both FR and EN on disposable CI infrastructure, including account creation, TOTP enrollment preparation, initial catalogue and reinstall refusal. English remains the installer default for compatibility; the portal default is French. Remaining standalone CLI and historical diagnostics are not claimed as fully translated.
- A persistent Android resource parity and format-token check is added to CI; the next run must confirm it. This is a structural check, not a linguistic or device accessibility review.

## Maintenance and catalogue checks

- Runs #55/#56: automated Android resource parity and format-token check passed.
- Runs #57/#58 exposed a gettext name collision and an incorrect assumption about seeded avatars. Both corrected; #59/#60 passed the full regression and bilingual installer checks. Avatar audit, session revocation and administrator password reset now accept an explicit FR/EN language without changing security behavior or audit records.
- Added a dependency-free structural check of the English gettext catalogue to Community CI. It checks unique contextual message keys, nonempty translations, fuzzy flags, English plural entries and named percent placeholders. The Docker build still compiles the catalogue with Django/gettext. Structural checks do not prove complete coverage of unmarked UI strings or linguistic quality. Next CI run pending.

## Accessibility and diagnostics checkpoint

- Runs #61/#62 passed the Django catalogue structure guard and full CI. Runs #63/#64 passed with 925 gettext messages, translated Plex diagnostics, historical notification display and localized discovery/selection commands.
- Initial accessibility improvements: keyboard skip-link focus target, visible focus inside clipped catalogue cards, forced-colors focus handling, language attributes for language choices, login error association, removal of forced login focus, labelled notifications pagination, native Android button roles/selected state, heading semantics and polite connection status announcements. These changes do not change access control. Automated web assertions and Android compile checks are pending. Manual keyboard/zoom, screen reader and device testing remain required; no accessibility compliance certification is claimed.
