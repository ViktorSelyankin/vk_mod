"""Static post-build checks. Also run apksigner verify separately."""
import hashlib
import struct
import sys
import zipfile
import zlib
from loguru import logger
logger.remove()
from androguard.core.axml import AXMLPrinter
from manifest import FLAGS, REMOVE, EXTRA
from dex import Dex

def check(ok, label):
    if not ok:
        raise ValueError(label)

def check_hooks(data):
    dex = Dex(data)
    for name in ('ads', 'groups'):
        idx = dex.methods.index(('Llocal/vkmod/Filters;', name, 'Z'))
        # invoke-static, move-result v2, if-eqz +4, const/4 0, return-object, iget-object
        pattern = struct.pack('<3H', 0x71, idx, 0) + bytes.fromhex('0a02380204001202110254')
        check(data.count(pattern) == 1, name)


def verify(path):
    attr = '{http://schemas.android.com/apk/res/android}'
    with zipfile.ZipFile(path) as apk:
        check(apk.testzip() is None, 'ZIP CRC')
        root = AXMLPrinter(apk.read('AndroidManifest.xml')).get_xml_obj()
        check(root.get('package')=='com.vkontakte.android' and root.get(attr+'versionCode')=='63231','version')
        check(not REMOVE.intersection(x.get(attr+'name') for x in root.findall('uses-permission')), 'ad permissions')
        tags = root.find('application').findall('meta-data')
        for name,value in FLAGS.items():
            check([x.get(attr+'value') for x in tags if x.get(attr+'name')==name]==[str(value).lower()],name)
        settings = 'classes22.dex' in apk.namelist()
        if settings:
            app = root.find('application')
            for tag, name, exported in [('activity', EXTRA[0], 'true'), ('provider', EXTRA[1], 'false')]:
                nodes = [x for x in app.findall(tag) if x.get(attr+'name') == name]
                check(len(nodes) == 1 and nodes[0].get(attr+'exported') == exported, name)
            check(nodes[0].get(attr+'authorities') == EXTRA[2], 'provider authority')
            ui = Dex(apk.read('classes22.dex'))
            classes = {ui.types[x[0]] for x in ui.classes}
            check({'Llocal/vkmod/Settings;', 'Llocal/vkmod/Filters;'} <= classes, 'UI classes')
        count = methods = 0
        for item in apk.infolist():
            if item.compress_type == 0:
                apk.fp.seek(item.header_offset+26)
                offset = item.header_offset+30+sum(struct.unpack('<HH',apk.fp.read(4)))
                check(offset%4==0,item.filename)
            if not item.filename.endswith('.dex'):
                continue
            data = apk.read(item)
            check(hashlib.sha1(data[32:]).digest()==data[12:32],item.filename)
            check(zlib.adler32(data[12:])==struct.unpack_from('<I',data,8)[0],item.filename)
            count += 1
            if item.filename in ('classes.dex','classes11.dex'):
                d = Dex(data)
                for (cls,name,proto),off,_,_ in d.defined(lambda c,f:c in
                    ('Lcom/my/tracker/MyTracker;','Lio/appmetrica/analytics/AppMetrica;')):
                    if name.startswith(('track','report','pauseSession','resumeSession','sendEventsBuffer')):
                        check(data[off+16:off+18]==b'\x0e\0',name)
                        methods += 1
            if item.filename=='classes6.dex':
                if settings:
                    check_hooks(data)
                    continue
                for off in (4903208,4906872,4908388,4909170):
                    check(data[off:off+4]==bytes.fromhex('12011101'),off)
            if item.filename=='classes12.dex':
                for off in (2148970,2148598,2149048,2148338,2148364):
                    check(data[off:off+4]==bytes(4),off)
                print('Empty local restriction history:',data[4737516:4737522]==bytes.fromhex('12002300d762'))
        check((count,methods)==(21+settings,38),(count,methods))
        print('OK: ZIP, manifest, alignment, DEX checksums, 38 SDK methods, feed patches')

if __name__ == '__main__':
    verify(sys.argv[1])
