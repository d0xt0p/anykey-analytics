"""Contract checks with generated logs and the shipped dashboard JavaScript."""
from pathlib import Path
import json,shutil,subprocess,sys,tempfile,time
sys.path.insert(0,'report')
from dashboard import collect,generate,ready
from report import BASE, sample
from metrics import DAY
from publisher_v3 import FIELDS
now=int(time.time())
def event(age,content,uid=1):
    return (sample(now-age).replace('192.0.2.14','192.0.2.'+str(uid))
            .replace('source=test','source=youtube&utm_medium=shorts&utm_campaign=demo&utm_content='+content))
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    logs=[event(0,'shorts_qr'),event(2,'shorts_link'),event(3,'manual'),
          event(DAY,'qr'),event(7*DAY,'link'),event(30*DAY,'link'),event(61*DAY,'link')]
    logs.extend(event(100+i,'link',2) for i in range(10))
    logs.append(event(100,'link',3).replace('Mozilla/5.0 (Linux) Chrome/121.0','AnyKeyPublisher-LinkChecker/1.0'))
    (p/BASE).write_text(''.join(logs))
    def run():
        d=collect(p,now,p/'titles')
        generate(d,p/'titles',p,p,p/'links','test')
        assert ready(p,p,'test',time.time())
        return json.loads((p/'publisher-v3.json').read_text())
    v=run()
    a,b=[json.loads((p/('summary-v%d.json'%i)).read_text()) for i in (1,2)]
    assert v['updated']==a['updated']==b['updated']==now
    assert a['totals']==b['totals'] and a['totals'][0]==14
    assert v['version']==3 and v['audience']=='readers'
    assert v['freshness']['stale_after']>now
    assert v['history']==b['rc3']['history']
    assert v['quality']['categories']['suspect']==[10,1]
    assert v['quality']['categories']['service']==[1,1]
    one=v['periods']['24h']
    assert one['current']['placements']==dict(qr=1,link=1,other=1)
    assert one['current']['campaigns'][0]['visitors']==one['current']['campaigns'][0]['sessions']==1
    assert one['change_pct']['views']==200 and one['change_pct']['repeats'] is None
    assert not any(x in json.dumps(v) for x in ('192.0.2.', 'Mozilla/', 'utm_source=', 'secret='))
    for days,k in [(1,'24h'),(7,'7d'),(30,'30d')]:
        per=v['periods'][k]
        assert per['comparable']
        assert per['current']['start']==per['previous']['end']==now+1-days*DAY
        assert per['previous']['totals']['views']==1
    if shutil.which('node'):
        js=(p/'dashboard.html').read_text().split('<script>')[1].split('</script>')[0]
        before="""const location={pathname:'/',protocol:'file:'},window={scrollTo(){}};
const elements={},document={getElementById(id){if(['chart','rank','query','link-search','all'].includes(id))return null;return elements[id]??={style:{}}},body:{classList:{toggle(){}}}};
"""
        after="""console.log(JSON.stringify([1,7,30].map(n=>{days=n;const w=range();return [w.current,w.previous,w.compare]})))"""
        (p/'compare.js').write_text(before+js+after)
        output=json.loads(subprocess.check_output(['node',str(p/'compare.js')]))
        for ui,k in zip(output,['24h','7d','30d']):
            w=v['periods'][k]
            assert ui==[[w[x]['totals'][key] for key in FIELDS] for x in ('current','previous')]+[w['comparable']]
        print('JS vs v3 OK: current + previous x 3')
    (p/'publisher-v3.json').unlink()
    assert not ready(p,p,'test',time.time())
    (p/BASE).write_text(event(8*DAY,'link'))
    v=run()
    assert not v['periods']['7d']['comparable']
    assert v['periods']['7d']['current']['totals']['views']==0
    assert set(v['periods']['7d']['change_pct'].values())=={None}
    assert not v['periods']['30d']['current']['complete']
print('Publisher v3 OK: windows, segments, tags, boundaries, history, incomplete coverage')
