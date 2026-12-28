"""Read-only report from a 2.2.1 or 2.3 dashboard snapshot."""
from pathlib import Path
import json,sys,datetime as dt
from collections import Counter,defaultdict
from bisect import bisect_left

def audit(d,at=None):
    if at:
        stamp=dt.datetime.fromisoformat(at)
        if stamp.tzinfo is None:raise SystemExit('Specify UTC offset')
        end=int(stamp.timestamp())
    else:end=d['now']
    if end>d['now']:raise SystemExit('Snapshot older than requested time')
    start=end-604800
    if start<d['first']:print('Неполная история')
    people=defaultdict(list)
    limit=len(d['rows'])
    if 'rc2' in d:
        limit=sum(len(g) for g,label in zip(d['traffic']['groups'],d['rc2']['labels']) if label[0] in ('readers','suspect'))
        print('Срез до поведенческого фильтра, без роботов и служебных клиентов')
    for row in d['rows'][:limit]:
        if row[0]<=end:people[row[2]].append(row)
    freq=Counter()
    for uid,rows in people.items():
        rows.sort(key=lambda r:r[0])
        for r in rows:
            if r[0]>start and r[3]=='direct' and not r[5]:freq[uid]+=1
    print('До',dt.datetime.fromtimestamp(end,dt.timezone.utc).isoformat(),'без источника',sum(freq.values()),'групп',len(freq))
    for pos,(uid,n) in enumerate(freq.most_common(5),1):
        times=[]
        sessions=set()
        pages=set()
        prior=None
        signals=Counter()
        for t,p,u,src,device,tag in people[uid]:
            if prior is None or t-prior>1800:
                first=t
                source=src if src in ('direct','internal','vk','youtube','google','telegram','yandex','instagram','tiktok','dzen') else 'other'
            if t>start and src=='direct' and not tag:
                sessions.add(first)
                times.append(t)
                pages.add(p)
                signals[source]+=1
            prior=t
        peak=max(i+1-bisect_left(times,t-60) for i,t in enumerate(times))
        print(pos,device,'просмотры',n,'сессии',len(sessions),'статьи',len(pages),
              'пик/60с',peak,'размах (мин)',(times[-1]-times[0])//60,'по первому источнику',dict(signals))

if __name__=='__main__':
    text=Path('/reports/dashboard.html').read_text().split('const data=',1)[1]
    audit(json.JSONDecoder().raw_decode(text)[0],sys.argv[1] if len(sys.argv)>1 else None)
