"""Local preview with an optional, read-only AnyKey Analytics 2.2 connector."""
import base64, json, ssl, threading, time
from getpass import getpass
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

def validate(raw):
    d=json.loads(raw)
    if d.get('version')!=1 or d.get('window_days')!=7 or d.get('site')!='anykey.blog':
        raise ValueError('Expected Analytics API v1')
    if not -300<=time.time()-d['updated']<=3600:raise ValueError('Stale data')
    totals=d['totals']
    rows=d['rows']
    def num(x):return type(x) is int and x>=0
    if len(totals)!=4 or not all(map(num,totals)) or not isinstance(d['period'],str):
        raise ValueError('Invalid totals')
    for title,n,u,r,url in rows:
        if not (isinstance(title,str) and url.startswith('https://anykey.blog/') and all(map(num,[n,u,r])) and n==u+r):
            raise ValueError('Invalid row')
    if sum(r[1] for r in rows)!=totals[0] or len(rows)!=totals[3]:raise ValueError('Invalid report')
    return dict(period=d['period']+('' if d['complete'] else ' · неполная история'),rows=rows,totals=totals)

def fetch(auth):
    conn = HTTPSConnection('analytics.anykey.blog', timeout=12, context=ssl.create_default_context())
    try:
        conn.request('GET','/api/v1/summary.json',headers={'Authorization':'Basic '+auth,'Accept-Encoding':'identity'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('HTTP '+str(response.status))
        raw = response.read(16000001)
        if len(raw)>16000000:
            raise ValueError('Report too large')
        return validate(raw)
    finally:
        conn.close()

def sync():
    with lock:
        if time.monotonic()<cache.get('until',0):return
        try:
            cache['report']=fetch(auth)
            cache['until']=time.monotonic()+900
            print('API v1 OK',cache['report']['period'],flush=True)
        except Exception as exc:
            cache.pop('report',None)
            cache['until']=time.monotonic()+60
            print('Analytics:',str(exc)[:100],flush=True)

def poll():
    while True:
        sync()
        time.sleep(max(1,cache['until']-time.monotonic()))

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') != '127.0.0.1:4183':
            return self.send_error(403)
        if self.path=='/':
            content = page.replace(b'<body>',b'<body data-sync="yes">')
            mime = 'text/html'
        elif self.path=='/summary' and self.headers.get('X-Publisher')=='1':
            sync()
            current=cache.get('report')
            if current is None:
                return self.send_error(502)
            content=json.dumps(current).encode()
            mime = 'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(content)))
        self.end_headers()
        self.wfile.write(content)

if __name__=='__main__':
    folder=Path(__file__).parent
    page=next((folder/n).read_bytes() for n in ('AnyKey-Publisher-0.2.1.html','index.html') if (folder/n).is_file())
    page=page.replace('Кэш 5 минут.'.encode(), 'JSON API v1.'.encode())
    auth=base64.b64encode((input('Analytics login: ')+':'+getpass('Analytics password: ')).encode()).decode()
    cache,lock={},threading.Lock()
    server=ThreadingHTTPServer(('127.0.0.1',4183),Handler)
    print('http://127.0.0.1:4183/  Ctrl+C to stop')
    threading.Thread(target=poll,daemon=True).start()
    server.serve_forever()

