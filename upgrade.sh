#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
src=$PWD
dst=${1:-/apps/anykey-analytics}
cd "$dst"
dst=$PWD
[[ $src != "$dst" && -f .env && -f compose.yaml && -f nginx.conf && -f report/dashboard.py && -f report/bridge.py ]]
docker compose config -q
backup=$(mktemp -d "$dst/../anykey-backup-XXXXXXXX")
cp -a compose.yaml nginx.conf report "$backup/"
for file in owner.sh integrations.py verify23.sh verify22.sh audit23.py INSTALL-2.2.md INSTALL-2.3.md RC2.md RC3.md RC31.md RC4.md audit_release.py geo_update.py VERSION geo-timer.sh; do if [[ -f $file ]]; then cp -a "$file" "$backup/"; fi; done
echo "Backup: $backup"
cat > "$backup/rollback.sh" <<'BODY'
#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$(cat "$here/target")"
docker compose stop bridge dashboard
cp -a "$here/compose.yaml" "$here/nginx.conf" .
cp -a "$here/report/." report/
if [[ ! -f $here/report/publisher_v3.py ]]; then rm -f report/publisher_v3.py; fi
for file in VERSION geo-timer.sh; do if [[ ! -f $here/$file ]]; then rm -f -- "$file"; fi; done
for file in owner.sh integrations.py verify23.sh verify22.sh audit23.py INSTALL-2.2.md INSTALL-2.3.md RC2.md RC3.md RC31.md RC4.md audit_release.py geo_update.py VERSION geo-timer.sh; do if [[ -f $here/$file ]]; then cp -a "$here/$file" .; fi; done
docker compose up -d --build --force-recreate titles dashboard bridge web
BODY
printf '%s\n' "$dst" > "$backup/target"
echo "Rollback: bash $backup/rollback.sh"
restore_on_error(){
  trap - ERR
  docker compose logs --tail=12 dashboard web titles || true
  echo "Ошибка обновления, восстанавливаю предыдущую версию"
  bash "$backup/rollback.sh"
  exit 1
}
trap restore_on_error ERR
mkdir -p .keys geo
chmod 700 .keys
cp "$src"/{integrations.py,owner.sh,INSTALL-2.2.md,INSTALL-2.3.md,RC2.md,RC3.md,RC31.md,RC4.md,audit_release.py,geo_update.py,VERSION,geo-timer.sh,audit23.py,verify22.sh,verify23.sh} .
cp "$src"/{compose.yaml,nginx.conf} .
cp "$src"/report/{publisher_v3.py,quality.py,technical.py,insights.py,filters.py,traffic.py,report.py,bot.py,metrics.py,bridge.py,any.webp,titles.py,dashboard.py,Dockerfile} report/
# 2.3.1 uses the same UI 1.0 template. Preserve local navigation.
if [[ $(cat "$backup/VERSION" 2>/dev/null || true) =~ ^2\.3\.[01]$ ]] && grep -q 'id="anykey-ui-v1"' report/dashboard.html && grep -q '@@DATA@@' report/dashboard.html; then
    echo 'Сохранён локальный шаблон AnyKey UI 1.0'
else
    cp "$src/report/dashboard.html" report/
fi
docker compose config -q
docker compose build dashboard titles bridge
docker compose run --rm --no-deps -T dashboard --check
port=$(sed -n 's/^REPORT_PORT=//p' .env)
port=${port:-17890}
docker compose up -d titles
docker compose stop bridge
docker compose run --rm --no-deps -T --entrypoint python3 bridge -c 'from bridge import bootstrap; bootstrap()'
docker compose up -d --no-deps --force-recreate dashboard
echo 'Ожидаю новый HTML, API v1/v2/v3 и отчёт Telegram от запущенного контейнера...'
fresh() {
    docker compose exec -T dashboard python3 /app/dashboard.py --ready
}
for n in {1..120}; do
    if fresh; then break; fi
    if (( n % 15 == 0 )); then docker compose logs --tail=4 dashboard; fi
    sleep 2
done
fresh || { docker compose logs --tail=20 dashboard titles; restore_on_error; }
docker compose up -d --no-deps --force-recreate web
docker compose exec -T web nginx -t
docker compose ps
docker compose logs --tail=6 dashboard titles bridge
for path in / /articles.html /technical/ /api/v1/summary.json /api/v2/summary.json /api/v3/publisher.json; do
    curl -fsS --retry 5 --retry-connrefused --retry-delay 1 -o /dev/null -w "$path HTTP %{http_code}\n" "http://127.0.0.1:$port$path"
done
json=$(curl -fsS "http://127.0.0.1:$port/api/v1/summary.json")
python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["version"]==1 and sum(r[1] for r in d["rows"])==d["totals"][0]; print("Legacy v1 OK",d["period"],d["totals"])' <<< "$json"
# Validate all snapshots before restarting the bot.
bash verify23.sh "$dst"
docker compose up -d --no-deps --force-recreate bridge
trap - ERR
