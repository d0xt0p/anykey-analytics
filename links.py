"""Plan Shlink URLs. Network writes only with --apply."""
import argparse,getpass,json,re,sys
from urllib.parse import urlsplit,urlencode
from urllib.request import build_opener,Request,HTTPRedirectHandler
from urllib.error import HTTPError

PLACES={'yt':'youtube/shorts','vk':'vk/clip','vks':'vk/story','tg':'telegram/post','tgs':'telegram/story','ig':'instagram/reels','igs':'instagram/story','tt':'tiktok/video','dz':'dzen/video'}
class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def plan(article,campaign,prefix,places):
    u=urlsplit(article)
    if u.scheme!='https' or not u.hostname or u.username or u.query or u.fragment:raise ValueError('Use a clean HTTPS URL')
    if not re.fullmatch('[a-z0-9_-]{1,48}',campaign) or not re.fullmatch('[a-z0-9-]{1,24}',prefix):raise ValueError('Invalid campaign or prefix')
    for platform in dict.fromkeys(places):
        source,medium=PLACES[platform].split('/')
        for kind in ('qr','link'):
            params=dict(utm_source=source,utm_medium=medium,utm_campaign=campaign,utm_content=medium+'_'+kind)
            yield dict(customSlug=f'{prefix}-{platform}-{kind}',longUrl=article+'?'+urlencode(params),tags=[campaign,source,medium,kind])
def apply(base,body,key):
    opener=build_opener(StopRedirect)
    def request(url,payload=None):
        req=Request(url,data=json.dumps(payload).encode() if payload else None,headers={'X-Api-Key':key,'Content-Type':'application/json','Accept':'application/json'})
        with opener.open(req,timeout=15) as response:return json.load(response)
    endpoint=base+'/rest/v3/short-urls'
    try: result=request(endpoint+'/'+body['customSlug'])
    except HTTPError as exc:
        if exc.code!=404:raise
        result=request(endpoint,body)
    if result.get('longUrl')!=body['longUrl'] or result.get('shortUrl')!=base+'/'+body['customSlug']:
        raise RuntimeError('Check slug or default domain in Shlink: '+body['customSlug'])
    return result['shortUrl']
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--article',default='https://anykey.blog/2024/01/22/docker-razvorachivaem-zabbix/')
    a.add_argument('--campaign',default='zabbix_docker')
    a.add_argument('--prefix',default='zbx')
    a.add_argument('--platform',nargs='+',choices=list(PLACES),default=list(PLACES))
    a.add_argument('--base',default='https://link.anykey.blog')
    a.add_argument('--apply',action='store_true')
    args=a.parse_args()
    base=args.base.rstrip('/')
    if not re.fullmatch('https://[a-zA-Z0-9.-]+',base):sys.exit('Invalid HTTPS origin')
    targets=list(plan(args.article,args.campaign,args.prefix,args.platform))
    if args.apply:
        if not sys.stdin.isatty():sys.exit('Interactive terminal required')
        key=getpass.getpass('Shlink API key for '+base+': ')
        if not key:sys.exit('Missing key')
    for item in targets:
        target=apply(base,item,key) if args.apply else 'PLAN '+base+'/'+item['customSlug']
        print(target,item['longUrl'],flush=True)
