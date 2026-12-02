# PLX Community Edition — preview 2

Private development branch; not a production release.

- Server 2.0-preview2: Linux installer, instance dashboard and isolated daily SQLite backup worker with 30-day retention.
- Android 3.0-preview1: configurable HTTPS origin, independent application ID `org.plx.community`, one server per installation; sign out and clear application storage to change server.
- 30 origin/navigation checks and 9 inherited catalogue logic checks passed in JVM; synthetic SQLite pagination, local configuration, backup and avatar tests passed. A temporary SQLite backup and isolated restoration also succeeded.
- Full Django and Docker preflight, Android compilation, two-instance device tests, iOS device tests, full disaster recovery, translations, license and independent security review remain required.
- The complete source snapshot is prepared separately. This branch is still a partial import, not an installable distribution until the full snapshot has been imported and tested.

Created by Anthony Pastore. Independent project, not affiliated with Plex.
