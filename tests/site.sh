#!/usr/bin/env bash
# Disposable GitHub-hosted runner. No host port, production data or persistent volume.
set -euo pipefail
case "$1" in
  v15.129.3|v16.64.0) ;;
  *) exit 2 ;;
esac
network="wb-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
docker network create "$network" > /dev/null
cleanup() {
  docker rm -fv "$network-redis" "$network-db" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT
export MARIADB_ROOT_PASSWORD="$(openssl rand -hex 20)"
export ADMIN_PASS="$(openssl rand -hex 20)"
docker run -d --network "$network" --network-alias db --name "$network-db" \
  -e MARIADB_ROOT_PASSWORD mariadb:11.8 --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
docker run -d --network "$network" --network-alias redis --name "$network-redis" redis:6.2-alpine
image="frappe/erpnext:$1"
docker pull "$image"
# Install the Debian renderer in a disposable test image only. No credentials are
# passed into the image build. The tested site still runs as the frappe user.
if [[ "$1" == v16.* ]]; then
  docker build --build-arg "BASE=$image" -t wb-erpnext-browser:test - <<'DOCKER'
ARG BASE
FROM ${BASE}
USER root
RUN apt-get update && apt-get install --no-install-recommends -y chromium-headless-shell && rm -rf /var/lib/apt/lists/*
USER frappe
DOCKER
  image=wb-erpnext-browser:test
fi
for attempt in {1..45}; do
  if docker exec "$network-db" healthcheck.sh --connect --innodb_initialized; then break; fi
  sleep 2
done
mkdir -p "$PWD/report"
sudo chown 1000:1000 "$PWD/report"
docker run --rm -i -v "$PWD/report:/tmp/wb-report" --network "$network" -v "$PWD:/source:ro" \
  -e MARIADB_ROOT_PASSWORD -e ADMIN_PASS --shm-size=1g "$image" bash -se <<'INSIDE'
cd /home/frappe/frappe-bench
test -s sites/assets/assets.json
mkdir -p apps/wb_invoice_formats
cp -r /source/{pyproject.toml,LICENSE,README.md,wb_invoice_formats} apps/wb_invoice_formats/
bench pip install --no-deps -e ./apps/wb_invoice_formats
ls -1 apps > sites/apps.txt
bench set-config -g db_host db
bench set-config -gp db_port 3306
bench set-config -g redis_cache redis://redis:6379
bench set-config -g redis_queue redis://redis:6379
bench set-config -g redis_socketio redis://redis:6379
if command -v chromium-headless-shell >/dev/null; then
  chromium-headless-shell --version
  bench set-config -g chromium_path "$(command -v chromium-headless-shell)"
fi
bench new-site test.localhost --mariadb-user-host-login-scope='%' --db-root-username=root --db-root-password="$MARIADB_ROOT_PASSWORD" --admin-password="$ADMIN_PASS" --install-app erpnext
unset ADMIN_PASS MARIADB_ROOT_PASSWORD
# wkhtmltopdf fetches the print bundle over HTTP even during a bench command.
# Expose only this container's static assets, never a site or the database.
mkdir /tmp/wb-static
ln -s "$PWD/sites/assets" /tmp/wb-static/assets
env/bin/python -m http.server 8000 --bind 127.0.0.1 --directory /tmp/wb-static >/tmp/wb-static-log 2>&1 &
assets_pid=$!
trap 'kill "$assets_pid" 2>/dev/null || true' EXIT
bench --site test.localhost set-config host_name http://127.0.0.1:8000
bench --site test.localhost install-app wb_invoice_formats
bench --site test.localhost execute wb_invoice_formats.smoke.check
cp /source/tests/records.py apps/wb_invoice_formats/wb_invoice_formats/ci_records.py
bench --site test.localhost execute wb_invoice_formats.ci_records.check
bench --site test.localhost execute wb_invoice_formats.ci_records.race > /tmp/race-a 2>&1 &
a=$!
bench --site test.localhost execute wb_invoice_formats.ci_records.race > /tmp/race-b 2>&1 &
b=$!
result=0
wait "$a" || result=1
wait "$b" || result=1
cat /tmp/race-a /tmp/race-b
test "$result" -eq 0
test "$(grep -h DRAFT_CREATED /tmp/race-{a,b} | wc -l)" -eq 1
test "$(grep -h DUPLICATE_STOPPED /tmp/race-{a,b} | wc -l)" -eq 1
bench --site test.localhost migrate
bench --site test.localhost execute wb_invoice_formats.ci_records.verify
bench --site test.localhost execute wb_invoice_formats.smoke.check
INSIDE
