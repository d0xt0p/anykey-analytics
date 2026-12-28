"""Aggregates only. Timestamps are epoch seconds, intervals are half-open."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import json
from report import ZONE

DAY=86400
SOCIAL=('youtube','vk','telegram','dzen','instagram','tiktok','facebook','twitter','ok','reddit','linkedin','rutube')
def moment(t):
    return datetime.fromtimestamp(t,ZONE)

def stats(data,start,end):
    hits=Counter()
    visitors=set()
    unique=defaultdict(set)
    sources=Counter()
    social=defaultdict(set)
    tagged=0
    for t,i,user,src,device,tag in data['rows']:
        if start<=t<end:
            hits[i]+=1
            visitors.add(user)
            unique[i].add(user)
            sources[src]+=1
            if src in SOCIAL:social[src].add(user)
            tagged+=bool(tag)
    rows=[[data['posts'][i][0],hits[i],len(unique[i]),hits[i]-len(unique[i]),data['posts'][i][1]]
          for i in sorted(hits,key=lambda i:(-hits[i],data['posts'][i][1]))]
    return dict(start=start,end=end,complete=start>=data['first'],
                totals=[sum(hits.values()),len(visitors),sum(r[3] for r in rows),len(rows)],
                rows=rows,sources=sources.most_common(5),utm=tagged,
                social={k:[sources[k],len(social[k])] for k in SOCIAL if sources[k]})

def publisher(data):
    end=data['now']+1
    s=stats(data,end-7*DAY,end)
    period=f"{moment(s['start']):%d.%m %H:%M} — {moment(end-1):%d.%m %H:%M} · {data['offset']}"
    return dict(version=1,site=data['site'],updated=data['now'],period=period,window_days=7,
                **{k:s[k] for k in ('start','end','complete','totals','rows')})

def report(data,start,end,prior):
    now=stats(data,start,end)
    before=stats(data,prior,start)
    now['previous']=before['totals'] if before['complete'] and now['complete'] else None
    now['prevSocial']=before['social'] if now['previous'] else None
    step=3600 if end-start<=DAY else DAY
    now['chart']=[0]*((end-start+step-1)//step)
    for t,*_ in data['rows']:
        if start<=t<end:now['chart'][(t-start)//step]+=1
    now['rows']=now['rows'][:5]
    return now

def snapshot(data):
    end=data['now']+1
    today=moment(end-1).replace(hour=0,minute=0,second=0,microsecond=0)
    monday=today-timedelta(days=today.weekday())
    month=today.replace(day=1)
    last=(month-timedelta(days=1)).replace(day=1)
    prior=(last-timedelta(days=1)).replace(day=1)
    stamp=lambda x:int(x.timestamp())
    periods={'week':(stamp(monday)-7*DAY,stamp(monday),stamp(monday)-14*DAY),
             'month':(stamp(last),stamp(month),stamp(prior)),
             'today':(stamp(today),end,stamp(today)-(end-stamp(today))),
             'seven':(end-7*DAY,end,end-14*DAY)}
    result={k:report(data,*args) for k,args in periods.items()}
    result['updated']=data['now']
    current=stats(data,end-3600,end)
    base=sum(1 for r in data['rows'] if end-25*3600<=r[0]<end-3600)/24
    result['spike']=dict(count=current['totals'][0],avg=round(base,2),ready=end-25*3600>=data['first'])
    return result

def enrich(data,titles,links):
    # Never publish Shlink destinations or query strings.
    labels={}
    for code,path in links.get('paths',{}).items():
        if path in titles:labels[code]=titles[path]
    data['shlink']={k:links[k] for k in ('items','updated')}
    data['shlink']['titles']=labels
    from urllib.parse import unquote,urlsplit
    urls={unquote(urlsplit(url).path).rstrip('/'):url for _,url in data['posts']}
    data['shlink']['articles']={k:urls[v] for k,v in links.get('paths',{}).items() if v in urls}

def publish22(data,cache,out,weekly,links):
    from bridge import save
    try:titles=json.loads(cache.read_text())
    except (OSError,ValueError):titles={}
    try:enrich(data,titles,json.loads(links.read_text()))
    except (OSError,ValueError,KeyError):pass
    from insights import readers
    bot=snapshot(readers(data))
    if 'shlink' in data:bot['shlink']=data['shlink']
    save(weekly/'bot.json',bot)
    save(out/'summary-v1.json',publisher(data),mode=0o644)
