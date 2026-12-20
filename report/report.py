import os, re, sys, time, gzip, html, tempfile, subprocess, datetime as dt
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit,quote,unquote
from functools import lru_cache

SITE=os.getenv('SITE','anykey.blog').lower()
BASE='proxy-host-%d_access.log'%int(os.getenv('HOST_ID','1'))
ZONE=dt.timezone(dt.timedelta(hours=int(os.getenv('UTC_OFFSET','4'))))
DAYS=int(os.getenv('DAYS','7'))
INTERVAL=int(os.getenv('INTERVAL','900'))
if not 1<=DAYS<=31 or INTERVAL<300: raise ValueError('DAYS 1..31, INTERVAL >=300')
LINE=re.compile(r'^\[([^]]+)\] .*? (\d{3}) - (\S+) \S+ (\S+) "([^"]*)" \[Client ([0-9a-fA-F.:]+)\] \[Length (\d+)\].*? "([^"]*)" "([^"]*)"\s*$')
AUTO=re.compile('bot|curl|wget|crawler|spider|preview|python|headless|monitor|scanner|facebookexternalhit|zabbix|go-http-client',re.I)
@lru_cache(maxsize=1024)
def stamp(text):
    return dt.datetime.strptime(text,'%d/%b/%Y:%H:%M:%S %z').astimezone(ZONE)
def clean(s):
    return re.sub(r'[^a-zA-Z0-9 ._+/():;,-]','_',s)[:350] or '-'
def parse(raw,now):
    m=LINE.match(raw)
    if not m:return None
    date,code,method,host,uri,ip,size,ua,ref=m.groups()
    if host.lower() not in (SITE,'www.'+SITE):return ()
    try: date=stamp(date)
    except ValueError:return None
    age=now-date.timestamp()
    if age<0 or age>=DAYS*86400:return ()
    try: domain=urlsplit(ref).hostname
    except ValueError: domain=None
    referer='https://'+clean(domain)+'/' if domain else '-'
    path=uri.split('?',1)[0].split('#',1)[0]
    if not path.startswith('/'):path='/invalid-target'
    if re.match(r'^/(wp-admin|wp-login\.php|wp-json|xmlrpc\.php)(/|$)',path):path='/wordpress-service'
    path=quote(path[:600],safe='/-._~%')
    article=path.rstrip('/') if (code=='200' and method=='GET' and re.fullmatch(r'/\d{4}/\d\d/\d\d/[^/]+/?',path) and 'Mozilla/' in ua and not AUTO.search(ua)) else ''
    record=f'{ip} - - [{date:%d/%b/%Y:%H:%M:%S %z}] "{clean(method)} {path} HTTP/1.1" {code} {size} "{referer}" "{clean(ua)}"\n'
    return record,age,article

def rows(folder,now,stats,rank):
    if not (folder/BASE).is_file():raise RuntimeError('Missing '+BASE)
    files=[f for f in folder.glob(BASE+'*') if re.fullmatch(re.escape(BASE)+r'(?:[.-][0-9.-]+)?(?:\.gz)?',f.name) and not f.is_symlink() and f.is_file()]
    for path in sorted(files,key=lambda p:p.stat().st_mtime):
        if path.stat().st_mtime<now-DAYS*86400:continue
        with (gzip.open if path.suffix=='.gz' else open)(path,'rt',errors='replace') as stream:
            for raw in stream:
                if not raw.endswith('\n'):continue
                data=parse(raw,now)
                if data is None:stats['unmatched']+=1
                if not data:continue
                record,age,article=data
                stats['input']+=1
                if article:
                    rank[1][article]+=1
                    if age<86400:rank[0][article]+=1
                yield record

def ranking(rank,now):
    page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ТОП-10 статей</title>
<style>body{background:#101820;color:#f3f6f7;font:16px/1.5 system-ui;margin:5vw auto;width:90%;max-width:1280px}a,b{color:#62dfd4}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(410px,100%),1fr));gap:22px}section{background:#1b2b38;border-radius:14px;padding:22px}div{display:flex;justify-content:space-between;gap:14px;padding:10px 0;border-bottom:1px solid #395061;overflow-wrap:anywhere}p{color:#adc0d3}h2{font-size:20px}</style>"""
    page+=f'<a href="/">← GoAccess</a><h1>{html.escape(SITE)} · ТОП-10 статей</h1><p>Обновлено {dt.datetime.fromtimestamp(now,ZONE):%d.%m.%Y %H:%M %z} · Браузерные GET с ответом 200, включая повторные</p><main>'
    for counter,label in zip(rank,['24 часа',f'{DAYS} дн.']):
        page+=f'<section><h2>{label}</h2>'
        for path,n in counter.most_common(10):
            page+=f'<div><span>{html.escape(unquote(path))}</span><b>{n}</b></div>'
        if not counter:page+='<p>Пока нет подходящих запросов.</p>'
        page+='</section>'
    return page+'</main><p>Учитываются адреса /год/месяц/день/статья/. Фильтр роботов приблизительный.</p></html>'

def render(folder,out):
    stats=Counter()
    rank=[Counter(),Counter()]
    now=time.time()
    target=out/'next.html'
    target.unlink(missing_ok=True)
    cmd=['goaccess','--no-global-config','--no-progress','--no-term-resolver','--anonymize-ip','--no-query-string','--log-format=COMBINED','-o',str(target),'-']
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,text=True) as proc:
        with proc.stdin:
            for record in rows(folder,now,stats,rank):proc.stdin.write(record)
        if proc.wait()!=0 or not stats['input'] or not target.exists() or target.stat().st_size<1000:
            raise RuntimeError('No valid GoAccess report '+str(stats))
    top=out/'top.tmp'
    top.write_text(ranking(rank,now))
    for src,dest in [(top,'articles.html'),(target,'index.html')]:
        src.chmod(0o644)
        src.replace(out/dest)
    print('OK',dt.datetime.now(ZONE).isoformat(),dict(stats),flush=True)

def sample(now):
    return f'[{dt.datetime.fromtimestamp(now,ZONE):%d/%b/%Y:%H:%M:%S %z}] - 200 200 - GET https {SITE} "/2024/01/22/zabbix/?utm_source=test" [Client 192.0.2.14] [Length 800] [Gzip -] [Sent-to app] "Mozilla/5.0 (Linux) Chrome/121.0" "https://example.org/?secret=1"\n'

if __name__=='__main__':
    folder,out=Path('/logs'),Path('/reports')
    if '--health' in sys.argv:
        sys.exit(int(not (out/'index.html').exists() or time.time()-(out/'index.html').stat().st_mtime>INTERVAL*2+120))
    if '--self-test' in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/BASE).write_text(sample(time.time()-60))
            render(p,p)
            assert 'zabbix' in (p/'index.html').read_text() and 'zabbix' in (p/'articles.html').read_text()
        sys.exit()
    while True:
        try: render(folder,out)
        except Exception as exc:
            print('ERROR',type(exc).__name__,str(exc),flush=True)
            if '--once' in sys.argv:raise
        if '--once' in sys.argv:break
        time.sleep(INTERVAL)
