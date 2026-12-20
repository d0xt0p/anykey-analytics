#!/bin/bash
set -euo pipefail
cd "${1:-/apps/anykey-analytics}"
docker compose ps
docker compose logs --tail=10 dashboard titles bridge
port=$(sed -n 's/^REPORT_PORT=//p' .env)
url=http://127.0.0.1:${port:-17890}/api/v1/summary.json
json=$(curl -fsS "$url") || { echo "Локальный API недоступен. Проверьте версию и журнал dashboard."; exit 1; }
python3 -c 'import json,sys;d=json.load(sys.stdin);assert d["version"]==1 and len(d["rows"])==d["totals"][3];print("API v1",d["period"],d["totals"])' <<< "$json"
code=$(curl -sS -X POST -o /dev/null -w '%{http_code}' "$url")
echo "POST HTTP $code"
[[ $code == 403 || $code == 405 ]]
docker compose exec -T bridge python3 - <<'PY'
from bot import *
d=json.loads(REPORT.read_text())
print('PNG bytes',len(chart(d['seven'])))
print('Shlink titles',len(d.get('shlink',{}).get('titles',{})))
print('Telegram configured:',(KEYS/'telegram.json').is_file())
print('Weekly preview:',render(d,'week'))
PY
