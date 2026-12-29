"""Private Telegram worker. No access to request logs or individual visitors."""
import datetime as dt
import http.client
import html
import io
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.request import Request,build_opener
from bridge import KEYS,STATE,INTERVAL,NoRedirect,request,save,links
from metrics import moment,DAY
from report import SITE

REPORT=Path('/weekly/bot.json')
BUTTONS=[['Сегодня','7 дней','Месяц'],['График','Топ статей','Источники'],['Соцсети','Shlink','За неделю']]
ACTIONS=dict(zip(sum(BUTTONS,[]),'today seven month chart top sources social shlink week'.split()))
MENU={'keyboard':BUTTONS,'resize_keyboard':True,'is_persistent':True}
NAMES={'direct':'Без источника','internal':'Внутренние','google':'Google','yandex':'Яндекс',
       'vk':'ВКонтакте','dzen':'Дзен','youtube':'YouTube','telegram':'Telegram','instagram':'Instagram','tiktok':'TikTok'}

def esc(s):
    return html.escape(str(s),quote=True)

def name(s):
    return esc(NAMES.get(s,s)[:65])

def change(n,p):
    if p is None:return ''
    if not p:return ' · впервые' if n else ''
    return f' · {(n-p)*100/p:+.1f}%'.replace('.',',')

def dates(s):
    return f"{moment(s['start']):%d.%m.%Y %H:%M} — {moment(s['end']-1):%d.%m.%Y %H:%M}"

def top(s):
    out=['','<b>Популярные статьи</b>']
    for title,n,_,__,url in s['rows']:
        text=esc(title[:100])
        if len(url)<300 and url.startswith('https://'+SITE+'/'):
            text=f'<a href="{esc(url)}">{text}</a>'
        out.append(f'<b>{n}</b>  {text}')
    return out if s['rows'] else ['Нет просмотров']

def sources(s):
    return ['','<b>Источники</b>']+[f"{name(k)} · {n} ({n*100/max(1,s['totals'][0]):.0f}%)" for k,n in s['sources']]

def render(data,key):
    s=data.get(key,data['seven'])
    if key=='shlink':
        sh=data.get('shlink')
        if not sh:return 'Снимок Shlink пока недоступен.'
        rows=['<b>Shlink · за всё время</b>',f"На {moment(sh['updated']):%d.%m %H:%M}",'Все / без известных ботов']
        for k,total,real in sh['items'][:10]:
            rows.append(f"{total} / {real if real is not None else '—'} · {esc(sh['titles'].get(k,k)[:90])}")
        return '\n'.join(rows)
    title={'today':'Сегодня','seven':'Последние 7 дней','week':'Итоги недели','month':'Итоги месяца'}.get(key,'Последние 7 дней')
    out=[f'📊 <b>{esc(SITE)} · {title}</b>', dates(s),'Вероятные читатели']
    if not s['complete']:out.append('⚠ Доступна только часть периода')
    if key=='top':out+=top(s)
    elif key=='sources':out+=sources(s)
    elif key=='social':
        out+=['','<b>Соцсети · просмотры / посетители ≈</b>']
        prev=s['prevSocial']
        keys=set(s['social'])|set(prev or {})
        for k in sorted(keys,key=lambda k:-s['social'].get(k,[0])[0]):
            n,u=s['social'].get(k,[0,0])
            out.append(f"{name(k)} · {n} / {u}"+change(n,prev.get(k,[0])[0] if prev is not None else None))
        if not keys:out.append('Нет переходов с известных площадок')
    else:
        out.append('')
        for i,k in enumerate(['Просмотры','Посетители ≈','Повторные открытия','Статьи']):
            n=s['totals'][i]
            out.append(f'{k}  <b>{n}</b>'+change(n,s['previous'][i] if s['previous'] else None))
        out.append(f"С UTM  {s['utm']}")
        if not s['previous']:out.append('Для сравнения не хватает истории')
        vals=s['chart']
        out+=['','<b>Динамика просмотров</b>','<code>'+''.join('▁▂▃▄▅▆▇█'[round(v*7/max(1,max(vals)))] for v in vals)+'</code>  пик '+str(max(vals))]
        out+=top(s)+sources(s)
    out+=['',f'<a href="https://analytics.{esc(SITE)}/">Открыть аналитику</a>']
    return '\n'.join(out)

