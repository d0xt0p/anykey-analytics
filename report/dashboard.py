import os,sys,datetime as dt,json,re,gzip,ipaddress,base64,time
from pathlib import Path
from collections import Counter,defaultdict
from urllib.parse import urlsplit,unquote,parse_qs,quote
from traffic import countries, context, EXTRA
from technical import agent,batches,gateways,CHROME
from quality import fingerprint,index
from insights import readers,connect,page,history
from filters import identity, attach, merged, hosting, summary as summary_rc2
from report import BASE,LINE,ZONE,SITE,stamp,AUTO

ROOT=Path(__file__).parent
DAY=86400
WINDOWS={1:24,7:28,30:30}
POST=re.compile(r'^/\d{4}/\d{2}/\d{2}/[^/]+/?$')
ALIASES={'yt':'youtube','tg':'telegram','vkontakte':'vk','ig':'instagram','tt':'tiktok','zen':'dzen','t.me':'telegram','youtu.be':'youtube'}
DOMAINS={'google.com':'google','google.ru':'google','yandex.ru':'yandex','ya.ru':'yandex','yandex.com':'yandex','vk.com':'vk','vk.ru':'vk','youtube.com':'youtube','telegram.org':'telegram','instagram.com':'instagram','dzen.ru':'dzen','tiktok.com':'tiktok','t.me':'telegram','youtu.be':'youtube'}
def source(ref,utm):
    if utm:return ALIASES.get(utm,utm)
    try:domain=urlsplit(ref).hostname
    except ValueError:domain=None
    if not domain:return 'direct'
    if domain in (SITE,'www.'+SITE):return 'internal'
    for k,v in DOMAINS.items():
        if domain==k or domain.endswith('.'+k):return v
    return domain[:90]

DOMAINS.update({'bing.com':'bing','duckduckgo.com':'duckduckgo','search.yahoo.com':'yahoo','go.mail.ru':'mail','facebook.com':'facebook','ok.ru':'ok','x.com':'twitter','twitter.com':'twitter','reddit.com':'reddit','linkedin.com':'linkedin','rutube.ru':'rutube'})
def owner_hits(folder):
    hits=Counter()
    for path in folder.glob('anykey-owner.log*'):
        if path.is_symlink() or not path.is_file():continue
        with (gzip.open if path.suffix=='.gz' else open)(path,'rt',errors='replace') as f:
            for line in f:
                parts=line.rstrip('\n').split('|',2)
                if len(parts)==3:hits[tuple(parts)]+=1
    return hits

def netlist(s):
    return [ipaddress.ip_network(x.strip(),strict=False) for x in s.split(',') if x.strip()]

def blank(n):
    return dict(count=0,users=set(),chart=[0]*n,posts=defaultdict(set),hits=Counter(),src=Counter(),devices=Counter(),tags=Counter(),excluded=0)
