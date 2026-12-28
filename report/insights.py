"""Navigation context and anonymous rollups for RC3."""
from collections import Counter, defaultdict
from datetime import timedelta
import json,re
from metrics import DAY,moment
from traffic import GAP

def page(path,q):
    if not path:
        return None if q.keys() & {'p','page_id','attachment_id','preview','rest_route','feed'} else ('Поиск' if 's' in q else 'Главная')
    if re.fullmatch(r'/page/\d+',path):return 'Архив'
    if re.fullmatch(r'/\d{4}(?:/\d{1,2}){0,2}(?:/page/\d+)?',path):return 'Архив'
    m=re.fullmatch(r'/(category|rubrika|rubric|tag|metka|author|archives?)/[^.]+',path)
    if not m or path.endswith('/feed'):return None
    return {'tag':'Метка','metka':'Метка','author':'Автор','archive':'Архив','archives':'Архив'}.get(m[1],'Рубрика')

def connect(ctx,rows,nav):
    # For equal timestamps, retain input order. Only sessions with an article count.
    if not nav:return
    stream=[(r[0],r[2],i,None) for i,r in enumerate(rows)]
    stream.extend((t,u,pos,(t,name,src,tag)) for t,u,pos,name,src,tag in nav)
    state={}
    groups=[]
    paths={}
    for t,u,pos,event in sorted(stream,key=lambda x:(x[0],x[2],x[3] is None)):
        if u not in state or t-state[u][0]>GAP:
            ids,trail=[],[]
        else:_,ids,trail=state[u]
        state[u]=(t,ids,trail)
        if event:
            trail.append([len(ids),*event])
        else:
            if not ids:
                groups.append(ids)
                paths[pos]=trail
            ids.append(pos)
    ctx.update(groups=groups,paths={i:v for i,v in paths.items() if v})

def readers(d):
    if 'rc2' not in d:return d
    rows,groups,paths=[],[],{}
    for g,label in zip(d['traffic']['groups'],d['rc2']['labels']):
        if label[0]!='readers':continue
        nav=d['traffic'].get('paths',{}).get(g[0])
        if nav:paths[len(rows)]=nav
        groups.append(list(range(len(rows),len(rows)+len(g))))
        rows.extend(d['rows'][i] for i in g)
    return dict(d,rows=rows,traffic=dict(d['traffic'],groups=groups,paths=paths,signals={},reasons={}))

def acquisition(d,start,end):
    ctx=d['traffic']
    origins,attributed,landing,providers,links=map(lambda _:Counter(),range(5))
    channels=defaultdict(lambda:[0,0,set()])
    campaigns=defaultdict(lambda:[0,0,set()])
    for g in ctx['groups']:
        active=[d['rows'][i] for i in g if start<=d['rows'][i][0]<end]
        if not active:continue
        first=d['rows'][g[0]]
        nav=ctx.get('paths',{}).get(g[0],[])
        if nav and nav[0][0]==0:
            _,_,name,src,tag=nav[0]
        else:name,src,tag='Статья',first[3],first[5]
        landing[name]+=1
        origins[src]+=1
        attributed[src]+=len(active)
        uid=first[2]
        providers[ctx.get('isp',{}).get(uid,'Нет данных')]+=1
        for a,b in zip(active,active[1:]):
            if a[1]!=b[1]:links[a[1],b[1]]+=1
        tags=set(tuple(x) for x in [tag]+[r[5] for r in active] if x)
        for channel in {x[0] for x in tags}:
            ch=channels[channel]
            ch[0]+=1
            ch[1]+=sum(bool(r[5]) and r[5][0]==channel for r in active)
            ch[2].add(uid)
        for item in tags:
            row=campaigns[item]
            row[0]+=1
            row[1]+=sum(bool(r[5]) and tuple(r[5])==item for r in active)
            row[2].add(uid)
    return dict(entries=dict(origins),attributed_views=dict(attributed),landing=dict(landing),
        provider_sessions=dict(providers),
        platforms={k:dict(sessions=n,tagged_views=v,visitors=len(users)) for k,(n,v,users) in channels.items()},
        links=[dict(origin=d['posts'][a][1],target=d['posts'][b][1],count=n) for (a,b),n in links.most_common(100)],
        campaigns=[dict(source=s,medium=m,campaign=c,content=k,sessions=n,tagged_views=v,visitors=len(u))
                   for (s,m,c,k),(n,v,u) in campaigns.items()])

def history(d,folder):
    if 'shift' not in d:d=dict(d,shift=int(moment(d['now']).utcoffset().total_seconds()))
    from bridge import save
    file=folder/'daily-rc3.json'
    try:old=json.loads(file.read_text())
    except FileNotFoundError:old={}
    if (old.get('site'),old.get('shift'))!=(d['site'],d['shift']):old={}
    days=old.get('days',{})
    today=moment(d['now']).replace(hour=0,minute=0,second=0,microsecond=0)
    midnight=int(today.timestamp())
    first=max((d['first']+d['shift']+DAY-1)//DAY*DAY-d['shift'],midnight-62*DAY)
    available=set(d.get('_observed',()))
    bins={t:[0,0,0,0] for t in range(int(first),midnight,DAY) if t in available}
    users=defaultdict(set)
    if 'rc2' in d:
        from filters import merged,KINDS
        allrows=merged(d)
        for g,label in zip(allrows['traffic']['groups'],allrows['rc2']['labels']):
            k=KINDS.index(label[0])
            for i in g:
                stamp,_,uid=allrows['rows'][i][:3]
                t=stamp-(stamp+d['shift'])%DAY
                if t in bins:
                    bins[t][k]+=1
                    if k==0:users[t].add(uid)
    for t,values in bins.items():
        days[moment(t).date().isoformat()]=values+[len(users[t])]
    date=lambda n:(today-timedelta(days=n)).date().isoformat()
    days={k:v for k,v in sorted(days.items()) if date(730)<=k<date(0)}
    save(file,dict(site=d['site'],shift=d['shift'],days=days))
    def period(n,offset):
        items=[days[date(i)] for i in range(offset+1,offset+n+1) if date(i) in days]
        return dict(start=date(n+offset),end=date(1+offset),coverage=len(items),views=sum(x[0] for x in items) if items else None)
    pairs={}
    for n in (90,365):
        a,b=period(n,0),period(n,n)
        pairs[str(n)]=dict(current=a,previous=b,change_pct=round(100*(a['views']/b['views']-1),1)
            if a['coverage']==b['coverage']==n and b['views'] else None)
    return dict(fields=['readers','suspect','robots','service','daily_visitors'],days=days,periods=pairs)
