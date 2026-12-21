import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch
from starlette.testclient import TestClient
import app


class PhoneTest(unittest.TestCase):
    def setUp(self):
        app.origin = 'http://127.0.0.1:16789'
        app.closing = False
        app.target = None
        app.tunnel = None
        app.server = Mock()
        app.lock = asyncio.Lock()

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
            self.assertEqual({t['name'] for t in tools},{'vk_phone_status','vk_exit_reasons'})
            call = dict(name='vk_phone_status',arguments={})
            self.assertIn('offline',str(rpc('tools/call',call)))
            self.assertIn('message',action('pair',address=address,pin='123456'))
            self.assertEqual(action('connect',address=address)['vk_build'],'63231')
            result = str(rpc('tools/call',call))
            self.assertIn('V2027',result)
            self.assertNotIn('secret',result)
            self.assertNotIn(address,result)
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
