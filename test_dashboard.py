import gzip,sys,json,time,io,tempfile,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'report'))
from dashboard import *
from titles import fetch
from report import sample
class Reply(io.BytesIO):
    headers={'X-WP-TotalPages':'2'}
def mock(req,timeout):
    n='1' if 'page=1&' in req.full_url else '2'
    return Reply(json.dumps([{'link':'https://anykey.blog/2024/01/22/zabbix'+n+'/', 'title':{'rendered':'A &amp; B <b>тест</b>'}}]).encode())
assert len(fetch(SITE,mock))==2
assert set(fetch(SITE,mock).values())=={'A & B тест'}
now=int(time.time())
def event(age=1,ip='192.0.2.14',src='telegram'):
    return sample(now-age).replace('192.0.2.14',ip).replace('source=test','source='+src)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    (p/BASE).write_text(event()+event(2)+event(3,'192.0.2.25')+event(4,'198.51.100.1')+event(src='test')+event(DAY)+event(6).replace('Mozilla','curl')+event(7).replace('200 200','200 404')+event(9).replace('/zabbix/','/new/'))
    with gzip.open(p/(BASE+'.1.gz'),'wt') as f:f.write(event(20*DAY))
    d=collect(p,now,p/'no.json','198.51.100.0/24')
    w=d['windows'][1]
    assert w['current']==[4,2,1,2] and w['previous']==[1,1,0,1] and w['excluded']==2
    assert sum(w['chart'])==4 and w['articles'][0][2:]==[3,2,1]
    assert d['windows'][7]['compare'] and not d['windows'][30]['compare']
    assert '192.0.2.' not in json.dumps(d)
    d['windows'][1]['articles'][0][0]='</script><script>alert(1)</script>'
    publish(d,p)
    assert '</script><script>alert' not in (p/'dashboard.html').read_text()
print('Dashboard OK')