def collect(folder,now,cache,exclude=''):
    extras=[]
    technical=[]
    nav=[]
    providers={}
    shift=int(ZONE.utcoffset(None).total_seconds())
    observed=set()
    signals={}
    reasons={}
    owners=owner_hits(folder)
    rows,clients,posts,ignored=[],{},{},[]
    networks=netlist(exclude)
    buckets={d:[blank(n),blank(n)] for d,n in WINDOWS.items()}
    files=[f for f in folder.glob(BASE+'*') if re.fullmatch(re.escape(BASE)+r'(?:[.-][0-9.-]+)?(?:\.gz)?',f.name) and not f.is_symlink() and f.is_file()]
    if folder/BASE not in files: raise RuntimeError('No current log')
    earliest=now
    unmatched=0
    allowed=gateways()
    lookup,index_updated=index()
    evidence=[]
    matches=batches(files,now,allowed,POST,ALIASES)
    for p in files:
        with (gzip.open if p.suffix=='.gz' else open)(p,'rt',errors='replace') as f:
            for lineno,raw in enumerate(f):
                if not raw.endswith('\n'):continue
                match=LINE.match(raw)
                if not match:
                    unmatched+=1
                    continue
                date,code,method,host,uri,ip,size,ua,ref=match.groups()
                if host.lower() not in (SITE,'www.'+SITE):continue
                try:t=stamp(date).timestamp()
                except ValueError:
                    unmatched+=1
                    continue
                earliest=min(earliest,t)
                observed.add(int(t)-(int(t)+shift)%DAY)
                age=now-t
                if age<0 or age>=63*DAY or method not in ('HEAD','GET'):continue
                path,_,q=uri.partition('?')
                service=agent(ua)
                if service or ua==CHROME:
                    campaign=re.sub('[^a-z0-9_.-]','_',parse_qs(q).get('utm_campaign',[''])[0].lower()[:64])
                    article=bool(POST.fullmatch(unquote(path).rstrip('/')))
                    if (ua==CHROME and ip in allowed and ref in ('','-') and article
                         and code=='200' and method=='GET' and campaign):
                        batch=(p,(lineno,raw)) in matches
                        token=fingerprint(host,uri,t)
                        exact=lookup[token]>0
                        if exact:lookup[token]-=1
                        if exact or batch:
                            service='service.shlink'
                            evidence.append([int(t),campaign,'both' if exact and batch else ('exact_only' if exact else 'batch_only')])
                        else:technical.append([int(t),'candidate.shlink',method,code,campaign,article])
                    if service:technical.append([int(t),service,method,code,campaign,article])
                if code!='200' or method!='GET':continue
                key=(date,ip,path)
                owner=owners[key]>0
                if owner:owners[key]-=1
                path=unquote(path).rstrip('/')
                is_post=POST.fullmatch(path)
                landing=None if is_post else page(path,parse_qs(q,keep_blank_values=True))
                if not (is_post or landing):continue
                kind=('service',service) if service else identity(ua)
                if kind and kind[0]=='robots' and kind[1].startswith('Preview · '):
                    campaign=re.sub('[^a-z0-9_.-]','_',parse_qs(q).get('utm_campaign',[''])[0].lower()[:64])
                    technical.append([int(t),'bot.preview',method,code,campaign,bool(is_post)])
                try:address=ipaddress.ip_address(ip)
                except ValueError:continue
                args=parse_qs(q)
                def param(k):
                    return re.sub('[^a-z0-9_.-]','_',args.get('utm_'+k,[''])[0].lower()[:64])
                utm=param('source')
                skip=owner or utm=='test' or param('campaign')=='dashboard_test' or any(address in net for net in networks)
                src=source(ref,utm)
                device=next((k for k in ['Android','iPhone','iPad','Windows','Macintosh','Linux'] if k in ua),'Прочие')
                # A process-local identity, never written to disk.
                uid=clients.setdefault((address,ua),len(clients))
                if landing:
                    if not kind and not skip:
                        tag=[src,param('medium'),param('campaign'),param('content')] if utm else None
                        nav.append((int(t),uid,len(rows),landing,src,tag))
                    continue
                if kind:
                    if not skip:
                        idx=posts.setdefault(path,len(posts))
                        tag=[src,param('medium'),param('campaign'),param('content')] if utm else None
                        extras.append(([int(t),idx,uid,src,device,tag],kind))
                    continue
                if skip:ignored.append([int(t),int(owner)])
                else:
                    idx=posts.setdefault(path,len(posts))
                    if src=='direct' and not utm:
                        if ref not in ('','-'):reasons[len(rows)]='Referer без домена'
                        elif any(k.lower().startswith('utm_') for k in args):reasons[len(rows)]='UTM без читаемого utm_source'
                    if EXTRA.search(ua):signals[len(rows)]='ua'
                    rows.append([int(t),idx,uid,src,device,[src,param('medium'),param('campaign'),param('content')] if utm else None])
                for d,n in WINDOWS.items():
                    length=d*DAY
                    if age>=length*2:continue
                    b=buckets[d][int(age>=length)]
                    if skip:
                        b['excluded']+=1
                        continue
                    b['users'].add(uid)
                    b['count']+=1
                    b['chart'][n-1-int((age%length)*n/length)]+=1
                    b['posts'][path].add(uid)
                    b['hits'][path]+=1
                    b['src'][src]+=1
                    b['devices'][device]+=1
                    if utm:b['tags'][(src,param('medium'),param('campaign'),param('content'))]+=1
    try:titles=json.loads(cache.read_text())
    except (OSError,ValueError):titles={}
    def label(t):return dt.datetime.fromtimestamp(t,ZONE).strftime('%d.%m %H:%M')
    result=dict(site=SITE,updated=label(now),offset=ZONE.tzname(None),oldest=label(earliest),bad=unmatched,filter=bool(networks),titles=len(titles),windows={})
    result.update(technical=technical,evidence=evidence,index_updated=index_updated)
    result['shlink_filter']=bool(allowed)
    result["_observed"]=sorted(observed)
    result["traffic"]=context(rows,countries(clients),signals)
    result['traffic']['reasons']=reasons
    result.update(now=now,first=max(earliest,now-63*DAY),shift=int(ZONE.utcoffset(None).total_seconds()),rows=rows,ignored=ignored,
                  posts=[[titles.get(path) or path.split('/')[-1].replace('-',' ').capitalize(),'https://'+SITE+quote(path,safe='/')+'/'] for path in posts])
    for d,(a,b) in buckets.items():
        def stats(x):
            return [x['count'],len(x['users']),x['count']-sum(map(len,x['posts'].values())),len(x['hits'])]
        articles=[]
        for path in sorted(a['hits'].keys()|b['hits'].keys(),key=lambda k:(-a['hits'][k],-b['hits'][k],k)):
            name=titles.get(path) or path.split('/')[-1].replace('-',' ').capitalize()
            articles.append([name,'https://'+SITE+quote(path,safe='/')+'/',a['hits'][path],len(a['posts'][path]),b['hits'][path]])
        length=d*DAY
        n=WINDOWS[d]
        result['windows'][d]=dict(current=stats(a),previous=stats(b),chart=a['chart'],prior=b['chart'],labels=[label(now-length+i*length/n) for i in range(n)],since=label(now-length),prevSince=label(now-2*length),complete=now-earliest>=length,compare=now-earliest>=2*length,articles=articles,src=a['src'].most_common(100),devices=a['devices'].most_common(),tags=[[*k,v] for k,v in a['tags'].most_common(100)],excluded=a['excluded'])
    connect(result['traffic'],rows,nav)
    attach(result,extras,hosting(clients,providers=providers))
    result['traffic']['isp']=providers
    return result

