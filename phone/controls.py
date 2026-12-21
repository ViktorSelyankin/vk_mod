"""Approved package management and local-only interactive controls."""
import asyncio
import exports
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from typing import Literal

ROOT = Path(__file__).resolve().parent
Action = Literal['packages', 'launch', 'stop_app', 'uninstall', 'install', 'boot_status', 'preflight', 'export_apk', 'screenshot']
LABEL = {'export_apk':'Сохранить APK и все части в Received на ПК',
         'screenshot':'Сохранить один снимок всего экрана с уведомлениями в Received на ПК',
         'preflight':'Передать имя и сборку открытого приложения, флаг отладки, наличие пакета VK и свободное место',
         'packages':'Список пользовательских пакетов', 'launch':'Открыть',
         'stop_app':'Принудительно остановить', 'uninstall':'Удалить приложение и его данные',
         'install':'Установить APK из папки Send', 'boot_status':'Версия прошивки, состояние загрузчика и ADB',
         'pull':'Скопировать с телефона в Received', 'push':'Передать из Send в Download',
         'screen':'Открыть экран на этом ПК'}
PACKAGE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+')
PUBLIC = ('Download','Documents','DCIM','Pictures','Movies','Music','Recordings','Podcasts')
pending = None
finished = {}
screen = None


def local_file(name):
    if (not re.fullmatch(r'[\w][\w .()-]{0,149}',name) or name.endswith((' ','.'))
            or re.match(r'(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)',name)):
        raise ValueError
    folder = ROOT/'Send'
    path = folder/name
    if folder.resolve() != folder or path.resolve(strict=True).parent != folder or not path.is_file() or path.is_symlink():
        raise ValueError
    return path


def validate(op, value):
    if not isinstance(value,str) or op not in LABEL:
        raise ValueError
    if op in ('launch','stop_app','uninstall','export_apk'):
        if not PACKAGE.fullmatch(value) or len(value)>220:
            raise ValueError
    elif op in ('install','push'):
        if op=='install' and not value.lower().endswith('.apk'):
            raise ValueError
        local_file(value)
    elif op=='pull':
        pieces = value.split('/')
        if (len(pieces)<2 or pieces[0] not in PUBLIC or len(value)>500 or
                any(not re.fullmatch(r'[\w][\w .()-]{0,149}',p) or p.endswith((' ','.')) for p in pieces)):
            raise ValueError
    elif value:
        raise ValueError


def remember(key, result):
    if len(finished)>=16:
        finished.pop(next(iter(finished)))
    finished[key] = result


def current():
    global pending
    if pending and time.monotonic() >= pending['expires']:
        remember(pending['id'],{'status':'expired'})
        pending = None
    return pending


def request(op, value):
    global pending
    if current():
        return {'status':'busy'}
    if op not in Action.__args__:
        raise ValueError
    validate(op,value)
    pending = dict(id=secrets.token_hex(12),op=op,value=value,
                   title=LABEL[op],expires=time.monotonic()+120)
    return {'status':'awaiting_local_approval','id':pending['id']}


async def decide(key, yes, adb, target):
    global pending
    job = current()
    if not job or key != job['id']:
        raise ValueError
    pending = None
    result = {'status':'declined'}
    if yes:
        remember(key,{'status':'failed_or_unconfirmed'})
        result = await execute(job['op'],job['value'],adb,target)
    remember(key,result)
    return result


