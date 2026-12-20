from collector import *
import tempfile,threading
line='[20/Dec/2026:07:01:39 +0000] - 200 200 - GET https anykey.blog "/2024/01/22/docker-razvorachivaem-zabbix/?utm_source=youtube&utm_medium=shorts&utm_campaign=zabbix_docker" [Client 192.0.2.1] [Length 81743] [Gzip -] [Sent-to anykeyblog_app] "curl/8.14.1" "-"\n'
web=line.replace('curl/8.14.1','Mozilla/5.0')
vk=web.replace('youtube','vk&utm_content=clip_qr')
now=parse(line)[0]+1
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    db=sqlite3.connect(':memory:')
    f=folder/LOG
    f.write_text(line)
    x=collect(folder,db,now)
    assert x['auto']==1 and x['shorts']==x['web']==0
    print('curl:',x)
    with f.open('a') as h:h.write(web+vk+vk.replace('200 200','200 404')+line.replace('GET','POST'))
    x=collect(folder,db,now)
    assert x['shorts']==x['vk']==x['qr']==1 and x['web']==2 and x['bad']==0
    assert x==collect(folder,db,now)
    with gzip.open(str(f)+'.1.gz','wb') as h:h.write(f.read_bytes())
    f.write_text(web.replace('youtube','telegram&utm_content=post_link'))
    x=collect(folder,db,now)
    assert x['web']==3 and x['link']==1 and x['shorts']==1
    assert collect(folder,db,now+86400)['web']==0 and collect(folder,db,now+86400)['week']==3
    assert collect(folder,db,now+604800)['week']==0
doc=json.load(open('AnyKey-Zabbix-8.json'))['zabbix_export']
t=doc['templates'][0]
assert {i['key'] for i in t['items']}=={'anykey.'+k for k in x}
for p in t['dashboards'][0]['pages']:
    cells=set()
    for w in p['widgets']:
        a,b,c,d=[int(w[k]) for k in ('x','y','width','height')]
        assert a+c<=72
        for i in range(a,a+c):
            for j in range(b,b+d):
                assert (i,j) not in cells
                cells.add((i,j))
        for field in w['fields']:
            if field['type']=='GRAPH': assert field['value']['name'] in [g['name'] for g in doc['graphs']]
            if field['type']=='ITEM': assert field['value']['key'] in [i['key'] for i in t['items']]
def server():
    with sock.accept()[0] as c:
        f=c.makefile('rb')
        assert f.read(5)==b'ZBXD\x01'
        data=json.loads(f.read(struct.unpack('<Q',f.read(8))[0]))['data']
        assert len(data)==len(x)
        msg=json.dumps(dict(response='success',info=f'processed: {len(x)}; failed: 0; total: {len(x)};')).encode()
        c.sendall(b'ZBXD\x01'+struct.pack('<Q',len(msg))+msg)
sock=socket.socket()
sock.bind(('127.0.0.1',0))
sock.listen()
thread=threading.Thread(target=server,daemon=True)
thread.start()
send(x,*sock.getsockname())
thread.join()
print('OK')
