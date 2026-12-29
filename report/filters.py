"""Non-destructive, versioned classification of complete article sessions."""
import ipaddress
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from traffic import context, extended
from metrics import SOCIAL, publisher
from report import AUTO
from technical import details
from quality import aggregate
from insights import readers, acquisition

KINDS = ('readers', 'suspect', 'robots', 'service')
ROBOTS = {
    'SEO': 'SemrushBot SemrushBot-SA AhrefsBot AhrefsSiteAudit MJ12bot DotBot BLEXBot PetalSearch DataForSeoBot SEOkicks SiteAuditBot SeznamBot trendictionbot MegaIndex.ru serpstatbot Barkrowler ZoominfoBot',
    'Archive': 'ia_archiver archive.org_bot',
    'AI': 'Meta-ExternalAgent Meta-ExternalFetcher cohere-ai DuckAssistBot YouBot ImagesiftBot Timpibot Diffbot AI2Bot GPTBot OAI-SearchBot ChatGPT-User ClaudeBot Claude-User Claude-SearchBot Claude-Agent anthropic-ai PerplexityBot Perplexity-User CCBot Bytespider Amazonbot Applebot-Extended',
    'Search': 'YandexAccessibilityBot YandexRenderResourcesBot YandexWebmaster YandexFavicons YandexVideo Googlebot-Image AdsBot-Google Mail.RU_Bot Sogou Googlebot GoogleOther Google-InspectionTool YandexBot YandexImages YandexMobileBot bingbot BingPreview DuckDuckBot Slurp Baiduspider Applebot PetalBot',
    'Preview': 'Pinterestbot redditbot SkypeUriPreview Viber WhatsApp TelegramBot Twitterbot facebookexternalhit WhatsApp Slackbot Discordbot LinkedInBot vkShare Facebot',
}
# Display only constant labels. Never put the original user-agent in a report.
TOKENS = {token.lower():(kind,token) for kind,words in ROBOTS.items() for token in words.split()}
BOT = re.compile(r'(?<![a-z0-9])('+'|'.join(sorted(TOKENS,key=len,reverse=True))+r')(?![a-z0-9])',re.I)
TECH = re.compile(r'curl/|wget/|python-requests|python-urllib|go-http-client|zabbix|lighthouse|phantomjs|monitor|postmanruntime|httpclient|axios/|node-fetch',re.I)


def identity(ua):
    if re.search(r'\bAnyKeyPublisher-LinkChecker(?:/|\b)',ua,re.I):
        return 'service','Publisher'
    hit = BOT.search(ua)
    if hit:
        family, name = TOKENS[hit[1].lower()]
        return 'robots',family+' · '+name
    if AUTO.search(ua) and not TECH.search(ua):
        # Expose only a short public-looking product token. No free-form UA or version.
        match=re.search(r'(?<![A-Za-z0-9._-])([A-Za-z]{2,24}(?:Bot|Crawler|Spider|Preview|Scanner))(?=/|[ ;)]|$)',ua,re.I)
        if match:return 'robots','Other · '+match[1].lower()
        for word in ('crawler','spider','headless','scanner','preview','bot'):
            if word in ua.lower():return 'robots','Другие · '+word
    if TECH.search(ua):
        return 'service','HTTP-инструменты'
    if AUTO.search(ua):
        return 'robots','Другие роботы'
    if 'Mozilla/' not in ua:
        return 'service','Неопознанный клиент'
    return None


def hosting(clients, folder=Path('/geo'),providers=None):
    # Optional local CIDR/ASN lists override the small built-in provider hint set.
    known = {24940,16276,14061,63949,20473,16509,14618,8075,396982}
    hints = {}
    networks = []
    state = 'missing'
    cfg = folder/'hosting.txt'
    if cfg.is_file():
        try:
            for line in cfg.read_text().splitlines():
                line = line.split('#')[0].strip().upper()
                if line.startswith('AS'):
                    known.add(int(line[2:]))
                elif line:
                    networks.append(ipaddress.ip_network(line,strict=False))
            state = 'list'
        except (ValueError,OSError):
            return {}, 'list_error'
    for (ip,_),uid in clients.items():
        if any(ip in net for net in networks):
            hints[uid] = 'CIDR'
    mmdb = folder/'asn.mmdb'
    if not mmdb.is_file():
        return hints,state
    try:
        import maxminddb
        with maxminddb.open_database(str(mmdb)) as reader:
            for (addr,_),uid in clients.items():
                if addr.is_global:
                    record = reader.get(str(addr)) or {}
                    number = record.get('autonomous_system_number')
                    if providers is not None and type(number) is int:
                        org=str(record.get('autonomous_system_organization') or '')[:90]
                        providers[uid]=('AS'+str(number)+' '+org).strip()
                    if number in known:
                        hints[uid]='AS'+str(number)
        return hints,'ok'
    except Exception as exc:
        print('ASN:',type(exc).__name__,flush=True)
        return hints,'error'