async def execute(op, value, adb, target):
    global screen
    validate(op,value)
    args = ('-s',target)
    async def shell(*cmd):
        return await adb(*args,'shell',*cmd)
    if op=='preflight':
        # Only pass a package identifier and selected numeric fields to MCP.
        async def optional(*cmd):
            try:
                return await shell(*cmd)
            except (RuntimeError,TimeoutError):
                return ''
        focused = await optional('dumpsys','window','windows')
        match = re.search(r'mCurrentFocus=Window\{[^\n}]*?\s([A-Za-z0-9_.]+)/',focused)
        if not match:
            activities = await optional('dumpsys','activity','activities')
            match = re.search(r'(?:mResumedActivity|topResumedActivity)[:=][^\n]*?\s([A-Za-z0-9_.]+)/',activities)
        active = match[1] if match and PACKAGE.fullmatch(match[1]) else None
        vk = 'com.vkontakte.android'
        listing = await optional('pm','list','packages','--user','0',vk)
        present = 'package:'+vk in listing.splitlines()
        if not present:
            # Empty filtered output alone is inconclusive on vendor firmware.
            check = await optional('pm','list','packages','--user','0')
            if 'package:android' in check.splitlines():
                present = 'package:'+vk in check.splitlines()
            else:
                present = None
        result = dict(status='ok',foreground_package=active,
                      vk_package_user0=present, same_id_as_vk_mod=(active==vk if active else None))
        if active:
            pkg = await optional('dumpsys','package',active)
            flags = re.search(r'^\s*(?:pkgFlags|flags)=\[([^\]\n]*)\]',pkg,re.M)
            ver = re.search(r'^\s*versionCode=(\d+)\b',pkg,re.M)
            result.update(foreground_debuggable=('DEBUGGABLE' in flags[1].split() if flags else None),
                          foreground_build=int(ver[1]) if ver else None)
        disk = await optional('df','-k','/data')
        free = re.search(r'^\S+\s+\d+\s+\d+\s+(\d+)\s+\d+%',disk,re.M)
        result['data_free_mib']=int(free[1])//1024 if free else None
        return result
    if op=='boot_status':
        props = {}
        for prop in ['ro.boot.flash.locked','ro.boot.vbmeta.device_state',
                     'ro.boot.verifiedbootstate','ro.oem_unlock_supported','sys.oem_unlock_allowed']:
            raw = await shell('getprop',prop)
            props[prop] = raw if raw in ('0','1','green','yellow','orange','red','locked','unlocked') else None
        for prop in ['ro.build.display.id','ro.build.version.incremental','ro.build.version.security_patch',
                     'ro.product.device','ro.build.version.release','ro.vivo.os.version']:
            raw = await shell('getprop',prop)
            props[prop] = raw if re.fullmatch(r'[A-Za-z0-9 ._+/-]{1,120}',raw) else None
        return dict(status='ok',adb_uid_is_root=(await shell('id','-u'))=='0',properties=props)
    if op in ('packages','stop_app','uninstall','export_apk'):
        packages = sorted({line[8:] for line in (await shell('pm','list','packages','-3','--user','0')).splitlines()
                           if line.startswith('package:') and PACKAGE.fullmatch(line[8:])})
        if op=='packages':
            return dict(status='ok',packages=packages)
        if value not in packages:
            raise RuntimeError('Пакет отсутствует среди пользовательских приложений основного профиля.')
    if op in ('export_apk','screenshot'):
        return await exports.export(ROOT,op,value,adb,target)
    if op=='uninstall':
        out = await adb(*args,'uninstall','--user','0',value,timeout=90)
    elif op=='install':
        out = await adb(*args,'install','--user','0',str(local_file(value)),timeout=300)
    elif op=='launch':
        out = await shell('am','start','--user','0','-a','android.intent.action.MAIN',
                          '-c','android.intent.category.LAUNCHER','-p',value)
        if 'Error' in out or 'Starting:' not in out:
            raise RuntimeError('Android не подтвердил запуск.')
    elif op=='stop_app':
        await shell('am','force-stop','--user','0',value)
    elif op=='push':
        dest = '/sdcard/Download/'+secrets.token_hex(5)+'_'+value
        await adb(*args,'push',str(local_file(value)),dest,timeout=300)
        return dict(status='ok',path=dest)
    elif op=='pull':
        folder = ROOT/'Received'/secrets.token_hex(8)
        if folder.parent.resolve()!=folder.parent:
            raise ValueError
        folder.mkdir(parents=True)
        await adb(*args,'pull','/sdcard/'+value,str(folder),timeout=300)
        return dict(status='ok',path='Received/'+folder.name)
    elif op=='screen':
        if screen is None or screen.poll() is not None:
            exe = ROOT/'scrcpy-win64-v5.1'/'scrcpy.exe'
            screen = subprocess.Popen([str(exe),'--serial',target,'--no-audio','--no-clipboard-autosync'],
                cwd=exe.parent,env=dict(os.environ,ADB=str(ROOT/'platform-tools'/'adb.exe')))
            await asyncio.sleep(.8)
            if screen.poll() is not None:
                raise RuntimeError('scrcpy завершился. Проверьте консоль.')
    if op in ('install','uninstall') and 'Success' not in out.splitlines():
        raise RuntimeError('Android не подтвердил операцию с пакетом.')
    return {'status':'ok'}


def clear():
    global pending, screen
    pending = None
    finished.clear()
    if screen and screen.poll() is None:
        screen.terminate()
    screen = None
