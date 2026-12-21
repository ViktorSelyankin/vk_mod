"""One-shot ADB exports to a fresh local directory."""
import asyncio
from pathlib import Path
import re
import secrets
import shutil
import zipfile


def apk_paths(output):
    paths = []
    for line in output.splitlines():
        match = re.fullmatch(r'package:(/data/app/(?:[A-Za-z0-9_~=+.-]+/)+[A-Za-z0-9_+.-]+\.apk)', line)
        if not match or any(p in ('.', '..') for p in line.split('/')):
            raise RuntimeError('Android вернул нестандартный путь APK. Копирование отменено.')
        paths.append(match[1])
    if not paths or len(paths) > 128 or len(set(paths)) != len(paths):
        raise RuntimeError('Проверьте пакет и доступность APK для профиля 0.')
    return paths


def bundle(folder, paths):
    with zipfile.ZipFile(folder/'apk.zip', 'x', compression=zipfile.ZIP_STORED) as archive:
        for i, remote in enumerate(paths):
            file = folder/f'{i}.apk'
            with zipfile.ZipFile(file) as apk:
                if 'AndroidManifest.xml' not in apk.namelist():
                    raise zipfile.BadZipFile
            archive.write(file, f'{i:03d}/'+Path(remote).name)
            file.unlink()


async def export(root, op, package, adb, target):
    parent = root/'Received'
    if parent.resolve() != parent:
        raise ValueError
    folder = parent/(op+'-'+secrets.token_hex(6))
    folder.mkdir(parents=True)
    args = ('-s', target)
    try:
        if op == 'screenshot':
            data = await adb(*args, 'exec-out', 'screencap', '-p', binary=True, timeout=30)
            if not (data.startswith(b'\x89PNG\r\n\x1a\n') and data.endswith(b'IEND\xaeB\x60\x82')):
                raise RuntimeError('Снимок недоступен или получен не полностью.')
            file = folder/'screen.png'
            file.write_bytes(data)
            count = 1
        else:
            paths = apk_paths(await adb(*args, 'shell', 'pm', 'path', '--user', '0', package))
            count = len(paths)
            for i, remote in enumerate(paths):
                await adb(*args, 'pull', remote, str(folder/f'{i}.apk'), timeout=300)
            await asyncio.to_thread(bundle, folder, paths)
            file = folder/'apk.zip'
        return dict(status='ok', path=file.relative_to(root).as_posix(), count=count,
                    size_bytes=file.stat().st_size)
    except BaseException as exc:
        shutil.rmtree(folder, ignore_errors=True)
        if isinstance(exc, (zipfile.BadZipFile, OSError)):
            raise RuntimeError('Не удалось сохранить экспорт. Проверьте APK и место на ПК.') from None
        raise
