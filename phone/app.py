"""VK Phone. One interactive session, loopback only."""
import asyncio
import logging
import controls
import diagnostics
import vault
import ipaddress
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import webbrowser

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent
ADB = ROOT / 'platform-tools' / 'adb.exe'
CLIENT = ROOT / 'tunnel-client-runtime.exe'
PKG = 'com.vkontakte.android'
ROUTE = '/' + secrets.token_hex(24) + '/mcp'
TOKEN = secrets.token_hex(32)
mcp = FastMCP('VK Phone', host='127.0.0.1', streamable_http_path=ROUTE,
              stateless_http=True, json_response=True)
lock = asyncio.Lock()
target = None
tunnel = None
closing = False
origin = ''
server = None


def endpoint(value):
    host, sep, port = value.partition(':')
    addr = ipaddress.IPv4Address(host)
    if not any(addr in ipaddress.ip_network(net) for net in
               ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError
    if not sep or not re.fullmatch('[0-9]{4,5}', port) or not 1024 <= int(port) <= 65535:
        raise ValueError
    return f'{addr}:{int(port)}'


async def adb(*args, pin=None, binary=False, missing_ok=False, timeout=12):
    proc = await asyncio.create_subprocess_exec(
        str(ADB), *args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env=dict(os.environ, ADB_MDNS_AUTO_CONNECT='0'))
    try:
        out, _ = await asyncio.wait_for(proc.communicate(
            ((pin or '')+'\n').encode()), timeout)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode and not (missing_ok and proc.returncode == 1 and not out.strip()):
        raise RuntimeError('Проверьте Wi-Fi, разрешение отладки и порт на телефоне.')
    return out if binary else out.decode('utf-8','replace').strip()


def field(pattern, data):
    match = re.search(pattern, data, re.M)
    return match[1] if match else None


async def snapshot():
    if not target or closing:
        return {'status':'offline'}
    prefix = ('-s',target,'shell')
    sdk = await adb(*prefix,'getprop','ro.build.version.sdk')
    model = await adb(*prefix,'getprop','ro.product.model')
    abi = await adb(*prefix,'getprop','ro.product.cpu.abi')
    pkg = await adb(*prefix,'dumpsys','package',PKG)
    pid = await adb(*prefix,'pidof',PKG,missing_ok=True)
    return dict(status='connected', model=field(r'^([\w .+-]{1,48})$',model),
                android_api=field(r'^(\d{1,3})$',sdk),
                abi=field(r'^([a-z0-9_-]{1,20})$',abi),
                vk_version=field(r'^\s*versionName=([\d.]{1,24})\s*$',pkg),
                vk_build=field(r'^\s*versionCode=(\d+)\b',pkg),
                vk_running=bool(re.fullmatch(r'\d+(?: +\d+)*',pid)))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def vk_phone_status() -> dict:
    """Get Android model, API, ABI, VK version and process status for vk_mod."""
    async with lock:
        try:
            return await snapshot()
        except (RuntimeError, OSError, TimeoutError):
            return {'status':'unavailable'}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def vk_exit_reasons() -> dict:
    """Recent VK exit reason codes from Android 11+. No raw logs or messages."""
    async with lock:
        if not target or closing:
            return {'status':'offline'}
        try:
            data = await adb('-s',target,'shell','dumpsys','activity','exit-info',PKG)
        except (RuntimeError, OSError, TimeoutError):
            return {'status':'unavailable'}
        events = re.split(r'ApplicationExitInfo\s*#\d+',data)[1:]
        codes = []
        for event in events:
            if re.search(r'\bprocess='+re.escape(PKG)+r'(?=[:\s]|$)',event):
                code = field(r'\breason=(\d{1,3})\b',event)
                if code:
                    codes.append(int(code))
        return {'reason_codes':codes[:8], 'status':'ok' if codes else 'no_matching_records'}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False, idempotentHint=False))
async def phone_request(action: controls.Action, value: str = '') -> dict:
    """Queue one operation for local approval. Packages, boot_status and preflight need no value. Preflight reports the foreground package ID, build, debuggable flag, VK package presence and free space.
    Launch, stop_app and uninstall use a package ID. Install takes an APK filename
    already placed in Send by the owner. Uninstall deletes local data for user 0.
    export_apk takes a user package ID. screenshot takes no value and captures one full screen.
    Both save only on the PC in Received. Only metadata is shared.
    Check phone_result after approval. No files or screen contents returned."""
    async with lock:
        if not target or closing:
            return {'status':'offline'}
        try:
            return controls.request(action,value)
        except (ValueError,OSError):
            return {'status':'invalid_request_or_missing_file'}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False, destructiveHint=False))
async def phone_result(request_id: str) -> dict:
    """Read the result of a specific phone_request in this session."""
    async with lock:
        job = controls.current()
        if job and job['id']==request_id:
            return {'status':'awaiting_local_approval'}
        return controls.finished.get(request_id,{'status':'unknown'})


