import gzip, time, tempfile, json
from pathlib import Path
from collections import Counter
from report.report import parse,ranking,rows,sample,BASE
from links import plan,PLACES
now=int(time.time())
line=sample(now)
assert 'secret' not in parse(line,now)[0] and 'utm_' not in parse(line,now)[0]
assert parse(line.replace('200 200','200 404'),now)[0].split('"')[2].strip()=='404 800'
assert parse(line.replace('Mozilla','curl'),now)[2]==''
assert parse(line.replace('https anykey.blog','https link.anykey.blog'),now)==()
assert not parse(sample(now-8*86400),now)
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/BASE).write_text(line+'broken\n')
    (folder/'proxy-host-3_access.log').write_text(line)
    with gzip.open(folder/(BASE+'.1.gz'),'wt') as f:f.write(sample(now-2*86400))
    stats,rank=Counter(),[Counter(),Counter()]
    assert len(list(rows(folder,now,stats,rank)))==2 and stats['unmatched']==1
    assert [sum(c.values()) for c in rank]==[1,2]
    assert 'zabbix' in ranking(rank,now)
urls=list(plan('https://example.org/post/','sample','demo',PLACES))
assert len({u['customSlug'] for u in urls})==len({u['longUrl'] for u in urls})==18
print('OK: NPM, gzip, host filter, query removal, HTTP errors, top-10, 18 URLs')
