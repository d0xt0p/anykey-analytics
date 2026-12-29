"""Generate an offline API example using only synthetic requests."""
from pathlib import Path
import tempfile,sys,json,os
os.environ.update(SITE='example.org',UTC_OFFSET='4',INTERVAL='900')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'report'))
from dashboard import collect,generate
from report import sample,BASE
now=1797772500
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    (p/BASE).write_text(''.join(sample(now-age).replace('/zabbix/','/example/').replace(
        'source=test','source=youtube&utm_medium=shorts&utm_campaign=demo&utm_content=shorts_'+kind)
        for age,kind in [(5,'link'),(70,'qr'),(86400,'link'),(604800,'qr'),(2592000,'link')]))
    generate(collect(p,now,p/'titles'),p/'titles',p,p,p/'links','demo')
    print(json.dumps(json.loads((p/'publisher-v3.json').read_text()),indent=2,ensure_ascii=False))
