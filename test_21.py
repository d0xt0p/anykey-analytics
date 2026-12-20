from test_dashboard import *
import test_dashboard
from bridge import links,summary,deliver,save
from urllib.parse import urlsplit
from datetime import datetime
now=int(datetime(2026,12,21,9,10,tzinfo=ZONE).timestamp())
test_dashboard.now=now
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/BASE).write_text(event(DAY)+event(DAY*2)+event(DAY*2)+event(10))
    date=event(DAY).split(']')[0][1:]
    with gzip.open(folder/'anykey-owner.log.1.gz','wt') as f:
        f.write(date+'|192.0.2.14|/2024/01/22/zabbix/\n')
    d=collect(folder,now,folder/'cache')
    # event() in test_dashboard uses its own module clock.
    assert len(d['rows'])==3 and len(d['ignored'])==1
    assert 'secret=' not in json.dumps(d)
    d.update(now=now,first=now-20*DAY)
    for r in d['rows']:r[0]=now-DAY
    msg=summary(d)
    assert 'Просмотры статей: 3' in msg['text'] and msg['week']=='2026-12-14'
    save(folder/'week',msg)
    sent=[]
    def mock(url,h,b):
        sent.append(b)
        return {'ok':True}
    for t in (now-3600,now,now+60):
        deliver(dict(token='1:test',chat='123'),t,mock,folder,folder/'week')
    assert len(sent)==1
def fake(url,h):
    n=url.split('page=')[1][0]
    return {'shortUrls':{'pagination':{'pagesCount':2},'data':[dict(shortUrl='https://example.net/'+n,shortCode=n,visitsSummary={'total':int(n),'nonBots':1},longUrl='private')]}}
assert links('example.net','test',fake)['items']==[['2',2,1],['1',1,1]]
print('2.1 OK')
