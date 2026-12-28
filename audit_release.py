"""Read-only campaign audit. No test visits, credentials, or raw event exports."""
from datetime import datetime
import argparse,sys,re,subprocess
from pathlib import Path

def runner(service,cmd,args):
    subprocess.run(['docker','compose','exec','-T',service,'python3','-c',cmd,*args],check=True)

common="""
import sys,json
from collections import Counter
from pathlib import Path
from datetime import datetime,timezone
campaign=sys.argv[1]
start,end=map(int,sys.argv[2:])
"""
dashboard=common+"""
doc=Path('/reports/dashboard.html').read_text()
d,_=json.JSONDecoder().raw_decode(doc.split('const data=',1)[1])
if 'technical' not in d:sys.exit('Need RC3.1')
end=min(end,d['now']+1)
if start>=end:sys.exit('Wait for a newer snapshot')
if start<d['first']:print('WARNING: partial retention')
print('UTC',datetime.fromtimestamp(start,timezone.utc),'..',datetime.fromtimestamp(end,timezone.utc),'end exclusive')
print('Shlink rule enabled:',d['shlink_filter'])
tech=Counter((k,m,c) for t,k,m,c,utm,a in d['technical'] if a and utm==campaign and start<=t<end)
totals=Counter()
qr=Counter()
for g,label in zip(d['traffic']['groups'],d['rc2']['labels']):
    for i in g:
        t,post,user,src,dev,tag=d['rows'][i]
        if start<=t<end and tag and tag[2]==campaign:
            totals[label[0]]+=1
            if 'qr' in tag[3] or tag[1]=='qr':qr[label[0]]+=1
print('Technical events:',dict(tech))
print('Article GET 200:',dict(totals),'QR subset:',dict(qr))
print('Shlink matches:',sum(n for (k,m,c),n in tech.items() if k=='service.shlink'),
      'single candidates:',sum(n for (k,m,c),n in tech.items() if k=='candidate.shlink'))
"""
bridge=common+"""
from bridge import links,request,SITE
from urllib.parse import urlsplit,parse_qs
cfg=json.loads(Path('/run/keys/shlink.json').read_text())
counts=Counter()
seen=set()
def fetch(url,headers):
    response=request(url,headers)
    for item in response['shortUrls']['data']:
        dest=urlsplit(item.get('longUrl') or '')
        if dest.hostname not in (SITE,'www.'+SITE):continue
        if urlsplit(item['shortUrl']).hostname!=cfg['host']:continue
        q=parse_qs(dest.query)
        if q.get('utm_campaign',[''])[0].lower()!=campaign:continue
        if item['shortUrl'] in seen:continue
        seen.add(item['shortUrl'])
        counts['campaign_total']+=1
        try:
            dt=datetime.fromisoformat(item['dateCreated'].replace('Z','+00:00'))
            if not dt.tzinfo:raise ValueError()
        except (KeyError,ValueError,TypeError,AttributeError):
            counts['unknown_date']+=1
            continue
        if not start<=dt.timestamp()<end:continue
        counts['created']+=1
        title=(item.get('title') or '').strip()
        if title:counts['with_title']+=1
        expected=' | '.join(['AnyKey.blog',campaign,q.get('utm_source',[''])[0],q.get('utm_content',[''])[0]])
        if title.lower()==expected.lower():counts['publisher_pattern']+=1
    return response
try:links(cfg['host'],cfg['key'],fetch)
except Exception as e:sys.exit('Shlink API: '+type(e).__name__)
print('Shlink:',{k:counts[k] for k in ('campaign_total','created','with_title','publisher_pattern','unknown_date')})
"""
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign')
    parser.add_argument('start')
    parser.add_argument('end')
    parser.add_argument('--logs-only',action='store_true')
    a=parser.parse_args()
    if not re.fullmatch('[a-z0-9._-]{1,64}',a.campaign.lower()):parser.error('Invalid campaign')
    times=[datetime.fromisoformat(t.replace('Z','+00:00')) for t in (a.start,a.end)]
    if not all(t.tzinfo for t in times) or times[0]>=times[1]:parser.error('Use UTC offsets and start < end')
    args=[a.campaign.lower(),*[str(int(t.timestamp())) for t in times]]
    runner('dashboard',dashboard,args)
    if not a.logs_only:runner('bridge',bridge,args)
if __name__=='__main__':main()
