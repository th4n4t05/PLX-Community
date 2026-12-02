#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Isolated test image; no instance configuration or bind mounts.
docker build -t plx-community:2.0-preview3 .
image=$(docker image inspect plx-community:2.0-preview3 --format '{{.Id}}')
check() {
 docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m --cpus 1 --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 -e PLX_BUILD_STATIC=1 "$image" python manage.py "$@" --settings=plx.test_settings
}
check check
check makemigrations --check --dry-run
check test
# Use the image's pinned Pillow rather than installing another dependency on the host.
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m --cpus 1 --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 "$image" python scripts/test_avatar_local.py
# Historical schema rehearsal in its own temporary database; no host mounts.
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m --cpus 1 --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 "$image" python scripts/migration_rehearsal.py
sh scripts/audit-image.sh "$image"
