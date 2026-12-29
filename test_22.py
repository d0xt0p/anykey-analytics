import io,sys,time,json,tempfile,datetime as dt
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError,URLError
sys.path.insert(0,str(Path(__file__).parent/'report'))
import metrics as m, bot, bridge
from dashboard import publish
from publisher.analytics_preview import validate,fetch
from report import ZONE
now=int(dt.datetime(2026,12,21,9,10,tzinfo=ZONE).timestamp())
url='https://anykey.blog/2024/01/22/post/'
data=dict(now=now,first=now-63*m.DAY,site='anykey.blog',offset='UTC+04:00',posts=[['A & B <test>',url]],
 rows=[[now-d,0,i,'vk','Linux',['vk','social','secret','link']] for d,i in [(1,0),(2,0),(10,1),(7*m.DAY,1),(14*m.DAY,2)]])
api=m.publisher(data)
assert api['totals']==[3,2,1,1]
assert not any(k in json.dumps(api) for k in ['Linux','secret','vk','device','ignored'])
with patch('time.time',return_value=now),patch('publisher.analytics_preview.HTTPSConnection') as conn:
    c=conn.return_value
    c.getresponse.return_value.status=200
    c.getresponse.return_value.read.return_value=json.dumps(api).encode()
    assert fetch('fake')['rows'][0][1:4]==[3,2,1]
    assert c.request.call_args.args[1]=='/api/v1/summary.json'
    c.getresponse.return_value.status=401
    try:fetch('fake')
    except ValueError:pass
    else:raise AssertionError
snap=m.snapshot(data)
assert snap['week']['totals'][0]==1 and snap['week']['previous'][0]==1
assert len(snap['month']['chart'])==30 and len(snap['seven']['chart'])==7
assert 'A &amp; B &lt;test&gt;' in bot.render(snap,'week')
assert 'ВКонтакте' in bot.render(snap,'social')
try:import PIL
except ImportError:print('PNG проверяется внутри контейнера bridge')
else:assert bot.chart(snap['seven']).startswith(b'\x89PNG')
def update(uid,typ):
    return {'message':dict(chat={'type':typ,'id':uid},text='/chart',date=now,**{'from':{'id':uid}})}
assert bot.action(update(123,'private'),'123',now)=='chart'
assert not bot.action(update(456,'private'),'123',now)
assert not bot.action(update(123,'group'),'123',now)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    with patch.object(bot,'STATE',root):
        state={'jobs':{}}
        bot.scheduled(snap,now,state)
        assert list(state['jobs'])==['week2026-12-14']
        cfg={'chat':'123','token':'fake'}
        sent=[]
        def sender(cfg,method,body):
            sent.append(method)
            if len(sent)==1:raise HTTPError('hidden',429,'x',{},io.BytesIO(b'{"description":"limit","parameters":{"retry_after":90}}'))
        for t in (now,now+35,now+91,now+180):
            bot.scheduled(snap,t,state)
            bot.send_jobs(snap,cfg,state,t,lambda:None,sender)
        assert len(sent)==2
        (root/'sent-2026-12-14').touch()
        state={'jobs':{}}
        bot.scheduled(snap,now,state)
        assert not state['jobs']
        snap['spike']=dict(ready=True,count=16,avg=2)
        bot.scheduled(snap,now,state)
        bot.scheduled(snap,now+60,state)
        assert len(state['jobs'])==1
        new=m.snapshot(dict(data,now=int(dt.datetime(2027,1,1,9,5,tzinfo=ZONE).timestamp())))
        state={'jobs':{}}
        bot.scheduled(new,new['updated'],state)
        assert list(state['jobs'])==['month2026-12-01']
        assert len(new['month']['chart'])==31
    def fake(*args):
        return {'shortUrls':{'pagination':{'pagesCount':1},'data':[dict(shortUrl='https://example.net/Z',shortCode='Z',longUrl=url+'?secret=1',visitsCount=6)]}}
    sh=bridge.links('example.net','fake',fake)
    bridge.save(root/'links',sh)
    bridge.save(root/'titles',{'/2024/01/22/post':'Заголовок'})
    m.publish22(data,root/'titles',root,root,root/'links')
    assert data['shlink']['titles']['Z']=='Заголовок' and 'secret' not in (root/'bot.json').read_text()
    assert json.loads((root/'summary-v1.json').read_text())==api
assert bot.failure(URLError('x'),'fake')[1]
assert bot.failure(HTTPError('url',400,'x',{},io.BytesIO(b'{"description":"Bad Request fake"}')),'fake')==('HTTP 400 Bad Request ***',False,0)
print('2.2 OK: API, Publisher, access, charts, calendar, deduplication, spike, HTTP 400/429, Shlink')

# A report from the previous container can be newer than the upgrade start.
from dashboard import generate,ready
import os
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'dashboard.html').write_text('fresh legacy HTML')
    assert not ready(root,root,'new',time.time())
    # Provide session metadata required by the 2.3 reader-only export.
    from traffic import context
    from filters import attach
    data.update(traffic=context(data['rows'],({},'missing'),{}),shift=14400,shlink_filter=False)
    attach(data,[],({},'missing'))
    old=os.umask(0o077)
    try:generate(data,root/'titles',root,root,root/'links','new')
    finally:os.umask(old)
    assert ready(root,root,'new',time.time())
    assert not ready(root,root,'previous',time.time())
    path=root/'summary-v1.json'
    assert path.stat().st_mode & 0o004
    path.write_text('{}')
    assert not ready(root,root,'new',time.time())
    path.unlink()
    assert not ready(root,root,'new',time.time())
print('2.2.1 OK: old HTML rejected, publisher and bot consistent, stale/wrong/missing files rejected')
