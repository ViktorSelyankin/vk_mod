import struct
import zlib
import hashlib

class Dex:
    def __init__(self, data):
        self.data = data
        def table(at, fmt):
            count, offset = struct.unpack_from('<II', data, at)
            return struct.iter_unpack(fmt, data[offset:offset+count*struct.calcsize(fmt)])
        def string(at):
            while data[at] >= 128:
                at += 1
            return data[at+1:data.index(b'\0', at+1)].decode('utf8','replace')
        self.strings = [string(i) for i, in table(56,'<I')]
        self.types = [self.strings[i] for i, in table(64,'<I')]
        proto = [self.strings[i] for i,_,_ in table(72,'<III')]
        self.methods = [(self.types[c], self.strings[n], proto[p]) for c,p,n in table(88,'<HHI')]
        self.classes = list(table(96,'<8I'))

    def defined(self, match):
        for c,_,_,_,source,_,pos,_ in self.classes:
            name = self.types[c]
            file = self.strings[source] if source < len(self.strings) else ''
            if not pos or not match(name,file):
                continue
            def read():
                nonlocal pos
                result = shift = 0
                while True:
                    b = self.data[pos]
                    pos += 1
                    result |= (b & 127) << shift
                    if b < 128:
                        return result
                    shift += 7
            a,b,d,v = read(),read(),read(),read()
            for _ in range((a+b)*2):
                read()
            for count in (d,v):
                idx = 0
                for _ in range(count):
                    idx += read()
                    flags, code = read(), read()
                    if code:
                        yield self.methods[idx],code,file,flags

    def finish(self):
        self.data[12:32] = hashlib.sha1(self.data[32:]).digest()
        struct.pack_into('<I',self.data,8,zlib.adler32(self.data[12:]))
        return self.data
