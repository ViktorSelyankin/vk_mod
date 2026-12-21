import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import controls
import exports


class ExportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        controls.clear()
        self.addCleanup(controls.clear)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.object(controls, 'ROOT', self.root))

    async def test_split_package(self):
        async def adb(*args, **kwargs):
            if 'list' in args:
                return 'package:re.sova.five'
            if 'path' in args:
                return '\n'.join('package:/data/app/~~abc==/re.sova.five-a=/'+name
                                 for name in ['base.apk','split_config.ru.apk'])
            self.assertEqual(args[2], 'pull')
            with zipfile.ZipFile(args[-1], 'w') as z:
                z.writestr('AndroidManifest.xml', b'test')
        result = await controls.execute('export_apk', 're.sova.five', adb, 'device')
        with zipfile.ZipFile(self.root/result['path']) as z:
            self.assertEqual(z.namelist(), ['000/base.apk','001/split_config.ru.apk'])
            self.assertIsNone(z.testzip())

    async def test_approval(self):
        png = b'\x89PNG\r\n\x1a\nprivateIEND\xaeB\x60\x82'
        adb = AsyncMock(return_value=png)
        for allow in (False, True):
            key = controls.request('screenshot','')['id']
            result = await controls.decide(key, allow, adb, 'device')
            if not allow:
                adb.assert_not_called()
        self.assertEqual((self.root/result['path']).read_bytes(), png)
        self.assertNotIn('private', str(controls.finished))
        with self.assertRaises(ValueError):
            await controls.decide(key, True, adb, 'device')
        adb.assert_awaited_once_with('-s','device','exec-out','screencap','-p',binary=True,timeout=30)

    async def test_failure(self):
        with self.assertRaises(RuntimeError):
            await controls.execute('screenshot','',AsyncMock(return_value=b'bad'),'device')
        self.assertFalse(list((self.root/'Received').iterdir()))
        for path in ('/data/app/../secret.apk','/sdcard/base.apk','/data/app/a/file;id.apk'):
            with self.assertRaises(RuntimeError):
                exports.apk_paths('package:'+path)
        with self.assertRaises(ValueError):
            controls.request('export_apk','re.sova.five;id')
