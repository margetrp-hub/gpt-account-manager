#!/usr/bin/env bash
set -euo pipefail

image="${1:?Pass the built container image}"
name="gam-ci-${GITHUB_RUN_ID:-local}-${RANDOM}"
cleanup() {
  result=$?
  if [ "$result" -ne 0 ]; then docker logs "$name" >&2 || true; fi
  docker rm -f "$name" >/dev/null 2>&1 || true
  exit "$result"
}
trap cleanup EXIT

docker run -d --name "$name" -p 127.0.0.1::8765 "$image" >/dev/null
resolve_base() {
  port="$(docker inspect "$name" --format '{{(index (index .NetworkSettings.Ports "8765/tcp") 0).HostPort}}')"
  base="http://127.0.0.1:$port"
  echo "Container endpoint: $base"
}
resolve_base
wait_for_health() {
  curl --fail --silent --show-error --retry 30 --retry-delay 1 --retry-all-errors --retry-max-time 60 \
    --max-time 10 "$base/healthz" |
    python3 -c 'import json,sys; p=json.load(sys.stdin); assert p["ok"] and p["app"] == "gpt-account-manager" and p["mode"] == "personal"'
}
wait_for_health
curl --fail --silent --show-error "$base/" >/dev/null
for removed in /admin.html /admin-api/workspaces/recover /health /api/messages; do
  status="$(curl --silent --output /dev/null --write-out '%{http_code}' "$base$removed")"
  if [[ "$status" != "404" ]]; then
    echo "Expected 404 for $removed, got $status" >&2
    exit 1
  fi
done
docker restart "$name" >/dev/null
resolve_base
wait_for_health
echo 'Container startup, removed-admin 404 checks and restart recovery passed.'
