from pathlib import Path
import tempfile,sys,json,time,ipaddress,types
from unittest.mock import patch
sys.path.insert(0,'report')
from dashboard import generate,ready,collect
from report import BASE,sample
from traffic import *
from metrics import publisher
now=int(time.time())
start=now-7*DAY+1
def event(t,src='',post='a',agent=''):
    return (sample(t).replace('utm_source=test',src).replace('https://example.org/?secret=1','-')
            .replace('/zabbix/', '/'+post+'/').replace('Chrome/',agent+' Chrome/'))
with tempfile.TemporaryDirectory() as temp:
    p=Path(temp)
    logs=[event(start-15,'utm_source=yt'),event(start),event(start+1800,'','b'),
          event(start+3601,'utm_campaign=lost'),event(now-200,'utm_source=vk&utm_medium=social&utm_campaign=demo&utm_content=clip_qr','b','Playwright')]
    logs.extend(event(now-i) for i in range(10))
    (p/BASE).write_text(''.join(reversed(logs)))
    d=collect(p,now,p/'titles')
    generate(d,p/'titles',p,p,p/'links','host')
    assert ready(p,p,'host',int(time.time()))
    file=p/'summary-v2.json'
    v=json.loads(file.read_text())
    assert v['entries']==dict(youtube=1,direct=2,vk=1) and v['carried']==1
    assert v['unknown']==dict(entry=2,continuation=11,visitors=1)
    assert v['returning']==1 and not v['lookback_complete']
    assert v['internal']==0 and v['flagged_sessions']==2 and v['utm'][0]['content']=='clip_qr'
    assert v['totals']==publisher(d)['totals'] and v['totals'][0]==14
    assert '192.0.2.' not in file.read_text() and 'Playwright' not in file.read_text()
    assert sum(x['count'] for x in v['transitions'])==10 and v['shlink'] is None
    assert 'UTM без читаемого' in str(d['traffic']['reasons'])
    file.unlink()
    assert not ready(p,p,'host',now)
    clients={(ipaddress.ip_address('8.8.8.8'),'ua'):0}
    assert countries(clients,file)==({},'missing')
    file.touch()
    class Reader:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def get(self,ip):return {'country':{'iso_code':'US'}}
    with patch.dict(sys.modules, maxminddb=types.SimpleNamespace(open_database=lambda path:Reader())):
        assert countries(clients,file)==({0:'US'},'ok')
    assert context([],({},'missing'),{})['groups']==[]
    d['shlink']=dict(updated=now,titles={'a':'title'},items=[['a',50,40]])
    assert extended(d,publisher(d))['shlink']['items'][0]['non_bots']==40
print('2.3 OK: sessions, cross-window source, direct, paths, flags, GeoIP mock, UTM, Shlink, v1/v2')
