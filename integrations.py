"""Run locally as the owner of the Compose installation."""
import os,sys,re,json,getpass
from pathlib import Path
os.umask(0o077)
root=Path(__file__).resolve().parent/'.keys'
root.mkdir(mode=0o700,exist_ok=True)
if not sys.stdin.isatty():sys.exit('Запустите из интерактивного терминала')
name=sys.argv[1] if len(sys.argv)==2 else ''
if name not in ('telegram','shlink'):sys.exit('python3 integrations.py telegram | shlink')
path=root/(name+'.json')
if path.exists() and input('Заменить настройки? [y/N] ')!='y':sys.exit()
if name=='telegram':
    chat=input('Числовой chat_id личного чата с ботом: ').strip()
    if not re.fullmatch('[1-9][0-9]+',chat):sys.exit('Нужен ID личного чата')
    token=getpass.getpass('Токен Telegram-бота: ').strip()
    if not re.fullmatch(r'\d+:[\w-]+',token):sys.exit('Проверьте токен')
    if input('Включить отправку по понедельникам с 09:00 в чат '+chat+'? [y/N] ')!='y':sys.exit()
    data=dict(chat=chat,token=token)
else:
    host=input('Домен Shlink [link.anykey.blog]: ').strip().lower() or 'link.anykey.blog'
    if not re.fullmatch('[a-z0-9.-]+',host):sys.exit('Только доменное имя')
    key=getpass.getpass('Ключ API Shlink: ').strip()
    if not key:sys.exit('Нужен ключ')
    data=dict(host=host,key=key)
tmp=path.with_suffix('.tmp')
tmp.write_text(json.dumps(data))
tmp.replace(path)
print('Сохранено локально. Сервис прочитает настройки автоматически.')
