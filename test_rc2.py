"""Offline RC2 integration checks. Optional Node checks of the inline dashboard."""
import sys, tempfile, time, json, shutil, subprocess, ipaddress, types
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,'report')
from dashboard import collect, generate, ready
from report import BASE, sample
from filters import hosting, identity, distinct_window

now=int(time.time())
def event(client,t,slug,source='',ua='Mozilla/5.0 Firefox/138.0'):
    line=sample(now-1000+t).replace('192.0.2.14','192.0.2.'+str(client))
    line=line.replace('/zabbix/', '/'+slug+'/').replace('utm_source=test', 'utm_source='+source)
    return line.replace('Mozilla/5.0 (Linux) Chrome/121.0',ua).replace('https://example.org/?secret=1','-')

assert identity('Mozilla/5.0 (compatible; Googlebot/2.1)')==('robots','Search · Googlebot')
assert identity('AnyKeyPublisher-LinkChecker/1.0')==('service','Publisher')
assert identity('Mozilla/5.0 Claude-User/1.0')==('robots','AI · Claude-User')
assert identity('curl/8.14.1')[0]=='service'
assert not distinct_window([(0,1),(3,2),(601,3)],600,3)
assert not distinct_window([(0,1),(2,2),(4,2)],600,3)
assert distinct_window([(0,1),(2,2),(600,3)],600,3)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    # Model 11 observed bursts using synthetic clients, plus control sessions.
    lines=[]
    numbers=[11,11,56,10,19,19,19,19,10,19,10]
    periods=[1,2,59,20,2,1,2,6,21,515,0]
    for client,(count,duration) in enumerate(zip(numbers,periods),1):
        for j in range(count):
            if client==10:
                src=(['telegram','vk','instagram']*5+['youtube','tiktok']*2)[j]
                lines.append(event(client,j if j<18 else 515,'post',src))
            else:
                lines.append(event(client,int(j*duration/(count-1)),str(j%18 if client==3 else j)))
    # Same client, earlier independent session.
    lines.append(event(1,-3100,'return'))
    for i in range(337):
        lines.append(event(30,-300000+i*800,'ordinary'))
    (p/BASE).write_text(''.join(reversed(lines)))
    d=collect(p,now,p/'no')
    from metrics import publisher
    from filters import summary
    test=summary(d,publisher(d))['rc2']
    assert test['categories']['suspect']==[203,11] and test['readers']['totals'][0]==338
    assert test['session_reasons']['multi']==1
    assert any(r[0]=='readers' and 'sweep' not in r[2] for r in d['rc2']['labels'])
    lines=[event(1,i,'p'+str(i)) for i in range(5)]
    lines+=[event(2,i*30,'p'+str(i)) for i in range(5)]
    lines+=[event(3,i*270,'p1',s) for i,s in enumerate(['vk','youtube','telegram'])]
    lines+=[event(4,i*20,'p1',s) for i,s in enumerate(['vk','vk','instagram'])]
    lines+=[event(1,-4000,'p2'),event(5,-604800,'p2')]
    for j,ua in enumerate(['GPTBot/1.2','Mozilla/5.0 YandexBot','curl/8.1','AnyKeyPublisher-LinkChecker/1.0','Mozilla/5.0 ClaudeBot']):
        lines.append(event(j+10,1,'p1','vk',ua))
    lines += [event(6,0,'p1','test'),event(7,0,'p1','vk','curl').replace('200 200','200 404')]
    (p/BASE).write_text(''.join(lines))
    (p/'hosting.txt').write_text('192.0.2.2/32\nAS70000\n')
    assert hosting({(ipaddress.ip_address('192.0.2.2'),'x'):0},p)==({0:'CIDR'},'list')
    (p/'asn.mmdb').touch()
    class Reader:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def get(self,ip):return {'autonomous_system_number':70000}
    with patch.dict(sys.modules,maxminddb=types.SimpleNamespace(open_database=lambda path:Reader())):
        assert hosting({(ipaddress.ip_address('8.8.8.8'),'x'):0},p)==({0:'AS70000'},'ok')
    with patch('dashboard.hosting',return_value=({1:'CIDR'},'list')):
        d=collect(p,now,p/'no')
    assert any(k=='readers' and 'sweep' in h and 'CIDR' in h for k,f,h in d['rc2']['labels'])
    generate(d,p/'titles',p,p,p/'links','host')
    assert ready(p,p,'host',int(time.time()))
    f=json.loads((p/'summary-v2.json').read_text())['rc2']
    assert f['categories']==dict(readers=[9,3],suspect=[8,2],robots=[3,3],service=[2,2]),f
    assert f['session_reasons']['fast']==1 and f['session_reasons']['multi']==1
    assert f['readers']['totals'][0]==9 and f['readers']['sources']['vk']==2
    html=(p/'dashboard.html').read_text()
    assert '192.0.2.' not in html and 'Mozilla/5.0 Firefox' not in html
    if shutil.which('node'):
        js=html.split('<script>')[1].split('</script>')[0]
        before="""
const location={pathname:'/',protocol:'file:'},window={scrollTo(){}};
const elements={},document={getElementById(id){if(['chart','rank','query','link-search','all'].includes(id))return null;return elements[id]??={style:{}}},body:{classList:{toggle(){}}}};
"""
        after="""
for (const [k,n] of Object.entries({all:22,readers:9,suspect:8,robots:3,service:2})){
 switchMode(k);
 for (const tab of Object.keys(pages)){
   go(tab);
   if(win.current[0]!==n||win.previous[0]!==Number(['all','readers'].includes(k)))throw Error(k+tab);
   if(el('content').innerHTML.includes('undefined'))throw Error('undefined '+tab);
 }
 selected=0;page='detail';draw();selected=null;
}
go('overview');custom=[data.now-2000,data.now-1999];go('audit');go('sessions');
console.log('JS OK · 5 modes, periods, tabs, detail, empty range')
"""
        (p/'ui.js').write_text(before+js+after)
        subprocess.run(['node',str(p/'ui.js')],check=True)
print('RC2 OK · 541/203/338 synthetic, 11 bursts, separate sessions, hosting, bots, Publisher, API')
