import json, tempfile, time, sys, gzip, contextlib, io
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,'report')
from report import BASE, sample
from dashboard import collect,generate,ready
from technical import CHROME,gateways
from filters import summary
from metrics import publisher
import audit_release,geo_update
now=int(time.time())
gw='10.77.0.99'
def event(i,src,ua=CHROME,method='GET',addr=gw,ref='-',camp='audit'):
    return (sample(now-1000+i).replace('192.0.2.14',addr)
       .replace('Mozilla/5.0 (Linux) Chrome/121.0',ua)
       .replace('utm_source=test',f'utm_source={src}&utm_campaign={camp}&utm_content=video_qr')
       .replace('https://example.org/?secret=1',ref).replace(' GET ',f' {method} '))
with tempfile.TemporaryDirectory() as t:
 p=Path(t)
 config=p/'sources'
 config.write_text(gw)
 assert gateways(config)=={gw}
 config.write_text('8.8.8.8')
 try:gateways(config)
 except ValueError:pass
 else:raise AssertionError('No public gateways')
 lines=[]
 for i,s in enumerate(['telegram','vk','instagram']*5+['youtube','tiktok']*2):
    lines+=[event(i*28,s),event(i*28,s,'AnyKey-Publisher/0.8 URL check','HEAD')]
 lines+=[event(520,'telegram','TelegramBot/1.0'),event(523,'youtube',addr='192.0.2.50')]
 (p/BASE).write_text(''.join(lines[15:]))
 with gzip.open(p/(BASE+'.1.gz'),'wt') as f:f.write(''.join(lines[:15]))
 def scan():
    with patch('dashboard.gateways',return_value={gw}):return collect(p,now,p/'no')
 d=scan()
 generate(d,p/'titles',p,p,p/'links','host')
 assert ready(p,p,'host',int(time.time()))
 data=json.loads((p/'summary-v2.json').read_text())
 r=data['rc3']
 assert r['categories']==dict(readers=[1,1],service=[19,1],robots=[1,1],suspect=[0,0]),r['categories']
 assert r['technical']['counts']=={'service.shlink':19,'service.publisher':19,'bot.preview':1}
 assert r['readers']['totals']==data['totals']==[1,1,0,1] and r['readers']['depth']==1
 assert r['acquisition']['platforms']=={'youtube':dict(sessions=1,visitors=1,tagged_views=1)}
 assert json.loads((p/'bot.json').read_text())['seven']['totals']==[1,1,0,1]
 for path in ('dashboard.html','summary-v1.json','summary-v2.json','bot.json'):
    text=(p/path).read_text()
    assert gw not in text and CHROME not in text
 with patch.object(sys,'argv',['audit','audit',str(now-1100),str(now+1)]):
    out=io.StringIO()
    with contextlib.redirect_stdout(out):exec(audit_release.dashboard.replace('/reports/dashboard.html',str(p/'dashboard.html')),{})
    assert 'Shlink matches: 19' in out.getvalue()
 for kwargs in (dict(addr='192.0.2.14'),dict(ua=CHROME+' X'),dict(ref='https://anykey.blog/')):
    (p/BASE).write_text(''.join(event(i,s,**kwargs) for i,s in enumerate(['vk','youtube','telegram'])))
    (p/(BASE+'.1.gz')).unlink(missing_ok=True)
    assert len(scan()['rows'])==3
 (p/BASE).write_text(event(1,'vk')+event(2,'youtube')+event(602,'telegram')+event(3,'vk','AnyKeyPublisher-LinkChecker/1.0','HEAD')+event(4,'vk','AnyKey-Analytics/2.0').replace('/2024/01/22/zabbix/','/wp-json/wp/v2/posts'))
 d=scan()
 assert len(d['rows'])==3
 assert summary(d,publisher(d))['rc3']['technical']['counts']=={'candidate.shlink':3,'service.linkchecker':1,'service.analytics':1}
 def get(args,**kw):
    assert '-4' in args and '--location' in args
    Path(args[args.index('--output')+1]).write_bytes(gzip.compress(b'db'))
    return SimpleNamespace(stdout='200')
 with patch('geo_update.subprocess.run',side_effect=get),contextlib.redirect_stdout(io.StringIO()):
    with geo_update.fetch('country') as src:assert gzip.decompress(src.read())==b'db'
 compile(audit_release.bridge,'bridge','exec')
print('RC3.1 OK · 19 Shlink GET + 19 Publisher HEAD + 1 preview + 1 reader, controls, API, Telegram, Geo mock')
