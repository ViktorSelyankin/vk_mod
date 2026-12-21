import unittest
from struct import pack
from verify import AXMLPrinter
import manifest as m


def fixture():
    # Minimal UTF-16 Android binary XML with resource-mapped attribute names.
    strings = ['label', 'name', 'exported', 'authorities', 'value', m.ANDROID,
               'manifest', 'application', 'uses-permission', 'meta-data', 'activity',
               'provider', 'intent-filter', 'action', 'category', m.FACEBOOK, *sorted(m.REMOVE)]
    idx = strings.index
    body = bytearray()
    offsets = bytearray()
    for s in strings:
        offsets.extend(pack('<I', len(body)))
        body.extend(pack('<H', len(s)) + s.encode('utf-16le') + bytes(2))
    body.extend(bytes(-len(body) % 4))
    start = 28 + len(offsets)
    pool = pack('<HH6I', 1, 28, start+len(body), len(strings), 0, 0, start, 0) + offsets + body
    resources = pack('<HH6I', 0x180, 8, 28, 0x1010001, 0x1010003, 0x1010010, 0x1010018, 0x1010024)
    null = 0xffffffff

    def node(tag, attrs=b'', children=b''):
        head = pack('<4I', 1, null, null, idx(tag))
        return (pack('<HHI', 0x102, 16, 36+len(attrs)) + head +
                pack('<6H', 20, 20, len(attrs)//20, 0, 0, 0) + attrs + children +
                pack('<HHI', 0x103, 16, 24) + head)

    def name(s):
        return pack('<5I', idx(m.ANDROID), 1, idx(s), 0x03000008, idx(s))

    permissions = b''.join(node('uses-permission', name(s)) for s in m.REMOVE)
    flag = node('meta-data', name(m.FACEBOOK) + pack('<5I', idx(m.ANDROID), 4, null, 0x12000008, null))
    xml = node('manifest', children=permissions + node('application', children=flag))
    ns = pack('<HH5I', 0x100, 16, 24, 1, null, idx('name'), idx(m.ANDROID))
    content = pool + resources + ns + xml + b'\x01' + ns[1:]
    return bytearray(pack('<HHI', 3, 8, 8+len(content)) + content)


class ManifestTest(unittest.TestCase):
    def test_components(self):
        for enabled in (False, True):
            root = AXMLPrinter(bytes(m.patch(fixture(), enabled))).get_xml_obj()
            app = root.find('application')
            attr = '{' + m.ANDROID + '}'
            self.assertEqual(root.findall('uses-permission'), [])
            tags = app.findall('meta-data')
            self.assertEqual(len(tags), len(m.FLAGS))
            self.assertEqual({x.get(attr+'name'): x.get(attr+'value') for x in tags},
                             {k: str(v).lower() for k, v in m.FLAGS.items()})
            self.assertEqual(len(app.findall('activity')), int(enabled))
            self.assertEqual(len(app.findall('provider')), int(enabled))
            if enabled:
                self.assertEqual(app.find('provider').get(attr+'exported'), 'false')
                self.assertEqual(app.find('provider').get(attr+'authorities'), m.EXTRA[2])
                self.assertEqual(app.find('activity/intent-filter/category').get(attr+'name'), m.EXTRA[5])


class FeedTest(unittest.TestCase):
    def test_instrumentation(self):
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        from settings import compile_mod, ROOT
        from verify import check_hooks, Dex

        if not shutil.which('smali'):
            self.skipTest('Install smali 2.5.2 to assemble the test fixture')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'mapper.dex'
            subprocess.run(['smali', 'a', ROOT/'tests/Mapper.smali', '-o', path], check=True)
            data = path.read_bytes()
        first = data.index(bytes.fromhex('5432'))
        patched, ui = compile_mod(data, first, first + 6)
        check_hooks(patched)
        self.assertIn('Llocal/vkmod/Settings;', Dex(ui).types)
        for field in ('0000', '0100'):
            self.assertIn(bytes.fromhex('11025432' + field + '1102'), patched)
