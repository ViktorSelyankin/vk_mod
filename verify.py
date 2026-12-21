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
from build import EXTRA
from collections import Counter

def check(ok, label):
    if not ok:
        raise ValueError(label)

def check_panel(filename,data):
    d=Dex(data)
    cls='Lvkmod/Panel;'
    count,start=struct.unpack_from('<II',data,80)
    fields={i:d.strings[n] for i,(c,t,n) in enumerate(
        struct.iter_unpack('<HHI',data[start:start+8*count]))
        if d.types[c]==cls and d.types[t]=='Z'}
    def body(owner,name):
        offsets=[off for (_,m,_),off,_,_ in d.defined(lambda c,f:c==owner) if m==name]
        check(len(offsets)==1,name)
        off=offsets[0]
        size=struct.unpack_from('<I',data,off+12)[0]
        return data[off+16:off+16+size*2]
    if filename=='classes22.dex':
        check(set(fields.values())==set('ads promo shops groups friends authors music apps'.split()),'panel flags')
        for method in ('attach','open','load'):
            check(body(cls,method),method)
    elif filename=='classes15.dex':
        for owner,name,i in [('MainActivity','onPostResume',6),('VKApplication','onCreate',0)]:
            b=body('Lcom/vkontakte/android/'+owner+';',name)
            check(b[i:i+2]==bytes.fromhex('7110') and
                  d.methods[struct.unpack_from('<H',b,i+2)[0]]==(cls,'attach','VL'),name)
    elif filename=='classes11.dex':
        for name in ('setAdvIdentifiersTracking','setDataSendingEnabled','setLocationTracking'):
            check(body('Lio/appmetrica/analytics/AppMetrica;',name)[:2]==bytes.fromhex('1201'),name)
    else:
        modern=filename=='classes6.dex'
        b=body('Lxsna/dmh0;','c') if modern else body('Lcom/vk/dto/newsfeed/entries/a;','a')
        found=Counter()
        for i in range(4,len(b)-8,2):
            if b[i]!=0x63 or b[i-4]!=0x38:
                continue
            field=fields.get(struct.unpack_from('<H',b,i+2)[0])
            if field:
                check(b[i+4]==0x39 and b[i-3]==b[i+1]==b[i+5],field)
                check(b[i-2:i]==(b'\x08\0' if modern else b'\x04\0'),field)
                if modern:
                    check(b[i+6:i+12]==bytes.fromhex('040012011101'),field)
                found[field]+=1
        expected='ads promo friends groups groups groups music music apps shops' if modern else (
            'ads promo friends groups groups music music music apps apps shops authors')
        check(found==Counter(expected.split()),found)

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
        panel='classes22.dex' in apk.namelist()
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
                    if (panel and name in EXTRA) or name.startswith(('track','report','pauseSession','resumeSession','sendEventsBuffer')):
                        check(data[off+16:off+18]==b'\x0e\0',name)
                        methods += 1
            if panel:
                if item.filename in ('classes6.dex','classes11.dex','classes12.dex','classes15.dex','classes22.dex'):
                    check_panel(item.filename,data)
                continue
            if item.filename=='classes6.dex':
                for off in (4903208,4906872,4908388,4909170):
                    check(data[off:off+4]==bytes.fromhex('12011101'),off)
            if item.filename=='classes12.dex':
                for off in (2148970,2148598,2149048,2148338,2148364):
                    check(data[off:off+4]==bytes(4),off)
                print('Empty local restriction history:',data[4737516:4737522]==bytes.fromhex('12002300d762'))
        check((count,methods)==((22,44) if panel else (21,38)),(count,methods))
        print(f'OK: ZIP, manifest, alignment, {count} DEX checksums, {methods} SDK methods, feed patches, panel={panel}')

if __name__ == '__main__':
    verify(sys.argv[1])
