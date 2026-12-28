"""Install local DB-IP Lite MMDBs. Run in installed Compose directory."""
import datetime as dt
import gzip, re, sys, tempfile, subprocess
from pathlib import Path
validate="""
import sys,maxminddb
for k in ('country','asn'):
    with maxminddb.open_database('/geo/'+sys.argv[1]+'/'+k+'.mmdb') as db:
        records=[db.get(addr) or {} for addr in ('8.8.8.8','1.1.1.1','9.9.9.9')]
        if k=='country':
            assert any(r.get('country',{}).get('iso_code') for r in records)
        else:
            assert any(r.get('autonomous_system_number') for r in records)
        print(k,'MMDB OK')
"""
def fetch(k):
    # curl GET follows only HTTPS redirects. Keep the system CA checks enabled.
    today=dt.date.today().replace(day=1)
    for month in (today,today-dt.timedelta(days=1)):
        url=f'https://download.db-ip.com/free/dbip-{k}-lite-{month:%Y-%m}.mmdb.gz'
        print('GET',url,flush=True)
        f=tempfile.NamedTemporaryFile()
        try:
            result=subprocess.run(['curl','-q','-4','--silent','--show-error','--location',
                '--proto','=https','--proto-redir','=https','--max-redirs','4','--connect-timeout','20',
                '--max-time','180','--retry','2','--max-filesize','134217728',
                '--output',f.name,'--write-out','%{http_code}',url],
                capture_output=True,text=True,check=True)
            print('DB-IP',k,'HTTP',result.stdout,'bytes',f.seek(0,2),flush=True)
            f.seek(0)
            if result.stdout=='200' and f.read(2)==bytes.fromhex('1f8b'):
                f.seek(0)
                return f
            if result.stdout!='404':raise RuntimeError('Expected HTTP 200 gzip. Previous files untouched.')
        except BaseException:
            f.close()
            raise
        f.close()
    raise RuntimeError('MMDB not found. See RC3.md')
def install(local=None):
    if not Path('compose.yaml').exists() or not Path('.env').exists():
        sys.exit('Run from /apps/anykey-analytics')
    folder=Path('geo')
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp=Path(tmp)
        for k in ('country','asn'):
            src=fetch(k) if not local else open(Path(local)/(k+'.mmdb.gz'),'rb')
            with src,gzip.GzipFile(fileobj=src) as gz,(tmp/(k+'.mmdb')).open('wb') as out:
                while True:
                    block=gz.read(1024*1024)
                    if not block:break
                    if out.tell()+len(block)>256*1024**2:raise ValueError('MMDB size')
                    out.write(block)
        subprocess.run(['docker','compose','exec','-T','dashboard','python3','-c',validate,tmp.name],check=True)
        for f in tmp.glob('*.mmdb'):
            target=folder/f.name
            if target.is_file():
                import shutil
                shutil.copyfile(target,tmp/(f.name+'.previous'))
                (tmp/(f.name+'.previous')).replace(folder/(f.name+'.previous'))
            f.chmod(0o644)
            f.replace(target)
    print('DB-IP Lite · https://db-ip.com/ · CC BY 4.0 · пересчёт в следующем цикле')
if __name__=='__main__':install(*sys.argv[1:])
