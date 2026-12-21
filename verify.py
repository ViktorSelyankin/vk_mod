"""Static post-build checks. Also run apksigner verify separately."""
import hashlib
import struct
import sys
import zipfile
import zlib
from loguru import logger
logger.remove()
from androguard.core.axml import AXMLPrinter
from manifest import FLAGS, REMOVE
from dex import Dex

def check(ok, label):
    if not ok:
        raise ValueError(label)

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
                for off in (4903208,4906872,4908388,4909170):
                    check(data[off:off+4]==bytes.fromhex('12011101'),off)
            if item.filename=='classes12.dex':
                for off in (2148970,2148598,2149048,2148338,2148364):
                    check(data[off:off+4]==bytes(4),off)
                print('Empty local restriction history:',data[4737516:4737522]==bytes.fromhex('12002300d762'))
        check((count,methods)==(21,38),(count,methods))
        print('OK: ZIP, manifest, alignment, 21 DEX checksums, 38 SDK methods, feed patches')

if __name__ == '__main__':
    verify(sys.argv[1])
