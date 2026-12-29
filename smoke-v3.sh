#!/bin/bash
# CI. Use generated data, isolated Docker container and ephemeral loopback port.
set -euo pipefail
tmp=$(mktemp -d)
cid=''
cleanup(){
  if [[ -n $cid ]]; then docker rm -f "$cid" >/dev/null; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir "$tmp/weekly" "$tmp/out"
chmod 755 "$tmp/out"
PYTHONPATH=report python3 - "$tmp" <<'PY'
from dashboard import collect,generate
from pathlib import Path
from report import BASE,sample
import sys,time
p=Path(sys.argv[1])
now=int(time.time())
(p/BASE).write_text(sample(now-1).replace('source=test','source=telegram&utm_content=post_qr'))
generate(collect(p,now,p/'titles'),p/'titles',p/'out',p/'weekly',p/'links','smoke')
PY
cid=$(docker run --rm -d -p 127.0.0.1::8080 -v "$PWD/nginx.conf:/etc/nginx/conf.d/default.conf:ro" -v "$tmp/out:/srv:ro" nginxinc/nginx-unprivileged:stable-alpine)
url=http://$(docker port "$cid" 8080/tcp)
curl -fsS --retry 8 --retry-all-errors --retry-delay 1 "$url/" -o "$tmp/page"
grep -q 'anykey-ui-v1' "$tmp/page"
for path in v1/summary v2/summary v3/publisher; do
  curl -fsS "$url/api/$path.json" -o "$tmp/data"
  [[ $(curl -sS -X POST -o /dev/null -w '%{http_code}' "$url/api/$path.json") == 403 ]]
done
python3 -c 'import json,sys; v=json.load(open(sys.argv[1]));assert v["audience"]=="readers" and v["periods"]["7d"]["current"]["placements"]["qr"]==1' "$tmp/data"
echo 'HTTP v1/v2/v3 GET and POST OK'
