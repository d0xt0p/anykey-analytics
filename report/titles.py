"""Public WordPress titles only. No log or report mounts."""
import os,time,html,re,json
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote
from urllib.request import urlopen,Request
from pathlib import Path

class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)

def fetch(site,open_url=urlopen):
    if not re.fullmatch('[a-z0-9.-]+',site): raise ValueError('SITE')
    result={}
    for page in range(1,101):
        url=f'https://{site}/wp-json/wp/v2/posts?per_page=100&page={page}&_fields=link,title&orderby=id&order=asc'
        with open_url(Request(url,headers={'User-Agent':'AnyKey-Analytics/2.3.1'}),timeout=15) as res:
            posts=json.load(res)
            pages=int(res.headers.get('X-WP-TotalPages',0))
        if not isinstance(posts,list): raise ValueError('Not a post list')
        for post in posts:
            parsed=urlsplit(post['link'])
            if parsed.hostname not in (site,'www.'+site):continue
            title=Text()
            title.feed(post['title']['rendered'])
            result[unquote(parsed.path).rstrip('/')]=' '.join(''.join(title.parts).split())[:250]
        if (pages and page>=pages) or (not pages and len(posts)<100):break
    if not result:raise ValueError('Empty title list')
    return result

if __name__=='__main__':
    dest=Path('/cache/titles.json')
    while True:
        try:
            titles=fetch(os.environ.get('SITE','anykey.blog').lower())
            tmp=dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(titles,ensure_ascii=False))
            tmp.chmod(0o644)
            tmp.replace(dest)
            print('WordPress OK',len(titles),flush=True)
            time.sleep(21600)
        except Exception as e:
            print('WordPress error',type(e).__name__,repr(getattr(e,'reason',e)),flush=True)
            time.sleep(600)
