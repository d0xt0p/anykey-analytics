"""Private Shlink lookup keys and aggregate reader network diagnostics."""
import hashlib,json
from collections import Counter, defaultdict
from pathlib import Path
from report import SITE

def fingerprint(host,uri,stamp):
    return hashlib.sha256(f'{int(stamp)}\n{host.lower()}\n{uri}'.encode()).hexdigest()

def index(path=Path('/links/stats.json')):
    try:
        stats=json.loads(path.read_text())
        if stats.get('index_site')!=SITE:raise ValueError()
        keys=stats['created']
        if not isinstance(keys,list) or not all(isinstance(k,str) and len(k)==64 for k in keys):raise ValueError()
        return Counter(keys),int(stats['updated'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return Counter(),None

def networks(view,start,end):
    ctx=view['traffic']
    nets=defaultdict(list)
    for group in ctx['groups']:
        rows=[view['rows'][i] for i in group if start<=view['rows'][i][0]<end]
        if not rows:continue
        first=view['rows'][group[0]]
        isp=ctx.get('isp',{}).get(first[2])
        if not isp:continue
        nav=ctx.get('paths',{}).get(group[0],[])
        src=nav[0][3] if nav and nav[0][0]==0 else first[3]
        nets[isp].append((rows[0][0],src,rows))
    out=[]
    for isp,items in nets.items():
        items.sort(key=lambda i:i[0])
        left=peak=0
        for j,(t,_,_) in enumerate(items):
            while t-items[left][0]>60:left+=1
            if j-left+1>peak:
                peak=j-left+1
                when=items[left][0]
        sources=Counter(s for _,s,_ in items)
        out.append(dict(network=isp,sessions=len(items),peak60=peak,peak_start=when,
            sources=dict(sources),single=sum(len(r)==1 for _,_,r in items),
            devices=dict(Counter(r[0][4] for _,_,r in items)),
            articles=len({i[1] for _,_,rows in items for i in rows})))
    return sorted(out,key=lambda a:(-a['sessions'],a['network']))[:50]

def aggregate(data,view,start,end):
    counts=Counter()
    campaigns=defaultdict(Counter)
    for t,c,k in data.get('evidence',[]):
        if start<=t<end:
            counts[k]+=1
            campaigns[c][k]+=1
    return dict(index_updated=data.get('index_updated'),matches=dict(counts),
                campaigns=dict(campaigns),networks=networks(view,start,end))
