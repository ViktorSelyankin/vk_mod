"""Edit the UTF-16 binary Android manifest of build 63231."""
from struct import pack, unpack_from, pack_into

REMOVE = {
    'com.google.android.gms.permission.AD_ID',
    'android.permission.ACCESS_ADSERVICES_ATTRIBUTION',
    'android.permission.ACCESS_ADSERVICES_TOPICS',
}
FLAGS = {
    'firebase_analytics_collection_deactivated': True,
    'firebase_crashlytics_collection_enabled': False,
    'firebase_performance_collection_deactivated': True,
    'google_analytics_adid_collection_enabled': False,
}

def patch(data):
    pool_size, count, styles, flags, start = unpack_from('<5I', data, 12)
    if styles or flags or start != 28 + count*4:
        raise ValueError('Unexpected string pool')
    strings = []
    for i in range(count):
        pos = 8 + start + unpack_from('<I', data, 36+i*4)[0]
        size = unpack_from('<H', data, pos)[0]
        strings.append(data[pos+2:pos+2+size*2].decode('utf-16le'))
    pool = bytearray(data[8:8+start])
    body = bytearray(data[8+start:8+pool_size])
    for key in FLAGS:
        pool.extend(pack('<I',len(body)))
        strings.append(key)
        body.extend(pack('<H',len(key))+key.encode('utf-16le')+b'\0\0')
    body.extend(bytes(-len(body)%4))
    pack_into('<II', pool, 4, len(pool)+len(body), len(strings))
    pack_into('<I', pool, 20, len(pool))
    result = bytearray(data[:8])+pool+body
    pos = 8+pool_size
    removed = set()
    added = 0
    while pos < len(data):
        kind, _, size = unpack_from('<HHI',data,pos)
        chunk = data[pos:pos+size]
        pos += size
        if kind == 0x102:
            tag = strings[unpack_from('<I',chunk,20)[0]]
            if tag in ('uses-permission','meta-data'):
                attrs = {strings[unpack_from('<I',chunk,i+4)[0]]:i
                         for i in range(36,len(chunk),20)}
                name = strings[unpack_from('<I',chunk,attrs['name']+16)[0]]
                end = data[pos:pos+24]
                if name in REMOVE or name == 'com.facebook.sdk.AutoLogAppEventsEnabled':
                    if end[:4] != b'\x03\x01\x10\x00' or end[20:24]!=chunk[20:24]:
                        raise ValueError('Unexpected end tag')
                    if name in REMOVE:
                        removed.add(name)
                        pos += 24
                        continue
                    for key, enabled in FLAGS.items():
                        new = bytearray(chunk)
                        pack_into('<II',new,attrs['name']+8,strings.index(key),0x03000008)
                        pack_into('<I',new,attrs['name']+16,strings.index(key))
                        pack_into('<III',new,attrs['value']+8,0xffffffff,0x12000008,
                                  0xffffffff if enabled else 0)
                        result.extend(new+end)
                        added += 1
        result.extend(chunk)
    if removed != REMOVE or added != len(FLAGS):
        raise ValueError('Unexpected manifest')
    pack_into('<I',result,4,len(result))
    return result
