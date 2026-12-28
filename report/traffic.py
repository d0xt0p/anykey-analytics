"""Session context is local to one snapshot. Never export client IDs via the API."""
import re
from collections import Counter, defaultdict
from pathlib import Path

GAP = 1800
DAY = 86400
EXTRA = re.compile(r'playwright|puppeteer|selenium|prerender|pagespeed|pingdom|uptimerobot|'
                   r'siteimprove|node-fetch|axios/|postmanruntime|httpclient|bytespider|'
                   r'archive\.org_bot|feedly|rssreader|datadogsynthetics|gtmetrix', re.I)


def countries(clients, path=Path('/geo/country.mmdb')):
    """One local lookup per client. Missing or broken databases never interrupt reports."""
    if not path.is_file():
        return {}, 'missing'
    try:
        import maxminddb
        codes = {}
        with maxminddb.open_database(str(path)) as db:
            for (addr, _), uid in clients.items():
                if addr.is_global:
                    record = db.get(str(addr)) or {}
                    code = (record.get('country') or {}).get('iso_code', '')
                    if re.fullmatch('[A-Z]{2}', code):
                        codes[uid] = code
        return codes, 'ok'
    except Exception as exc:
        print('GeoIP:', type(exc).__name__, flush=True)
        return {}, 'error'


def context(rows, geo, signals):
    # Stable sort preserves log order for events in the same second.
    groups, last = [], {}
    for idx, row in sorted(enumerate(rows), key=lambda x:x[1][0]):
        t, _, user = row[:3]
        if user not in last or t-last[user][0] > GAP:
            groups.append([])
            group = groups[-1]
        else:
            group = last[user][1]
        group.append(idx)
        last[user] = t, group
    return dict(groups=groups, countries=geo[0], geo=geo[1], signals=signals)


def extended(data, api):
    start, end = api['start'], api['end']
    rows = data['rows']
    ctx = data.get('traffic') or context(rows, ({}, 'missing'), {})
    sources, entries, paths, direct, regions = (Counter() for _ in range(5))
    campaigns, by_article = Counter(), Counter()
    seen, people, unknown_people = set(), set(), set()
    flagged = sessions = carried = internal = 0
    for group in ctx['groups']:
        active = []
        for i in group:
            t, post, user, src, device, tag = rows[i]
            if start-30*DAY <= t < start:
                seen.add(user)
            if not start <= t < end:
                continue
            active.append(i)
            people.add(user)
            sources[src] += 1
            by_article[post,src] += 1
            regions[ctx['countries'].get(user,'??')] += 1
            internal += src == 'internal' and not tag
            if tag:
                campaigns[(post,*tag)] += 1
            if src == 'direct' and not tag:
                unknown_people.add(user)
                direct['entry' if i==group[0] else 'continuation'] += 1
        if not active:
            continue
        sessions += 1
        first = rows[group[0]]
        carried += first[0] < start
        entries[first[3]] += 1
        for a,b in zip(active,active[1:]):
            paths[rows[a][1], rows[b][1]] += 1
        if any(i in ctx['signals'] for i in active) or any(
                rows[b][0]-rows[a][0] <= 60 for a,b in zip(active,active[9:])):
            flagged += 1
    url = lambda i:data['posts'][i][1]
    result = dict(api, version=2, sources=dict(sources), entries=dict(entries),
                  sessions=sessions, carried=carried, internal=internal,
                  depth=round(sum(sources.values())/sessions, 3) if sessions else 0,
                  returning=len(people & seen), first_seen=len(people-seen),
                  lookback_days=30, lookback_complete=data['first']<=start-30*DAY,
                  unknown=dict(entry=direct['entry'],continuation=direct['continuation'],
                               visitors=len(unknown_people)), flagged_sessions=flagged,
                  geo=ctx['geo'], countries=dict(regions),
                  article_sources=[dict(url=url(p), source=s, views=n)
                                   for (p,s),n in by_article.most_common()],
                  transitions=[dict(origin=url(a),target=url(b),count=n)
                               for (a,b),n in paths.most_common(50)],
                  utm=[dict(url=url(p),source=s,medium=m,campaign=c,content=k,views=n)
                       for (p,s,m,c,k),n in campaigns.most_common()],shlink=None)
    sh = data.get('shlink')
    if sh:
        result['shlink'] = dict(scope='lifetime', updated=sh['updated'],
            items=[dict(code=k, total=n, non_bots=v, title=sh['titles'].get(k),
                        url=sh.get('articles',{}).get(k)) for k,n,v in sh['items']])
    return result
