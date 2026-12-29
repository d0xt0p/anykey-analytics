"""Reader-only Publisher API. All rolling windows share one event snapshot."""
from collections import Counter, defaultdict
from insights import readers, acquisition
from metrics import DAY, stats
from report import INTERVAL

WINDOWS = {'24h': DAY, '7d': 7*DAY, '30d': 30*DAY}
FIELDS = ('views', 'visitors', 'repeats', 'articles')

def placement(content):
    suffix = content.rsplit('_', 1)[-1]
    return suffix if suffix in ('qr','link') else 'other'

def aggregate(d, start, end):
    s = stats(d,start,end)
    ac = acquisition(d,start,end)
    sources = Counter()
    groups = defaultdict(lambda: [0,set(),set()])
    types = dict(qr=0,link=0,other=0)
    def hit(key,uid,sid):
        bucket=groups[key]
        bucket[0]+=1
        bucket[1].add(uid)
        bucket[2].add(sid)
    for sid, ids in enumerate(d['traffic']['groups']):
        for i in ids:
            t,post,uid,src,_,tag=d['rows'][i]
            if not start<=t<end:continue
            sources[src]+=1
            if not tag:continue
            source,medium,campaign,content=tag
            url=d['posts'][post][1]
            kind=placement(content)
            types[kind]+=1
            hit(('utm',url,source,medium,campaign,content,kind),uid,sid)
            hit(('campaigns',url,campaign),uid,sid)
            hit(('platforms',source),uid,sid)
    result=dict(start=start,end=end,complete=s['complete'],
        totals=dict(zip(FIELDS,s['totals'])),sessions=sum(ac['entries'].values()),
        entries=ac['entries'],sources=dict(sources),attributed_views=ac['attributed_views'],
        articles=[dict(title=name,url=url,views=n,visitors=u,repeats=r) for name,n,u,r,url in s['rows']],
        placements=types,utm=[],campaigns=[],platforms=[])
    result['depth']=round(s['totals'][0]/result['sessions'],3) if result['sessions'] else 0
    fields={'utm':('url','source','medium','campaign','content','placement'),
            'campaigns':('url','campaign'),'platforms':('source',)}
    for key,(n,users,sessions) in sorted(groups.items(),key=lambda x:(-x[1][0],x[0])):
        bucket=key[0]
        result[bucket].append(dict(zip(fields[bucket],key[1:]),views=n,
                                   visitors=len(users),sessions=len(sessions)))
    return result

def build(data,v2):
    d=readers(data)
    updated=d['now']
    end=updated+1
    periods={}
    for label,length in WINDOWS.items():
        a=aggregate(d,end-length,end)
        b=aggregate(d,end-2*length,end-length)
        full=a['complete'] and b['complete']
        def delta(x,y):
            return round(100*(x/y-1),1) if full and y else None
        changes={k:delta(a['totals'][k],b['totals'][k]) for k in FIELDS}
        changes.update({k:delta(a[k],b[k]) for k in ('sessions','depth')})
        periods[label]=dict(current=a,previous=b,comparable=full,change_pct=changes)
    rc=v2['rc3']
    seven=periods['7d']['current']
    if list(seven['totals'].values())!=rc['readers']['totals'] or updated!=v2['updated']:
        raise ValueError('Publisher v3 reader snapshot mismatch')
    return dict(version=3,build='2.3.1',site=d['site'],audience='readers',updated=updated,
        utc_offset_seconds=d['shift'],periods=periods,history=rc.get('history'),
        freshness=dict(interval_seconds=INTERVAL,stale_after=updated+2*INTERVAL+120,
                       first_available=d['first'],shlink_index_updated=data.get('index_updated')),
        quality=dict(window='7d',categories=rc['categories'],shlink_filter=rc['shlink_filter'],
                     shlink_matches=v2['rc4']['matches'],technical_counts=rc['technical']['counts']),
        shlink=v2.get('shlink'))