def publish(data,out):
    if 'rc2' in data:data=merged(data)
    data={k:v for k,v in data.items() if k not in ('windows','_observed')}
    content=(ROOT/'dashboard.html').read_text().replace('@@ANY@@',base64.b64encode((ROOT/'any.webp').read_bytes()).decode()).replace('@@DATA@@',json.dumps(data,ensure_ascii=False).replace('<','\\u003c'))
    tmp=out/'dashboard.tmp'
    tmp.write_text(content)
    tmp.chmod(0o644)
    tmp.replace(out/'dashboard.html')

from publisher_v3 import build as build_v3

def ready(out,weekly,host,now):
    try:
        mark=json.loads((weekly/'ready.json').read_text())
        if mark.get("build")!="2.3.1" or mark['host']!=host or not 0<=now-mark['completed']<int(os.getenv('INTERVAL','900'))*2+120:
            return False
        for path,key in ((out/'publisher-v3.json','api3'),(out/'summary-v2.json','api2'),(out/'dashboard.html','html'),(out/'summary-v1.json','api'),(weekly/'bot.json','bot')):
            st=path.stat()
            if not st.st_size or st.st_mtime_ns!=mark[key]:return False
        api=json.loads((out/'summary-v1.json').read_text())
        bot=json.loads((weekly/'bot.json').read_text())
        v2=json.loads((out/'summary-v2.json').read_text())
        v3=json.loads((out/'publisher-v3.json').read_text())
        if (v3['version']!=3 or v3['audience']!='readers' or v3['updated']!=api['updated']
            or [v3['periods']['7d']['current']['totals'][k] for k in ('views','visitors','repeats','articles')]!=bot['seven']['totals']):return False
        return (v2['version']==2 and v2['updated']==api['updated'] and v2['totals']==api['totals'] and api['version']==1 and api['updated']==bot['updated']==mark['updated']
                and v2.get('rc3',{}).get('policy')=='rc3' and v2['rc3']['readers']['totals']==bot['seven']['totals'] and len(api['rows'])==api['totals'][3]
                and sum(r[1] for r in api['rows'])==api['totals'][0])
    except (OSError,ValueError,TypeError,KeyError,IndexError):return False

def generate(data,cache,out,weekly,links,host):
    from bridge import summary,save
    from metrics import publish22
    save(weekly/'latest.json',summary(readers(data)))
    publish22(data,cache,out,weekly,links)
    from metrics import publisher
    v2=summary_rc2(data,publisher(data))
    data['archive']=history(data,weekly)
    v2['rc3']['history']=data['archive']
    save(out/'publisher-v3.json',build_v3(data,v2),mode=0o644)
    save(out/"summary-v2.json",v2,mode=0o644)
    publish(data,out)
    save(weekly/'ready.json',dict(build='2.3.1',host=host,completed=int(time.time()),updated=data['now'],
        api3=(out/'publisher-v3.json').stat().st_mtime_ns,api2=(out/'summary-v2.json').stat().st_mtime_ns,html=(out/'dashboard.html').stat().st_mtime_ns,api=(out/'summary-v1.json').stat().st_mtime_ns,
        bot=(weekly/'bot.json').stat().st_mtime_ns))

if __name__=='__main__':
    import socket
    from report import INTERVAL
    cache=Path('/cache/titles.json')
    out,weekly=Path('/reports'),Path('/weekly')
    host=socket.gethostname()
    if '--ready' in sys.argv:
        sys.exit(0 if ready(out,weekly,host,time.time()) else 1)
    if '--check' in sys.argv:
        from metrics import snapshot,publisher
        from bot import chart
        data=collect(Path('/logs'),int(time.time()),cache,os.getenv('EXCLUDE_IPS',''))
        bot=snapshot(readers(data))
        api=publisher(data)
        if summary_rc2(data,api)['rc3']['readers']['totals']!=bot['seven']['totals'] or not chart(bot['seven']).startswith(b'\x89PNG'):
            sys.exit('Preflight failed')
        json.dumps([api,summary_rc2(data,api),build_v3(data,summary_rc2(data,api)),bot],allow_nan=False)
        print('Preflight OK: logs, API v1/v2/v3, bot and PNG')
        sys.exit(0)
    while True:
        try:
            for _ in range(10):
                if cache.is_file():break
                time.sleep(1)
            data=collect(Path('/logs'),int(time.time()),cache,os.getenv('EXCLUDE_IPS',''))
            generate(data,cache,out,weekly,Path('/links/stats.json'),host)
            print('Dashboard OK',data['updated'],'titles',data['titles'],'unmatched',data['bad'],flush=True)
        except Exception as e:
            print('Dashboard error',type(e).__name__,str(e)[:160],flush=True)
            time.sleep(20)
            continue
        time.sleep(INTERVAL)