async def shutdown():
    global closing, target, tunnel
    closing = True
    controls.clear()
    if tunnel and tunnel.poll() is None:
        tunnel.terminate()
        try:
            await asyncio.to_thread(tunnel.wait, 3)
        except subprocess.TimeoutExpired:
            tunnel.kill()
            tunnel.wait()
    tunnel = None
    diagnostics.reset()
    old, target = target, None
    if old:
        try:
            await adb('disconnect',old)
        except (OSError, RuntimeError, TimeoutError):
            return 'Не удалось подтвердить отключение ADB. Выключите отладку на телефоне.'
    return 'Сеанс завершён. Выключите беспроводную отладку на телефоне.'


async def command(d):
    global target, tunnel
    action = d['action']
    if action == 'stop':
        server.should_exit = True
        return {'message':await shutdown()}
    if closing:
        raise ValueError
    if action=='diagnose':
        return await diagnostics.check(origin,ROUTE,tunnel)
    if action in ('saved_info','save','forget'):
        try:
            if action=='saved_info':
                return {'saved':vault.path().is_file()}
            if action=='forget':
                vault.path().unlink(missing_ok=True)
                return {'message':'Сохранённые данные удалены. Активный туннель работает до завершения сеанса.'}
            vault.save(d['tid'],d['key'])
            return {'message':'Данные сохранены для вашей учётной записи Windows. Подключите телефон и включите туннель.'}
        except OSError:
            return {'error':'Хранилище Windows недоступно. Проверьте права на папку профиля.'}
    if action == 'pending':
        return {'job':controls.current()}
    if action in ('approve','reject','local'):
        if not target:
            raise RuntimeError('Сначала подключите телефон.')
        if action=='local':
            return await controls.execute(d['op'],d.get('value',''),adb,target)
        return await controls.decide(d['id'],action=='approve',adb,target)
    if action == 'pair' and not target:
        pin = d['pin']
        if not re.fullmatch('[0-9]{6}',pin):
            raise ValueError
        out = await adb('pair',endpoint(d['address']),pin=pin)
        if 'successfully paired' not in out.lower():
            raise RuntimeError('Не удалось создать пару. Запросите новый код.')
        return {'message':'Сопряжено. Теперь укажите основной порт отладки.'}
    if action == 'connect' and not target:
        addr = endpoint(d['address'])
        await adb('connect',addr)
        if await adb('-s',addr,'get-state') != 'device':
            raise RuntimeError('Телефон недоступен.')
        target = addr
    elif action in ('tunnel','use_saved'):
        if not target:
            raise RuntimeError('Сначала подключите телефон.')
        if tunnel and tunnel.poll() is None:
            raise RuntimeError('Клиент уже запущен.')
        if action=='use_saved':
            try:
                tid,key = vault.load()
            except (OSError,ValueError,TypeError):
                return {'error':'Не удалось прочитать данные. Введите и сохраните их заново.'}
        else:
            tid,key = vault.valid(d['tid'],d['key'])
        env = dict(os.environ, CONTROL_PLANE_API_KEY=key,
                   CONTROL_PLANE_TUNNEL_ID=tid, MCP_SERVER_URL=origin+ROUTE,
                   HEALTH_LISTEN_ADDR='127.0.0.1:0', HEALTH_URL_FILE=diagnostics.start())
        tunnel = subprocess.Popen([str(CLIENT),'run'],env=env,cwd=ROOT,
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        await asyncio.sleep(.6)
    elif action != 'status':
        raise ValueError
    info = await snapshot()
    info['client'] = 'выключен' if not tunnel else (
        'процесс запущен' if tunnel.poll() is None else 'остановлен, проверьте настройки')
    return info


@mcp.custom_route('/',methods=['GET','POST'])
async def panel(request):
    if 'http://'+request.headers.get('host','') != origin:
        return JSONResponse({},403)
    if request.method == 'GET':
        return HTMLResponse((ROOT/'panel.html').read_text(encoding='utf8'),headers={
            'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
            'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    if request.headers.get('origin') != origin or not secrets.compare_digest(
            request.headers.get('x-session','').encode(),TOKEN.encode()):
        return JSONResponse({},403)
    try:
        async with lock:
            result = await command(await request.json())
    except (ValueError,TypeError,KeyError,AttributeError):
        result = {'error':'Проверьте поля и порядок шагов. Для смены телефона начните новый сеанс.'}
    except TimeoutError:
        result = {'error':'Истекло время ожидания. Проверьте результат на телефоне перед повтором.'}
    except OSError:
        result = {'error':'Проверьте установку ADB и клиента туннеля, Wi-Fi и порты.'}
    except RuntimeError as err:
        result = {'error':str(err)}
    return JSONResponse(result,headers={'Cache-Control':'no-store'})


async def main():
    logging.getLogger("httpx").setLevel(logging.WARNING)
    global server, origin
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        origin = 'http://127.0.0.1:'+str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(diagnostics.observe(mcp.streamable_http_app(), ROUTE),
            access_log=False,proxy_headers=False,log_level='warning'))
        async def launch():
            while not server.started:
                await asyncio.sleep(.1)
            url = origin+'/#'+TOKEN
            print('VK Phone | Ctrl+C to stop. Private local link:',url)
            await asyncio.to_thread(webbrowser.open,url)
        task = asyncio.create_task(launch())
        try:
            await server.serve(sockets=[sock])
        finally:
            task.cancel()
            await shutdown()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
