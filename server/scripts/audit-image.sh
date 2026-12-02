#!/bin/sh
# Audit exact image, no production volumes. Caller holds upgrade lock.
set -eu
image=${1:?Image ID required}
printf "%s\n" "$image" | grep -Eq '^sha256:[0-9a-f]{64}$'
docker run --rm --user 10001:10001 --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m --cpus 1 --tmpfs /tmp:rw,exec,nosuid,size=256m,mode=1777 -e HOME=/tmp --entrypoint /bin/sh "$image" -c 'python -m pip install --no-cache-dir --target /tmp/audit pip-audit==2.10.1 && PYTHONPATH=/tmp/audit python -m pip_audit --path /usr/local/lib/python3.12/site-packages'
