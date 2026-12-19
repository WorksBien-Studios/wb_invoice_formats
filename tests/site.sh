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
docker pull "frappe/erpnext:$1"
for attempt in {1..45}; do
  if docker exec "$network-db" healthcheck.sh --connect --innodb_initialized; then break; fi
  sleep 2
done
docker run --rm -i --network "$network" -v "$PWD:/source:ro" \
  -e MARIADB_ROOT_PASSWORD -e ADMIN_PASS "frappe/erpnext:$1" bash -se <<'INSIDE'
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
bench new-site test.localhost --mariadb-user-host-login-scope='%' --db-root-username=root --db-root-password="$MARIADB_ROOT_PASSWORD" --admin-password="$ADMIN_PASS" --install-app erpnext
unset ADMIN_PASS MARIADB_ROOT_PASSWORD
bench --site test.localhost install-app wb_invoice_formats
bench --site test.localhost execute wb_invoice_formats.smoke.check
bench --site test.localhost migrate
bench --site test.localhost execute wb_invoice_formats.smoke.check
INSIDE
