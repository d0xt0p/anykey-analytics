#!/bin/bash
set -euo pipefail
cd "${1:-/apps/anykey-analytics}"
port=$(sed -n 's/^REPORT_PORT=//p' .env)
url=http://127.0.0.1:${port:-17890}/api
python3 - "$url" <<'PY'
import sys,json,urllib.request,time
def read(n):
    with urllib.request.urlopen(sys.argv[1]+'/v%d/summary.json'%n,timeout=10) as r:
        return json.load(r)
for _ in range(3):
    a,b=read(1),read(2)
    with urllib.request.urlopen(sys.argv[1]+'/v3/publisher.json',timeout=10) as response:
        assert response.headers.get_content_type()=='application/json'
        v3=json.load(response)
    if a['updated']==b['updated']==v3['updated']:break
    time.sleep(1)
else:raise RuntimeError('Snapshots not synchronized')
assert v3['version']==3 and v3['audience']=='readers' and v3['site']==b['site']
assert v3['updated']<=time.time()+60 and v3['freshness']['stale_after']>=time.time()
for name,days in [('24h',1),('7d',7),('30d',30)]:
    w=v3['periods'][name]
    c=w['current']
    prev=w['previous']
    assert c['end']==v3['updated']+1 and prev['end']==c['start']
    assert c['end']-c['start']==prev['end']-prev['start']==days*86400
    for part in (c,prev):
        assert sum(x['views'] for x in part['articles'])==part['totals']['views']
        assert sum(part['placements'].values())==sum(x['views'] for x in part['utm'])
    print('Publisher v3',name,c['totals'],'comparable',w['comparable'])
r=b['rc3']['readers']
c=v3['periods']['7d']['current']
assert [c['totals'][k] for k in ('views','visitors','repeats','articles')]==r['totals']
assert c['sessions']==r['sessions'] and c['entries']==b['rc3']['acquisition']['entries']
assert v3['history']==b['rc3']['history']
assert sorted(({k:v for k,v in x.items() if k in ('url','source','medium','campaign','content','views')} for x in c['utm']),key=lambda x:json.dumps(x,sort_keys=True))==sorted(r['utm'],key=lambda x:json.dumps(x,sort_keys=True))
print('API v3 readers OK',v3['updated'],c['placements'])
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
assert v['build']=='2.3.1'
q=b['rc4']
assert sum(q['matches'].values())==v['technical']['counts'].get('service.shlink',0)
print('2.3.1 · index',q['index_updated'],'Shlink',q['matches'])
for network in q['networks'][:5]:print(network)
print('Reader UTM',[(x['source'],x['content'],x['views']) for x in v['readers']['utm'][:12]])
print('2.3.1 OK · Shlink filter',v['shlink_filter'],'technical',v['technical']['counts'])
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

code=$(curl -sS -X POST -o /dev/null -w '%{http_code}' "$url/v3/publisher.json")
echo "v3 POST HTTP $code"
[[ $code == 403 || $code == 405 ]]
