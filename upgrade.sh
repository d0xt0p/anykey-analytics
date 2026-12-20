#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
src=$PWD
dst=${1:-/apps/anykey-analytics}
cd "$dst"
dst=$PWD
[[ $src != "$dst" && -f .env && -f compose.yaml && -f nginx.conf && -f report/dashboard.py ]]
docker compose config -q
backup=$(mktemp -d "$dst/../anykey-backup-XXXXXXXX")
cp -a compose.yaml nginx.conf report "$backup/"
echo "Backup: $backup"
cat > "$backup/rollback.sh" <<'BODY'
#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$(cat "$here/target")"
docker compose rm -sf bridge || true
cp -a "$here/compose.yaml" "$here/nginx.conf" .
cp -a "$here/report/." report/
docker compose up -d --build --force-recreate titles dashboard web
BODY
printf '%s\n' "$dst" > "$backup/target"
echo "Rollback: bash $backup/rollback.sh"
mkdir -p .keys
chmod 700 .keys
cp "$src"/{integrations.py,owner.sh,INSTALL-2.1.md} .
cp "$src"/{compose.yaml,nginx.conf} .
cp "$src"/report/{report.py,bridge.py,any.webp,titles.py,dashboard.py,dashboard.html,Dockerfile} report/
docker compose config -q
docker compose build dashboard titles bridge
port=$(sed -n 's/^REPORT_PORT=//p' .env)
port=${port:-17890}
docker compose up -d titles bridge
started=$(date +%s)
docker compose up -d --no-deps --force-recreate dashboard
fresh() {
    docker compose exec -T dashboard python3 -c "import os; p='/reports/dashboard.html'; exit(0 if os.path.isfile(p) and os.stat(p).st_mtime >= $started else 1)"
}
for n in {1..120}; do
  if fresh; then break; fi
  sleep 2
done
fresh || { docker compose logs --tail=20 dashboard titles; exit 1; }
docker compose up -d --no-deps --force-recreate web
docker compose ps
docker compose logs --tail=6 dashboard titles bridge
for path in / /articles.html /technical/; do
    curl -fsS --retry 5 --retry-connrefused --retry-delay 1 -o /dev/null -w "$path HTTP %{http_code}\n" "http://127.0.0.1:$port$path"
done
