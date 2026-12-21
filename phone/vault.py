"""One Windows user-scoped DPAPI credential pair for VK Phone."""
import ctypes as ct
import json
import os
from pathlib import Path
import re
import tempfile


class Blob(ct.Structure):
    _fields_ = [('size', ct.c_uint32), ('data', ct.c_void_p)]


def _crypt(data, protect):
    if os.name != 'nt':
        raise OSError('Windows DPAPI required')
    source = ct.create_string_buffer(data)
    in_blob = Blob(len(data), ct.addressof(source))
    dest = Blob()
    api = ct.WinDLL('crypt32.dll', use_last_error=True)
    fn = api.CryptProtectData if protect else api.CryptUnprotectData
    fn.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p,
                   ct.c_void_p, ct.c_uint32, ct.POINTER(Blob)]
    fn.restype = ct.c_int
    free = ct.WinDLL('kernel32.dll').LocalFree
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. Do not enable LOCAL_MACHINE.
        if not fn(ct.byref(in_blob), None, None, None, None, 1, ct.byref(dest)):
            raise ct.WinError(ct.get_last_error())
        return ct.string_at(dest.data, dest.size)
    finally:
        ct.memset(ct.addressof(source), 0, len(data))
        if dest.data:
            ct.memset(dest.data, 0, dest.size)
            free(dest.data)


def path():
    base = Path(os.environ.get('LOCALAPPDATA',''))
    if not base.is_absolute():
        raise OSError('No local profile')
    return base / 'VKPhone' / 'tunnel.dpapi'


def valid(tid, key):
    if not (isinstance(tid, str) and isinstance(key, str)
            and re.fullmatch(r'tunnel_[a-zA-Z0-9_-]{6,128}', tid)
            and re.fullmatch(r'sk-[!-~]{8,2048}', key)):
        raise ValueError('Invalid tunnel credentials')
    return tid, key


def save(tid, key):
    sealed = _crypt(json.dumps(valid(tid, key)).encode(), True)
    dest = path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(sealed)
            f.close()
            os.replace(temp, dest)
        finally:
            f.close()
            temp.unlink(missing_ok=True)


def load():
    return valid(*json.loads(_crypt(path().read_bytes(), False)))
