import tempfile
import os
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch
from starlette.testclient import TestClient
import app


class PhoneTest(unittest.TestCase):
    def test_diagnostics(self):
        data = {'schema_version':1,'ready':True,'components':{
            'control-plane':{'status':'degraded','state':'backoff','reason_code':'network_error',
                             'details':{'consecutive_failures':5,'url':'secret-url'}}}}
        report=app.diagnostics.summary(data)
        self.assertIn('network_error',report['Связь с OpenAI'])
        self.assertNotIn('secret-url',str(report))
        self.assertEqual(report['Ошибок подряд'],5)
        app.diagnostics.reset()
        with TestClient(app.diagnostics.observe(app.FastMCP('Test',host='127.0.0.1',streamable_http_path=app.ROUTE,stateless_http=True,json_response=True).streamable_http_app(),app.ROUTE),
                        base_url=app.origin) as c:
            headers={'Accept':'application/json, text/event-stream'}
            query=dict(jsonrpc='2.0',id=1,method='tools/list',params={})
            c.post(app.ROUTE,headers={**headers,'X-VK-Selftest':'1'},json=query)
            self.assertFalse(app.diagnostics.seen)
            c.post(app.ROUTE,headers=headers,json=query)
            self.assertEqual(app.diagnostics.seen['tools/list'],(1,200))
        app.diagnostics.reset()

    @unittest.skipUnless(os.name=='nt','Windows DPAPI only')
    def test_windows_dpapi(self):
        raw = os.urandom(48)
        blob = app.vault._crypt(raw,True)
        self.assertNotEqual(blob,raw)
        self.assertEqual(app.vault._crypt(blob,False),raw)

    def test_vault(self):
        def fake(data,protect):
            return data[::-1]
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,LOCALAPPDATA=directory), \
                patch.object(app.vault,'_crypt',side_effect=fake), patch.object(app,'snapshot',new=AsyncMock(return_value={})), \
                patch.object(app.subprocess,'Popen') as launch:
            def action(name,**kw):
                return asyncio.run(app.command(dict(action=name,**kw)))
            key='sk-example-only'
            self.assertFalse(action('saved_info')['saved'])
            action('save',tid='tunnel_example',key=key)
            self.assertNotIn(key.encode(),app.vault.path().read_bytes())
            with patch.object(app.vault,'_crypt',side_effect=OSError):
                self.assertIn('error',action('save',tid='tunnel_example',key='sk-replacement'))
            self.assertEqual(app.vault.load()[1],key)
            action('save',tid='tunnel_example',key='sk-replacement')
            self.assertEqual(action('saved_info'),{'saved':True})
            app.target='192.168.1.1:12345'
            result=action('use_saved')
            self.assertNotIn('sk-replacement',str(result))
            self.assertEqual(launch.call_args.kwargs['env']['CONTROL_PLANE_API_KEY'],'sk-replacement')
            app.tunnel=None
            action('forget')
            self.assertFalse(action('saved_info')['saved'])
            self.assertIn('error',action('use_saved'))
            launch.assert_called_once()

    def setUp(self):
        app.origin = 'http://127.0.0.1:16789'
        app.closing = False
        app.target = None
        app.tunnel = None
        app.server = Mock()
        app.lock = asyncio.Lock()

    def test_preflight(self):
        for current, expected in [('com.example.sova',False),('com.vkontakte.android',True)]:
            adb = AsyncMock(side_effect=['mCurrentFocus=Window{ab u0 '+current+'/PrivateActivity}',
                'package:com.vkontakte.android','flags=[ HAS_CODE ]\nversionCode=123 foo',
                '/dev/test 90000 100 8192 2% /data'])
            report = asyncio.run(app.controls.execute('preflight','',adb,'test'))
            self.assertEqual(report['foreground_package'],current)
            self.assertEqual(report['same_id_as_vk_mod'],expected)
            self.assertFalse(report['foreground_debuggable'])
            self.assertTrue(report['vk_package_user0'])
            self.assertEqual(report['data_free_mib'],8)
            self.assertNotIn('PrivateActivity',str(report))
        report=asyncio.run(app.controls.execute('preflight','',AsyncMock(return_value=''),'test'))
        self.assertIsNone(report['vk_package_user0'])
        self.assertIsNone(report['foreground_package'])

    def test_address(self):
        for addr in ('127.0.0.1:5555','8.8.8.8:5555','192.168.1.1:99999',
                     '10.0.0.1:5555;dir','localhost:5555','10.0.0.1:80'):
            with self.assertRaises(ValueError):
                app.endpoint(addr)

    @patch('app.adb', new_callable=AsyncMock)
    def test_session(self, adb):
        address = '192.168.1.9:43210'
        def fake(*args,**kwargs):
            if args[0]=='pair':
                self.assertEqual(kwargs['pin'],'123456')
                return 'Successfully paired'
            return {'get-state':'device','ro.build.version.sdk':'31',
                    'ro.product.model':'V2027','ro.product.cpu.abi':'arm64-v8a',
                    app.PKG:'versionCode=63231 minSdk=28\nversionName=10.3\nsecret',
                    'disconnect':'ok'}.get(args[-1],'') if 'pidof' not in args else '156'
        adb.side_effect = fake
        auth = {'Origin':app.origin,'X-Session':app.TOKEN}
        with TestClient(app.mcp.streamable_http_app(),base_url=app.origin) as c:
            def rpc(method,params):
                r = c.post(app.ROUTE,headers={'Accept':'application/json, text/event-stream'},
                           json=dict(jsonrpc='2.0',id=1,method=method,params=params))
                return r.json()['result']
            def action(name,**kw):
                return c.post('/',headers=auth,json=dict(action=name,**kw)).json()
            self.assertEqual(c.post('/',json={'action':'stop'}).status_code,403)
            self.assertEqual(c.post('/',headers={**auth,'Origin':'https://example.org'}).status_code,403)
            self.assertNotIn(app.TOKEN,c.get('/').text)
            tools = rpc('tools/list',{})['tools']
            self.assertEqual({t['name'] for t in tools},{'vk_phone_status','vk_exit_reasons','phone_request','phone_result'})
            call = dict(name='vk_phone_status',arguments={})
            self.assertIn('offline',str(rpc('tools/call',call)))
            self.assertIn('message',action('pair',address=address,pin='123456'))
            self.assertEqual(action('connect',address=address)['vk_build'],'63231')
            result = str(rpc('tools/call',call))
            self.assertIn('V2027',result)
            self.assertNotIn('secret',result)
            self.assertNotIn(address,result)
            def queue(name,**kwargs):
                answer = rpc('tools/call',dict(name=name,arguments=kwargs))
                return json.loads(answer['content'][0]['text'])
            adb.reset_mock()
            job = queue('phone_request',action='packages')
            self.assertEqual(job['status'],'awaiting_local_approval')
            adb.assert_not_awaited()
            self.assertEqual(queue('phone_request',action='boot_status')['status'],'busy')
            self.assertIn('error',action('approve',id='invalid'))
            adb.side_effect = None
            adb.return_value = 'package:com.example.test'
            self.assertEqual(action('approve',id=job['id'])['packages'],['com.example.test'])
            self.assertIn('error',action('approve',id=job['id']))
            self.assertEqual(queue('phone_result',request_id=job['id'])['status'],'ok')
            adb.reset_mock()
            job=queue('phone_request',action='uninstall',value='com.example.test')
            self.assertEqual(action('reject',id=job['id'])['status'],'declined')
            adb.assert_not_awaited()
            self.assertIn('invalid',queue('phone_request',action='launch',value='com.test;id')['status'])
            self.assertIn('error',action('local',op='pull',value='Download/../private'))
            self.assertIn('error',action('local',op='install',value='../bad.apk'))
            job=queue('phone_request',action='launch',value='com.example.test')
            app.controls.pending['expires']=0
            self.assertIn('error',action('approve',id=job['id']))
            adb.assert_not_awaited()
            adb.side_effect = ['package:com.example.test','Success']
            job=queue('phone_request',action='uninstall',value='com.example.test')
            self.assertEqual(action('approve',id=job['id'])['status'],'ok')
            adb.assert_awaited_with('-s',address,'uninstall','--user','0','com.example.test',timeout=90)
            adb.return_value = 'ApplicationExitInfo #0:\n process=com.vkontakte.android reason=4 (CRASH) secret'
            adb.side_effect = None
            events = rpc('tools/call',dict(name='vk_exit_reasons',arguments={}))
            self.assertEqual(json.loads(events['content'][0]['text'])['reason_codes'],[4])
            child = Mock()
            child.poll.return_value = None
            app.tunnel = child
            self.assertIn('message',action('stop'))
            child.terminate.assert_called_once()
            adb.assert_awaited_with('disconnect',address)
            self.assertIn('offline',str(rpc('tools/call',call)))

if __name__ == '__main__':
    unittest.main()
