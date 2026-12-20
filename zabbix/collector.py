#!/usr/bin/python3
import argparse, datetime as dt, gzip, json, os, re, socket, sqlite3, struct, subprocess, time
from pathlib import Path
from urllib.parse import parse_qs

HOST = 'anykey-blog'
LOG = 'proxy-host-1_access.log'
PATH = '/2024/01/22/docker-razvorachivaem-zabbix'
LINE = re.compile(r'^\[([^]]+)\] .*? (\d{3}) - (\S+) \S+ (\S+) "([^"]+)" \[Client [^]]+\].*? "([^"]*)" "[^"]*"\s*$')
AUTO = re.compile(r'curl|wget|bot|spider|crawler|preview|python|headless|facebookexternalhit|go-http-client|lighthouse|httpclient|monitor|scanner|scrapy|zabbix',re.I)
SOURCES = ['youtube','vk','telegram','instagram','tiktok','dzen']
def parse(line):
    m=LINE.match(line)
    if not m: return None
    date,code,method,host,uri,ua=m.groups()
    path,_,query=uri.partition('?')
    if method!='GET' or code!='200' or host.lower() not in ('anykey.blog','www.anykey.blog') or not path.startswith('/'):
        return ()
    args=parse_qs(query)
    def val(k):
        return re.sub('[^a-z0-9._-]','_',args.get('utm_'+k,[''])[0].lower()[:64])
    src=val('source')
    if not src: return ()
    stamp=int(dt.datetime.strptime(date,'%d/%b/%Y:%H:%M:%S %z').timestamp())
    src={'yt':'youtube','tg':'telegram','vkontakte':'vk','ig':'instagram','tt':'tiktok','zen':'dzen'}.get(src,src)
    kind='auto' if AUTO.search(ua) else ('web' if 'Mozilla/' in ua else 'unknown')
    return stamp,kind,src,val('medium'),val('campaign'),val('content'),path.rstrip('/')[:250] or '/'

def collect(folder,db,now):
    if not (folder/LOG).is_file(): raise FileNotFoundError(folder/LOG)
    db.execute('CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,pos INTEGER,prefix BLOB,mtime INTEGER,bad INTEGER)')
    db.execute('CREATE TABLE IF NOT EXISTS hits(id TEXT,t INTEGER,kind TEXT,src TEXT,medium TEXT,campaign TEXT,content TEXT,path TEXT)')
    ids=set()
    with db:
        for p in sorted(folder.glob(LOG+'*')):
            if not re.fullmatch(re.escape(LOG)+r'(?:[.-][0-9.-]+)?(?:\.gz)?',p.name) or p.is_symlink() or not p.is_file(): continue
            st=p.stat()
            gz=p.suffix=='.gz'
            fid=f'{st.st_dev}/{st.st_ino}/{gz}'
            if fid in ids: continue
            ids.add(fid)
            row=db.execute('SELECT pos,prefix,mtime,bad FROM files WHERE id=?',(fid,)).fetchone()
            if row and row[2]==st.st_mtime_ns and (gz or row[0]==st.st_size): continue
            with (gzip.open if gz else open)(p,'rb') as f:
                import hashlib
                pos=bad=0
                def signature(n):
                    f.seek(max(0,n-256))
                    return hashlib.sha256(f.read(min(256,n))).digest()
                if row and not gz and st.st_size>=row[0] and signature(row[0])==row[1]:
                    pos,bad=row[0],row[3]
                else: db.execute('DELETE FROM hits WHERE id=?',(fid,))
                f.seek(pos)
                for raw in f:
                    if not raw.endswith(b'\n'): break
                    pos+=len(raw)
                    if b'utm_' not in raw.lower(): continue
                    try: v=parse(raw.decode('utf8','replace'))
                    except (ValueError,OverflowError): v=None
                    if v is None: bad+=1
                    elif v and v[0]>now-604800: db.execute('INSERT INTO hits VALUES(?,?,?,?,?,?,?,?)',(fid,*v))
                sig=b'' if gz else signature(pos)
                db.execute('INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)',(fid,pos,sig,st.st_mtime_ns,bad))
        for (old,) in db.execute('SELECT id FROM files').fetchall():
            if old not in ids:
                db.execute('DELETE FROM files WHERE id=?',(old,))
                db.execute('DELETE FROM hits WHERE id=?',(old,))
        db.execute('DELETE FROM hits WHERE t<=?',(now-604800,))
    out=dict.fromkeys(SOURCES+['other','web','auto','unknown','week','hour','article','shorts','qr','link','plain'],0)
    out['bad']=db.execute('SELECT COALESCE(sum(bad),0) FROM files').fetchone()[0]
    for t,kind,src,medium,campaign,content,path in db.execute('SELECT t,kind,src,medium,campaign,content,path FROM hits WHERE t<=?',(now,)):
        age=now-t
        if kind=='web': out['week']+=1
        if age>=86400: continue
        out[kind]+=1
        if kind!='web': continue
        out['hour']+=int(age<3600)
        out[src if src in SOURCES else 'other']+=1
        out['qr' if content.endswith('qr') else 'link' if content.endswith('link') else 'plain']+=1
        if path==PATH:
            out['article']+=1
            out['shorts']+=int((src,medium,campaign)==('youtube','shorts','zabbix_docker'))
    return out

def send(data,ip,port=10051):
    payload=json.dumps({'request':'sender data','data':[{'host':HOST,'key':'anykey.'+k,'value':str(v)} for k,v in data.items()]}).encode()
    with socket.create_connection((ip,port),timeout=10) as s:
        s.sendall(b'ZBXD\x01'+struct.pack('<Q',len(payload))+payload)
        f=s.makefile('rb')
        if f.read(5)!=b'ZBXD\x01': raise ValueError('Zabbix header')
        n=struct.unpack('<Q',f.read(8))[0]
        if n>65536: raise ValueError('Zabbix size')
        reply=json.loads(f.read(n))
        if reply.get('response')!='success' or not re.search(r'processed: %d; failed: 0;'%len(data),reply.get('info','')):
            raise RuntimeError(reply)
        print(reply['info'])

def inspect(name,field):
    return json.loads(subprocess.check_output(['docker','inspect','--format','{{json .'+field+'}}',name]))
def logs():
    return Path(os.environ.get('NPM_LOGS','/var/lib/npm/data/logs'))

def server_ip():
    ip=inspect('zabbix-server','NetworkSettings.Networks').get(os.environ.get('ZBX_NETWORK','zabbix_default'),{}).get('IPAddress')
    if not ip: raise RuntimeError('Нет IPv4 у zabbix-server в сети zabbix_default')
    return ip

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--check',action='store_true')
    a.add_argument('--send',action='store_true')
    a.add_argument('--logs',type=Path)
    a.add_argument('--db',default=':memory:')
    a.add_argument('--server')
    args=a.parse_args()
    db=sqlite3.connect(args.db,timeout=60)
    data=collect(args.logs or logs(),db,int(time.time()))
    print(json.dumps(data,indent=2))
    if args.check:
        ip=args.server or server_ip()
        with socket.create_connection((ip,10051),timeout=5) as conn:
            print(f'TCP OK {ip}:10051, source {conn.getsockname()[0]}')
        print('Проверка без отправки метрик')
    elif args.send:
        send(data,args.server or server_ip())
    else:
        for row in db.execute("SELECT src,medium,campaign,content,path,count(*) FROM hits WHERE kind='web' GROUP BY 1,2,3,4,5 ORDER BY 6 DESC LIMIT 20"):
            print(*[ascii(x) for x in row])
