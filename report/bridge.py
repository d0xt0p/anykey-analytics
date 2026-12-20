"""Network worker. It sees weekly totals but has no access to the access logs."""
import datetime as dt
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, Request, HTTPRedirectHandler
from collections import Counter
from report import ZONE, SITE, INTERVAL

KEYS=Path('/run/keys')
STATE=Path('/links')
WEEK=Path('/weekly/latest.json')

def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False))
    tmp.replace(path)

def summary(data):
    now=dt.datetime.fromtimestamp(data['now'],ZONE)
    end=(now-dt.timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0)
    start=end-dt.timedelta(days=7)
    rows=[r for r in data['rows'] if start.timestamp()<=r[0]<end.timestamp()]
    top=Counter(r[1] for r in rows).most_common(5)
    sources=Counter(r[3] for r in rows).most_common(5)
    text=[SITE+' · '+start.strftime('%d.%m.%Y')+' — '+(end-dt.timedelta(days=1)).strftime('%d.%m.%Y')]
    if start.timestamp()<data['first']:text.append('⚠ Неполная история журналов')
    text.extend([f'Просмотры статей: {len(rows)}',f'Посетители ≈ {len(set(r[2] for r in rows))}',f'С UTM: {sum(bool(r[5]) for r in rows)}','', 'Популярные статьи'])
    text.extend(f"{count} · {data['posts'][idx][0][:140]}" for idx,count in top)
    text.extend(['','Источники']+[f'{k}: {v}' for k,v in sources])
    return dict(week=start.date().isoformat(),updated=data['now'],due=int(end.timestamp())+9*3600,text='\n'.join(text))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request(url,headers,body=None):
    req=Request(url,data=None if body is None else json.dumps(body).encode(),headers=headers)
    with build_opener(NoRedirect).open(req,timeout=20) as res:
        return json.loads(res.read(8000000))

def links(host,key,fetch=request):
    if not re.fullmatch(r'[a-z0-9.-]+',host):raise ValueError('host')
    entries={}
    for page in range(1,101):
        url=f'https://{host}/rest/v3/short-urls?page={page}&itemsPerPage=100'
        obj=fetch(url,{'X-Api-Key':key,'Accept':'application/json'})['shortUrls']
        for item in obj['data']:
            if urlsplit(item['shortUrl']).hostname!=host:continue
            v=item.get('visitsSummary') or {}
            total=v.get('total',item.get('visitsCount'))
            entries[item['shortCode']]=[int(total),int(v['nonBots']) if 'nonBots' in v else None]
        if page>=int(obj['pagination']['pagesCount']):break
    else:raise ValueError('Too many pages')
    return dict(updated=int(time.time()),items=sorted([[k,*v] for k,v in entries.items()],key=lambda a:-a[1]))

def deliver(cfg,now,send=request,state=STATE,weekly=WEEK):
    msg=json.loads(weekly.read_text())
    if not msg['due']<=now<msg['due']+15*3600 or not 0<=now-msg['updated']<2*INTERVAL+120:return
    marker=state/('sent-'+msg['week'])
    if marker.exists():return
    if not re.fullmatch(r'\d+:[\w-]+',cfg['token']) or not re.fullmatch(r'-?\d+',cfg['chat']):raise ValueError()
    # Reserve before network I/O. On ambiguous timeout require manual review.
    with marker.open('x') as f:f.write('pending')
    reply=send('https://api.telegram.org/bot'+cfg['token']+'/sendMessage',{'Content-Type':'application/json'},
               {'chat_id':cfg['chat'],'text':msg['text'],'disable_web_page_preview':True})
    if not reply.get('ok'):raise ValueError()
    marker.write_text('sent')
    print('Telegram OK',msg['week'])

if __name__=='__main__':
    next_sync=0
    while True:
        now=int(time.time())
        for name in ('shlink','telegram'):
            path=KEYS/(name+'.json')
            if not path.is_file():continue
            try:
                cfg=json.loads(path.read_text())
                if name=='telegram':deliver(cfg,now)
                elif now>=next_sync:
                    next_sync=now+900
                    stats=links(cfg['host'],cfg['key'])
                    save(STATE/'stats.json',stats)
                    print('Shlink OK',len(stats['items']))
            except Exception as e:print(name,'error',type(e).__name__)
        time.sleep(60)