def distinct_window(pairs, seconds, minimum):
    queue, counts = deque(),Counter()
    for stamp, value in pairs:
        queue.append((stamp,value))
        counts[value]+=1
        while stamp-queue[0][0]>seconds:
            old=queue.popleft()[1]
            counts[old]-=1
            if not counts[old]:
                del counts[old]
        if len(counts)>=minimum:
            return True
    return False


def classify(rows, group, signals, catalog, host):
    seq=[rows[i] for i in group]
    flags=[]
    if any(i in signals for i in group):
        flags.append('ua')
    if any(b[0]-a[0]<=60 for a,b in zip(seq,seq[9:])):
        flags.append('burst')
    if distinct_window(((r[0],r[1]) for r in seq),5,5):
        flags.append('fast')
    campaigns=defaultdict(list)
    for t,p,_,src,_,tag in seq:
        if tag and src in SOCIAL:
            campaigns[p].append((t,src))
    if any(distinct_window(events,600,3) for events in campaigns.values()):
        flags.append('multi')
    # A majority without repetition is a hint, not grounds for exclusion.
    hints=[]
    run=set()
    left=0
    for j,r in enumerate(seq):
        while r[1] in run:
            run.remove(seq[left][1])
            left+=1
        run.add(r[1])
        if len(run)>=5 and 2*len(run)>catalog:
            hints.append('sweep')
            break
    if host:
        hints.append(host)
    return ('suspect' if flags else 'readers', flags, hints)


def attach(data, extras, network):
    rows=data['rows']
    ctx=data['traffic']
    hints,state=network
    total=len(data['posts'])
    labels=[classify(rows,g,ctx['signals'],total,hints.get(rows[g[0]][2]))
            for g in ctx['groups']]
    extra_rows=[r for r,_ in extras]
    keyed=[(r[0],r[1],(r[2],kind)) for r,kind in extras]
    tail=context(keyed,({},'missing'),{})['groups']
    extra_labels=[]
    for group in tail:
        kind,reason=extras[group[0]][1]
        host=hints.get(extra_rows[group[0]][2])
        extra_labels.append((kind,[reason],[host] if host else []))
    data['rc2']=dict(labels=labels+extra_labels,asn=state,extra=extra_rows,
                     groups=[[len(rows)+i for i in g] for g in tail])


def merged(data):
    rc=data['rc2']
    return dict(data,rows=data['rows']+rc['extra'],
                traffic=dict(data['traffic'],groups=data['traffic']['groups']+rc['groups']),
                rc2=dict(labels=rc['labels'],asn=rc['asn']))


def summary(data, api):
    result=extended(data,api)
    if 'rc2' not in data:
        result['rc3']=dict(policy='rc3',readers=dict(result))
        return result
    full=merged(data)
    start,end=api['start'],api['end']
    counts={k:[0,0] for k in KINDS}
    reasons=Counter()
    robots=Counter()
    for g,(kind,flags,hints) in zip(full['traffic']['groups'],full['rc2']['labels']):
        events=[full['rows'][i] for i in g]
        now=sum(start<=r[0]<end for r in events)
        if now:
            counts[kind][0]+=now
            counts[kind][1]+=1
            reasons.update(flags)
            if kind=='robots':robots[flags[0]]+=now
    view=readers(data)
    view.pop('shlink',None)
    clean=extended(view,publisher(view))
    clean.pop('shlink',None)
    result['rc4']=aggregate(data,view,start,end)
    result['flagged_sessions']=counts['suspect'][1]
    total=sum(v[0] for v in counts.values())
    result['rc3']=dict(policy='rc3',build='2.3.1',technical=details(data.get('technical',[]),start,end),
         shlink_filter=data.get('shlink_filter',False),readers=clean,acquisition=acquisition(view,start,end),
         categories=counts,robot_requests=dict(robots),automation_pct=round(100*counts['robots'][0]/total,2) if total else None,
         attribution='IP Geolocation by DB-IP · https://db-ip.com/ · CC BY 4.0' if full['rc2']['asn']=='ok' or data['traffic']['geo']=='ok' else None)
    result['rc2']=dict(policy='2.3-rc2',asn=full['rc2']['asn'],categories=counts,
                       session_reasons=dict(reasons), readers=clean)
    return result