def chart(s):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new('RGB',(960,520),'#101a2a')
    draw=ImageDraw.Draw(im)
    def label(x,y,t,size,color='#e8f3fc',anchor='la'):
        font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',size)
        draw.text((x,y),t,font=font,fill=color,anchor=anchor)
    label(44,30,'Просмотры статей за 7 дней',34)
    label(44,90,dates(s)+'   ·   '+str(s['totals'][0])+' всего',21,'#adbed3')
    for i,v in enumerate(s['chart']):
        x=108+i*124
        y=421-round(218*v/max(1,max(s['chart'])))
        draw.rounded_rectangle((x-37,y,x+37,426),radius=9,fill='#50dbc0')
        label(x,y-38,str(v),24,anchor='ma')
        label(x,442,moment(s['start']+i*DAY).strftime('%d.%m'),20,'#adbed3','ma')
    label(44,486,'Каждый столбец — 24 часа от начала периода'+(' · история неполная' if not s['complete'] else ''),16,'#adbed3')
    buf=io.BytesIO()
    im.save(buf,'PNG')
    return buf.getvalue()

def call(cfg,method,body):
    url='https://api.telegram.org/bot'+cfg['token']+'/'+method
    if method!='sendPhoto':reply=request(url,{'Content-Type':'application/json'},body)
    else:
        boundary=os.urandom(18).hex()
        data=(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{cfg["chat"]}\r\n'
              f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="views.png"\r\nContent-Type: image/png\r\n\r\n').encode()+body+f'\r\n--{boundary}--\r\n'.encode()
        req=Request(url,data=data,headers={'User-Agent':'AnyKey-Analytics/2.3.1','Content-Type':'multipart/form-data; boundary='+boundary})
        with build_opener(NoRedirect).open(req,timeout=25) as res:reply=json.load(res)
    if not reply.get('ok'):raise ValueError('Bot API')
    return reply['result']

def failure(exc,token):
    if isinstance(exc,HTTPError):
        try:obj=json.loads(exc.read(4096))
        except Exception:obj={}
        msg=str(obj.get('description','')).replace(token,'***').replace('\n',' ')[:180]
        delay=obj.get('parameters',{}).get('retry_after',0)
        return f'HTTP {exc.code} {msg}',exc.code in (408,429) or exc.code>=500,int(delay)
    return type(exc).__name__+' '+type(getattr(exc,'reason',exc)).__name__,isinstance(exc,(URLError,OSError,http.client.HTTPException)),0

def action(update,chat,now):
    m=update.get('message',{})
    c=m.get('chat',{})
    if c.get('type')!='private' or str(c.get('id'))!=chat or str(m.get('from',{}).get('id'))!=chat:return
    if not 0<=now-m.get('date',0)<1800:return
    txt=m.get('text','').strip()
    if not txt:return
    cmd=txt.split()[0].split('@')[0]
    return ACTIONS.get(txt,{'/start':'menu','/menu':'menu','/today':'today','/week':'week','/month':'month','/report':'seven','/top':'top','/social':'social','/chart':'chart','/shlink':'shlink','/sources':'sources'}.get(cmd,'menu'))

def scheduled(data,now,state):
    jobs=state['jobs']
    for key in ('week','month'):
        s=data[key]
        due=s['end']+9*3600
        stamp=moment(s['start']).date().isoformat()
        uid=key+stamp
        if key=='week' and (STATE/('sent-'+stamp)).exists():continue
        if due<=now<due+15*3600 and uid not in jobs:
            jobs[uid]=dict(key=key,due=now,expires=due+15*3600)
    spike=data['spike']
    if (spike['ready'] and spike['count']>=max(15,3*spike['avg'])
            and now-state.get('lastSpike',0)>=6*3600):
        state['lastSpike']=now
        jobs['alert'+str(now)]=dict(key='alert',due=now,expires=now+3600,
            text=f"📈 <b>Всплеск посещаемости</b>\nЗа час {spike['count']} просмотров. Среднее за предыдущие сутки — {spike['avg']} в час.")

def send_jobs(data,cfg,state,now,save_state,api=call):
    if state.get('pause',0)>now:return
    for uid,j in list(state['jobs'].items()):
        if now>=j['expires']:
            del state['jobs'][uid]
            continue
        if j.get('done') or now<j['due']:continue
        key=j['key']
        try:
            if key=='chart':api(cfg,'sendPhoto',chart(data['seven']))
            else:
                if key=='menu':text='📊 <b>AnyKey Analytics</b>\nВыберите отчёт. Кнопки «За неделю» и «Месяц» показывают последние завершённые периоды.'
                elif key=='alert':text=j['text']
                else:text=render(data,key)
                api(cfg,'sendMessage',dict(chat_id=cfg['chat'],text=text,parse_mode='HTML',disable_web_page_preview=True,reply_markup=MENU))
            j['done']=True
            if key=='week' and uid.startswith('week'):
                try:(STATE/('sent-'+uid[4:])).write_text('sent')
                except OSError:print('Legacy weekly marker unavailable')
            print('Telegram OK',key)
        except Exception as exc:
            detail,retry,delay=failure(exc,cfg['token'])
            n=j.get('attempt',0)
            j['attempt']=n+1
            if delay:state['pause']=now+delay
            if retry and n<4:j['due']=now+max(delay,[30,120,300,900][n])
            else:j['done']=True
            print('Telegram',key,detail,'retry in '+str(j['due']-now) if not j.get('done') else 'stopped')
        save_state()
        break

def main():
    path=STATE/'telegram-state.json'
    state=json.loads(path.read_text()) if path.exists() else dict(offset=0,jobs={})
    persist=lambda:save(path,state)
    sync=poll=0
    while True:
        now=int(time.time())
        if (KEYS/'shlink.json').is_file() and now>=sync:
            sync=now+900
            try:
                cfg=json.loads((KEYS/'shlink.json').read_text())
                stats=links(cfg['host'],cfg['key'])
                save(STATE/'stats.json',stats)
                print('Shlink OK',len(stats['items']))
            except Exception as exc:print('Shlink',type(exc).__name__,getattr(exc,'code',''))
        if (KEYS/'telegram.json').is_file() and REPORT.is_file():
            try:
                cfg=json.loads((KEYS/'telegram.json').read_text())
                data=json.loads(REPORT.read_text())
                if not 0<=now-data['updated']<2*INTERVAL+120:raise ValueError('stale')
                ident=cfg['token'].split(':')[0]+'-'+str(cfg['chat'])
                if state.get('bot')!=ident:state=dict(bot=ident,offset=0,jobs={})
                scheduled(data,now,state)
                persist()
                send_jobs(data,cfg,state,now,persist)
                if time.time()>=max(poll,state.get('pause',0)):
                    try:
                        updates=call(cfg,'getUpdates',dict(offset=state['offset'],timeout=8,allowed_updates=['message']))
                        for u in updates:
                            key=action(u,str(cfg['chat']),int(time.time()))
                            state['offset']=u['update_id']+1
                            if key:state['jobs']['cmd'+str(u['update_id'])]=dict(key=key,due=now,expires=now+1800)
                        if updates:persist()
                    except Exception as exc:
                        detail,_,delay=failure(exc,cfg['token'])
                        print('Telegram getUpdates',detail)
                        poll=time.time()+max(30,delay)
                else:time.sleep(5)
            except Exception as exc:
                print('Bot state or stale snapshot',type(exc).__name__)
                time.sleep(25)
        else:time.sleep(15)
        time.sleep(1)
