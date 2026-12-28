"""Operational request evidence. Do not retain IP, URL, UA or arbitrary header values."""
import ipaddress,gzip,re
from collections import Counter,defaultdict
from pathlib import Path
from urllib.parse import parse_qs,unquote
from report import SITE,LINE,stamp
from metrics import SOCIAL

CHROME='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36'
AGENTS={'AnyKey-Publisher/0.8 URL check':'service.publisher',
        'AnyKeyPublisher-LinkChecker/1.0':'service.linkchecker'}
def agent(ua):
    if re.fullmatch(r'AnyKey-Analytics/[0-9]+(?:\.[0-9]+){1,3}',ua):return 'service.analytics'
    return AGENTS.get(ua)

def gateways(path=Path('/geo/shlink-sources.txt')):
    if not path.is_file():return set()
    allowed=set()
    nets=[ipaddress.ip_network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','fc00::/7')]
    for line in path.read_text().splitlines():
        raw=line.split('#')[0].strip()
        if not raw:continue
        addr=ipaddress.ip_address(raw)
        if not any(addr in n for n in nets):raise ValueError('Expected private Shlink source')
        allowed.add(str(addr))
    return allowed

def batches(files,now,allowed,post,alias):
    # Collect only exact UA candidates. The second pass still applies normal exclusions.
    matches=set()
    if not allowed:return matches
    buckets=defaultdict(list)
    for p in files:
        with (gzip.open if p.suffix=='.gz' else open)(p,'rt',errors='replace') as f:
            for lineno,line in enumerate(f):
                if CHROME not in line or not line.endswith('\n'):continue
                match=LINE.match(line)
                if not match:continue
                date,code,method,host,uri,ip,_,ua,ref=match.groups()
                if (ua!=CHROME or ip not in allowed or ref not in ('','-') or method!='GET'
                    or code!='200' or host.lower() not in (SITE,'www.'+SITE)):continue
                path,_,q=uri.partition('?')
                path=unquote(path).rstrip('/')
                if not post.fullmatch(path):continue
                args=parse_qs(q)
                c=args.get('utm_campaign',[''])[0].lower()
                src=args.get('utm_source',[''])[0].lower()
                src=alias.get(src,src)
                if not c or c=='dashboard_test' or src not in SOCIAL:continue
                try:t=int(stamp(date).timestamp())
                except ValueError:continue
                if 0<=now-t<63*86400:buckets[ip,path,c].append((t,src,p,(lineno,line)))
    for group in buckets.values():
        # Mark only events contained in a qualifying rolling interval.
        events=sorted(group)
        sources=Counter()
        left=covered=0
        for j,(t,src,_,_) in enumerate(events):
            sources[src]+=1
            while t-events[left][0]>600:
                old=events[left][1]
                sources[old]-=1
                if not sources[old]:del sources[old]
                left+=1
            if len(sources)>=3:
                matches.update((p,i) for _,_,p,i in events[max(covered,left):j+1])
                covered=j+1
    return matches

def details(events,start,end):
    counts=Counter()
    by_campaign=defaultdict(Counter)
    methods=Counter()
    for t,name,method,status,campaign,article in events:
        if start<=t<end:
            counts[name]+=1
            methods[method+' '+status]+=1
            if campaign:by_campaign[campaign][name+' '+method]+=1
    return dict(counts=dict(counts),methods=dict(methods),campaigns={k:dict(v) for k,v in by_campaign.items()})
