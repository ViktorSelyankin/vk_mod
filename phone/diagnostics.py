"""Loopback-only checks. Never expose raw logs, routes, headers or RPC parameters."""
import json
from pathlib import Path
import re
import tempfile

import httpx

EXPECTED = {'vk_phone_status','vk_exit_reasons','phone_request','phone_result'}
directory = None
seen = {}


def reset():
    global directory
    if directory:
        directory.cleanup()
    directory = None
    seen.clear()


def start():
    global directory
    reset()
    directory = tempfile.TemporaryDirectory(prefix='vk-phone-')
    return str(Path(directory.name)/'health.url')


def observe(app, route):
    async def wrapper(scope, receive, send):
        if (scope['type']!='http' or scope['path']!=route or scope['method']!='POST'
                or (b'x-vk-selftest',b'1') in scope['headers']):
            return await app(scope,receive,send)
        method = 'other'
        async def read():
            nonlocal method
            event = await receive()
            if event['type']=='http.request' and not event.get('more_body'):
                try:
                    value = json.loads(event['body']).get('method')
                    if value in ('initialize','tools/list','tools/call'):
                        method = value
                except (ValueError,AttributeError,RecursionError):
                    pass
            return event
        async def write(event):
            if event['type']=='http.response.start':
                count = seen.get(method,(0,None))[0]+1
                seen[method] = count,event['status']
            await send(event)
        await app(scope,read,write)
    return wrapper


def summary(data):
    if data.get('schema_version')!=1:
        return {'Клиент':'Неизвестный формат диагностики'}
    fields = {'Готовность клиента':'готов' if data.get('ready') is True else 'не готов'}
    for part,label in [('control-plane','Связь с OpenAI'),('mcp','MCP у клиента'),
                       ('response-delivery','Доставка ответов')]:
        info = data.get('components',{}).get(part,{})
        values = [info.get(k) for k in ('status','state','reason_code')]
        fields[label] = ' / '.join(v for v in values if isinstance(v,str)
                                   and re.fullmatch('[a-z0-9_-]{1,60}',v)) or 'нет данных'
        if part=='control-plane':
            n = info.get('details',{}).get('consecutive_failures')
            if type(n) is int:
                fields['Ошибок подряд'] = n
    return fields


async def check(origin,route,process):
    report = {}
    async with httpx.AsyncClient(trust_env=False,timeout=3,follow_redirects=False) as client:
        try:
            r = await client.post(origin+route,headers={'Accept':'application/json, text/event-stream',
                'X-VK-Selftest':'1'},json={'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}})
            if r.status_code==200:
                names = {t['name'] for t in r.json()['result']['tools']}
                report['Локальный MCP'] = '4 из 4' if names==EXPECTED else 'Проверьте версию сервера'
            else:
                report['Локальный MCP'] = 'HTTP '+str(r.status_code)
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            report['Локальный MCP'] = 'нет корректного ответа'
        if process is None or process.poll() is not None:
            report['Клиент'] = 'выключен' if process is None else 'остановлен'
        else:
            try:
                url = (Path(directory.name)/'health.url').read_text(encoding='ascii').strip()
                if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}',url):
                    raise ValueError
                r = await client.get(url+'/health?details=true')
                r.raise_for_status()
                report.update(summary(r.json()))
            except (OSError,httpx.HTTPError,ValueError,AttributeError,TypeError):
                report['Клиент'] = 'диагностика недоступна, повторите через 10 секунд'
    for name in ('initialize','tools/list','tools/call'):
        count,code = seen.get(name,(0,None))
        report[name] = str(count)+(f' · последний HTTP {code}' if code else '')
    return report
