"""Edit the UTF-16 binary Android manifest of build 63231."""
from struct import pack, unpack_from, pack_into

REMOVE = {
    'com.google.android.gms.permission.AD_ID',
    'android.permission.ACCESS_ADSERVICES_ATTRIBUTION',
    'android.permission.ACCESS_ADSERVICES_TOPICS',
}
FACEBOOK = 'com.facebook.sdk.AutoLogAppEventsEnabled'
FLAGS = {
    FACEBOOK: False,
    'com.facebook.sdk.AdvertiserIDCollectionEnabled': False,
    'firebase_analytics_collection_deactivated': True,
    'firebase_crashlytics_collection_enabled': False,
    'firebase_performance_collection_deactivated': True,
    'google_analytics_adid_collection_enabled': False,
}

def patch(data, settings=False):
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
    for key in (*FLAGS, *(EXTRA if settings else ())):
        pool.extend(pack('<I',len(body)))
        strings.append(key)
        body.extend(pack('<H',len(key))+key.encode('utf-16le')+b'\0\0')
    body.extend(bytes(-len(body)%4))
    pack_into('<II', pool, 4, len(pool)+len(body), len(strings))
    pack_into('<I', pool, 20, len(pool))
    result = bytearray(data[:8])+pool+body
    pos = 8+pool_size
    if settings:
        size = unpack_from('<I', data, pos+4)[0]
        resources = unpack_from(f'<{(size-8)//4}I', data, pos+8)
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
                if name in REMOVE or name in FLAGS:
                    if end[:4] != b'\x03\x01\x10\x00' or end[20:24]!=chunk[20:24]:
                        raise ValueError('Unexpected end tag')
                    if name in REMOVE:
                        removed.add(name)
                        pos += 24
                        continue
                    pos += 24
                    if name != FACEBOOK:
                        continue
                    for key, enabled in FLAGS.items():
                        new = bytearray(chunk)
                        pack_into('<II',new,attrs['name']+8,strings.index(key),0x03000008)
                        pack_into('<I',new,attrs['name']+16,strings.index(key))
                        pack_into('<III',new,attrs['value']+8,0xffffffff,0x12000008,
                                  0xffffffff if enabled else 0)
                        result.extend(new+end)
                        added += 1
                    continue
        if settings and kind == 0x103 and strings[unpack_from('<I', chunk, 20)[0]] == 'application':
            result.extend(components(strings, resources))
        result.extend(chunk)
    if removed != REMOVE or added != len(FLAGS):
        raise ValueError('Unexpected manifest')
    pack_into('<I',result,4,len(result))
    return result

ANDROID = 'http://schemas.android.com/apk/res/android'
EXTRA = ('local.vkmod.Settings', 'local.vkmod.Filters', 'com.vkontakte.android.vkmod.filters',
         'VK Mod', 'android.intent.action.MAIN', 'android.intent.category.LAUNCHER')


def components(strings, resources):
    # Attribute names must refer to the resource-mapped entries in the pool.
    idx = strings.index
    none = 0xffffffff

    def element(tag, attributes, children=b''):
        attrs = bytearray()
        for resource, value in sorted(attributes.items()):
            if isinstance(value, bool):
                raw, kind, typed = none, 0x12000008, none if value else 0
            else:
                raw = typed = idx(value)
                kind = 0x03000008
            attrs.extend(pack('<5I', idx(ANDROID), resources.index(resource), raw, kind, typed))
        node = pack('<4I', 0, none, none, idx(tag))
        start = pack('<HHI', 0x102, 16, 36+len(attrs)) + node
        end = pack('<HHI', 0x103, 16, 24) + node
        return start + pack('<6H', 20, 20, len(attributes), 0, 0, 0) + attrs + children + end

    name, label, exported, authorities = 0x01010003, 0x01010001, 0x01010010, 0x01010018
    activity, provider, authority, title, main, launcher = EXTRA
    intent = element('intent-filter', {}, element('action', {name: main}) +
                     element('category', {name: launcher}))
    return (element('provider', {name: provider, exported: False, authorities: authority}) +
            element('activity', {name: activity, label: title, exported: True}, intent))
