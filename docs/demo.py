"""Generate offline example pages from synthetic NPM records."""
import sys, tempfile, random, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'report'))
from dashboard import collect,publish
from report import BASE,sample
random.seed(48)
now=1797772500
labels=['Домашняя лаборатория с нуля','Настраиваем резервное копирование','Мониторинг Linux','Датчики в Home Assistant','Проверяем DNS','Первый проект Docker Compose','Сетевое хранилище','Графики Zabbix','Домашний Wi-Fi','Обновляем Debian']
titles={}
out=Path(sys.argv[1])
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    with (p/BASE).open('w') as f:
        for i,name in enumerate(labels):
            path='/2024/01/22/example-'+str(i)
            titles[path]=name
            for j in range(90-i*5):
                src=random.choice('vk google google yandex yandex youtube telegram youtube'.split())
                f.write(sample(now-random.randrange(14*86400)).replace('/2024/01/22/zabbix',path).replace('192.0.2.14','192.0.2.'+str(random.randint(1,182))).replace('source=test','source='+src+'&utm_campaign=example'))
        for agent,n in [('Googlebot/2.1',91),('AnyKeyPublisher-LinkChecker/1.0',15),('Mozilla/5.0 Firefox/120',32)]:
            for j in range(n):
                f.write(sample(now-500-j).replace('source=test','source=demo').replace('Mozilla/5.0 (Linux) Chrome/121.0',agent))
    cache=p/'titles.json'
    cache.write_text(json.dumps(titles))
    data=collect(p,now,cache)
    data['traffic']['isp']={i:f'AS{64512+i%8} Demo Network {i%8+1}' for i in range(500)}
    publish(data,p)
    html=(p/'dashboard.html').read_text().replace('Читатели блога','Читатели блога · Демо').replace('Качество трафика','Качество трафика · Демо')
    for page in ['overview','quality']:
        (out/(page+'.html')).write_text(html.replace('</script>',f"go('{page}');</script>"))
