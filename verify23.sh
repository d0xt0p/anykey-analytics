#!/bin/bash
set -euo pipefail
cd "${1:-/apps/anykey-analytics}"
port=$(sed -n 's/^REPORT_PORT=//p' .env)
url=http://127.0.0.1:${port:-17890}/api
python3 - "$url" <<'PY'
import sys,json,urllib.request
def read(n):
    with urllib.request.urlopen(sys.argv[1]+'/v%d/summary.json'%n,timeout=10) as r:
        return json.load(r)
for _ in range(3):
    a,b=read(1),read(2)
    if a['updated']==b['updated']:break
assert a['version']==1 and b['version']==2
assert all(a[k]==b[k] for k in a if k!='version')
assert sum(b['sources'].values())==a['totals'][0]
assert sum(b['entries'].values())==b['sessions']
f=b['rc2']
assert f['policy']=='2.3-rc2'
cats=f['categories']
assert cats['readers'][0]+cats['suspect'][0]==b['totals'][0]
assert b["flagged_sessions"]==cats["suspect"][1]
assert f['readers']['totals'][0]==cats['readers'][0]
assert sum(x[1] for x in f['readers']['rows'])==cats['readers'][0]
print('RC2 OK · views/sessions',cats)
print('Readers',f['readers']['totals'],'sources',f['readers']['sources'])
print('Reasons',f['session_reasons'],'ASN',f['asn'])
v=b['rc3']
assert v['policy']=='rc3' and v['readers']==f['readers']
ac=v['acquisition']
assert sum(ac['entries'].values())==cats['readers'][1]
assert sum(ac['attributed_views'].values())==cats['readers'][0]
assert v['build']=='2.3.0'
q=b['rc4']
assert sum(q['matches'].values())==v['technical']['counts'].get('service.shlink',0)
print('2.3.0 · index',q['index_updated'],'Shlink',q['matches'])
for network in q['networks'][:5]:print(network)
print('Reader UTM',[(x['source'],x['content'],x['views']) for x in v['readers']['utm'][:12]])
print('2.3.0 OK · Shlink filter',v['shlink_filter'],'technical',v['technical']['counts'])
print('RC3 OK · источник первой статьи',v['readers']['entries'])
print('Вход с навигацией',ac['entries'],'страницы',ac['landing'])
print('История, дней',len(v['history']['days']),'роботы, %',v['automation_pct'])
print('API 1+2 OK',b['period'],b['totals'])
for k in ('sessions','carried','depth','internal','unknown','entries','returning','first_seen','lookback_complete','flagged_sessions','geo'):
    print(k,b[k])
print('Shlink:',len((b['shlink'] or {}).get('items',[])),'UTM:',len(b['utm']))
PY
code=$(curl -sS -X POST -o /dev/null -w '%{http_code}' "$url/v2/summary.json")
echo "POST HTTP $code"
[[ $code == 403 || $code == 405 ]]
docker compose exec -T dashboard python3 - < audit23.py
