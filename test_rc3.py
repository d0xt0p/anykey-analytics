import sys,shutil,json,time,tempfile,gzip,datetime as dt
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'report')
from dashboard import collect,generate,ready
from report import BASE, sample, ZONE
from filters import identity
from insights import page,history
from metrics import DAY
import geo_update
now=int(time.time())
def event(n,path,ref='-',ua=None,user='14'):
    s=sample(now-n).replace('/2024/01/22/zabbix/?utm_source=test',path).replace('https://example.org/?secret=1',ref)
    if ua:s=s.replace('Mozilla/5.0 (Linux) Chrome/121.0',ua)
    return s.replace('192.0.2.14','192.0.2.'+user)
post='/2026/12/26/test/'
internal='https://anykey.blog/'
assert page('/2026/12',{})=='Архив' and page('/wp-admin',{}) is None
assert identity('SemrushBot/1.2')[0]=='robots' and identity('NewExampleBot/1.0')[1]=='Other · newexamplebot'
with tempfile.TemporaryDirectory() as t:
 p=Path(t)
 log=[event(5200,'/','https://google.com/'),event(5100,'/category/foo/',internal),
      event(5000,post,internal),event(3300,'/tag/test/',internal),event(1700,post.replace('test','other'),internal),
      event(1690,'/?utm_source=vk&utm_campaign=example',user='15'),event(1689,post,internal,user='15'),
      event(1650,post,ua='Googlebot/1.0'),event(1540,post,ua='curl/2'),
      event(4600,'/','https://ya.ru/',user='16'),event(500,post,user='16')]
 log+=[event(i+1,post,user='18') for i in range(10)]
 (p/BASE).write_text(''.join(log))
 d=collect(p,now,p/'titles')
 generate(d,p/'titles',p,p,p/'links','host')
 r=json.loads((p/'summary-v2.json').read_text())
 assert ready(p,p,'host',int(time.time()))
 ac=r['rc3']['acquisition']
 assert ac['entries']=={'google':1,'vk':1,'direct':1},ac
 assert ac['platforms']['vk']==dict(sessions=1,tagged_views=0,visitors=1)
 assert ac['attributed_views']=={'google':2,'vk':1,'direct':1}
 assert ac['campaigns'][0]['sessions']==1 and ac['campaigns'][0]['tagged_views']==0
 assert len(ac['links'])==1 and ac['links'][0]['count']==1
 assert r['totals'][0]==14 and r['rc3']['readers']['totals']==[4,3,0,2]
 assert json.loads((p/'bot.json').read_text())['seven']['totals']==[4,3,0,2]
 assert r['rc3']['automation_pct']==6.25 and '192.0.2.' not in json.dumps(r)
 assert 'secret' not in (p/'dashboard.html').read_text()
 if shutil.which('node'):
    import subprocess
    js=(p/'dashboard.html').read_text().split('<script>')[1].split('</script>')[0]
    stub=Path('test_rc2.py').read_text().split('before="'+chr(34)*2)[1].split(chr(34)*3)[0]
    js=stub+js+'''
go('sessions');
for(const k of ['Главная','Google','Рубрика','Метка'])if(!el('content').innerHTML.includes(k))throw Error(k);
go('robots');if(!el('content').innerHTML.includes('Googlebot'))throw Error('Missing product');
go('overview');if(!el('content').innerHTML.includes('1 из 16'))throw Error('Bot ratio');
go('archive');if(!el('content').innerHTML.includes('365 дней'))throw Error('Archive');
'''
    (p/'ui.js').write_text(js)
    subprocess.run(['node',str(p/'ui.js')],check=True)
 today=dt.datetime.fromtimestamp(now,ZONE).date()
 days={str(today-dt.timedelta(days=i)):[1 if i<=365 else 2,0,0,0,1] for i in range(1,733)}
 (p/'daily-rc3.json').write_text(json.dumps(dict(site=d['site'],shift=d['shift'],days=days)))
 d['first']=now
 h=history(d,p)
 assert len(h['days'])==730 and h['periods']['365']['change_pct']==-50
 assert history(d,p)==h
 import os
 cwd=os.getcwd()
 try:
    os.chdir(p)
    Path('.env').touch()
    Path('compose.yaml').touch()
    for k in ('country','asn'):Path(k+'.mmdb.gz').write_bytes(gzip.compress(k.encode()))
    with patch('subprocess.run') as validate:
        geo_update.install('.')
        assert validate.called and Path('geo/asn.mmdb').read_bytes()==b'asn'
        validate.side_effect=RuntimeError()
        try:geo_update.install('.')
        except RuntimeError:pass
        assert Path('geo/country.mmdb').read_bytes()==b'country'
 finally:os.chdir(cwd)
print('RC3 OK · navigation, source inheritance, UTM, transitions, Telegram, bots, history, geo installer mock')
