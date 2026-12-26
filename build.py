"""Generate an unsigned APK from the exact user-provided VK release."""
import hashlib
import argparse
import struct
import zipfile
from pathlib import Path
from dex import Dex
import manifest

SHA = '1bf356f09cfeee292d3cd27c1e0ffd32b408044a29ad1bbb540ce3f451f29cdd'

def replace(buf, pos, before, after):
    old, new = bytes.fromhex(before), bytes.fromhex(after)
    if len(old) != len(new) or buf[pos:pos+len(old)] != old:
        raise ValueError(f'Unexpected bytes at {pos}')
    buf[pos:pos+len(old)] = new

EXTRA = {'enableActivityAutoTracking','initWebViewReporting','putAppEnvironmentValue',
         'putErrorEnvironmentValue','setUserProfileID','setLocation'}

def telemetry(buf, panel=False):
    dex = Dex(buf)
    targets = {'Lcom/my/tracker/MyTracker;', 'Lio/appmetrica/analytics/AppMetrica;'}
    count = 0
    for (cls, method, proto), off, _, _ in dex.defined(lambda c,f:c in targets):
        if not (panel and method in EXTRA) and not method.startswith(('track','report','pauseSession','resumeSession','sendEventsBuffer')):
            continue
        _,_,_,tries,_,units = struct.unpack_from('<HHHHII',buf,off)
        if tries or proto[0]!='V':
            raise ValueError(method)
        # Keep the original instruction count and a valid final return.
        buf[off+16:off+16+2*units] = b'\x0e\x00'*units
        count += 1
    return dex.finish(), count

def feed(buf):
    # NewsfeedItemMapper.c: replace matched block handlers with null
    # (the same result as unsupported item types). Leave other cases intact.
    for start,end,expected in [
        (4903208,4903226,'5402864e'), # ads
        (4906872,4906886,'1f01e004'), # friend suggestions
        (4908388,4908402,'1f01e904'), # promo button
        (4909170,4909188,'54027c4e'), # group suggestions
    ]:
        replace(buf,start,expected,'12011101')
        buf[start+4:end] = bytes(end-start-4)
    return Dex(buf).finish()

def legacy(buf, reset):
    # NewsEntryFactory.a: take the normal unrecognized-type path on match.
    for pos,reg,jump in [(2148970,0,4),(2148598,0,4),(2149048,1,3),
                         (2148338,0,4),(2148364,0,4)]:
        replace(buf,pos,f'39{reg:02x}{jump:02x}00','00000000')
    if reset:
        # MusicPrefsImpl.c0 reads the daily background restriction dates.
        # Return an empty Long[] locally. Does not change server state.
        if Dex(buf).types[0x62d7] != '[Ljava/lang/Long;':
            raise ValueError('Wrong array type')
        replace(buf,4737516,'6e1035cf02000c001a0163f37120911110000c001100',
                '12002300d762'+'0000'*7+'1100')
    return Dex(buf).finish()

def colors(buf):
    for pos,old in [(10081712,'0a0a0a'),(10081936,'1a1919'),(10081952,'141414'),
                    (10084080,'0a0a0a'),(10084096,'242323')]:
        replace(buf,pos+12,old+'ff','000000ff')
    return buf

def build(source, output, reset, panel=False, private=False):
    if private and not panel:
        raise ValueError("--private requires --panel")
    if hashlib.sha256(source.read_bytes()).hexdigest()!=SHA:
        raise ValueError('Expected VK 10.3 build 63231 with matching SHA-256')
    if panel and reset:
        raise ValueError('Panel build keeps the original audio restriction logic')
    patches = {}
    if panel:
        from mod_build import compile_mod
        with zipfile.ZipFile(source) as apk:
            patches = compile_mod(apk)
    count = 0
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(output,'x') as dst:
        for info in src.infolist():
            name = info.filename
            if name.startswith('META-INF/') and name.upper().endswith(('.RSA','.SF','.DSA','.EC','/MANIFEST.MF')):
                continue
            data = bytearray(patches[name] if name in patches else src.read(info))
            if name == 'AndroidManifest.xml':
                data = manifest.patch(data, private)
            elif name == 'resources.arsc':
                data = colors(data)
            elif name in ('classes.dex','classes11.dex'):
                data,n = telemetry(data,panel)
                count += n
            elif not panel and name == 'classes6.dex':
                data = feed(data)
            elif not panel and name == 'classes12.dex':
                data = legacy(data,reset)
            info.extra = b''
            if info.compress_type == zipfile.ZIP_STORED:
                alignment = 16384 if name.endswith('.so') else 4
                pad = -(dst.fp.tell()+30+len(name.encode())+4)%alignment
                info.extra = struct.pack('<HH',0xcafe,pad)+bytes(pad)
            dst.writestr(info,data,compresslevel=3)
        if panel:
            dst.writestr('classes22.dex',patches['classes22.dex'],compress_type=zipfile.ZIP_DEFLATED)
    if count != (44 if panel else 38):
        raise ValueError(f'Unexpected number of telemetry methods: {count}')
    print('Modified',count,'SDK methods. Local history reset:',reset)

if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('source',type=Path)
    args.add_argument('output',type=Path)
    args.add_argument('--reset-local-history',action='store_true')
    args.add_argument('--panel', action='store_true')
    args.add_argument('--private', action='store_true', help='Remove extra sensitive permissions from the panel build')
    opt = args.parse_args()
    build(opt.source,opt.output,opt.reset_local_history,opt.panel,opt.private)
