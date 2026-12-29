import sys,json,time,tempfile,datetime as dt
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'report')
from dashboard import collect,generate,ready
from report import BASE,SITE,sample
from bridge import links
from technical import CHROME
from quality import index
now=int(time.time())
gw='10.77.0.99'
def event(t,uri,ip=gw):
    return sample(t).replace('192.0.2.14',ip).replace('Mozilla/5.0 (Linux) Chrome/121.0',CHROME).replace('https://example.org/?secret=1','-').replace('/2024/01/22/zabbix/?utm_source=test',uri)
def url(src,content):
    return '/2024/01/22/zabbix/?utm_source='+src+'&utm_campaign=audit&utm_content='+content
items=[]
def add(t,uri):
    code=str(len(items))
    items.append(dict(shortUrl='https://example.org/'+code,shortCode=code,visitsCount=0,
        longUrl='https://'+SITE+uri,dateCreated=dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()))
events=[]
for j,src in enumerate(['telegram','vk','instagram']*5+['youtube','tiktok']*2):
    uri=url(src,str(j))
    t=now-40000+j*28
    add(t,uri)
    events.append(event(t,uri))
for src,k,age in [('dzen','video_link',5000),('dzen','video_qr',5000),('youtube','shorts_link',1500),('telegram','post_link',500)]:
    uri=url(src,k)
    t=now-age
    add(t,uri)
    if src!='dzen':add(t-32488,uri)
    events.append(event(t,uri))
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    (p/BASE).write_text(''.join(events))
    fake=lambda u,h:dict(shortUrls=dict(pagination=dict(pagesCount=1),data=items))
    info=links('example.org','private',fake)
    path=p/'stats.json'
    path.write_text(json.dumps(info))
    assert len(info['created'])==25 and 'utm_source' not in path.read_text()
    def scan():
        with patch('dashboard.gateways',return_value={gw}),patch('dashboard.index',return_value=index(path)):
            d=collect(p,now,p/'cache')
        d['traffic']['isp']={i:'AS64512 Test' for i in range(50)}
        generate(d,p/'titles',p,p,path,'test')
        assert ready(p,p,'test',int(time.time()))
        return json.loads((p/'summary-v2.json').read_text())
    r=scan()
    assert r['rc4']['matches']=={'both':19,'exact_only':4}
    v3=json.loads((p/'publisher-v3.json').read_text())
    assert v3['periods']['7d']['current']['totals']['views']==0 and not v3['periods']['7d']['current']['utm']
    assert r['rc3']['technical']['counts']=={'service.shlink':23}
    assert r['rc3']['readers']['totals']==[0,0,0,0]
    assert info['created'][0] not in json.dumps(r)+(p/'dashboard.html').read_text()
    with (p/BASE).open('a') as f:
        f.write(event(t,uri)+event(t+1,uri)+event(t,uri+'2'))
        for i in range(17):f.write(event(t+i,uri,'192.0.2.'+str(i+1)))
    r=scan()
    assert r['rc3']['technical']['counts']=={'service.shlink':23,'candidate.shlink':3}
    assert r['rc3']['readers']['totals'][0]==20
    assert r['rc4']['networks'][0]['peak60']==18
    assert json.loads((p/'bot.json').read_text())['seven']['totals'][0]==20
    path.write_text('{}')
    assert index(path)[1] is None
print('RC4 OK · 19+4, repeated destinations, 1:1, time/URL mismatch, reader controls, ASN, Telegram')
