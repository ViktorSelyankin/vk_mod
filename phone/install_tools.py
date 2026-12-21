from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO

def download(url, digest=None):
    with urlopen(url, timeout=90) as response:
        data = response.read()
    if digest and sha256(data).hexdigest() != digest:
        raise ValueError('Download checksum mismatch')
    return ZipFile(BytesIO(data))

with download('https://github.com/openai/tunnel-client/releases/download/v0.0.23/'
              'tunnel-client-runtime-v0.0.23-windows-amd64.zip',
              '8e3ec48552c29c9c5fe030c6217afbbf0c92550821ff56b06e1aa89157e983ad') as z:
    exe, = [name for name in z.namelist() if name.endswith('tunnel-client-runtime.exe')]
    Path('tunnel-client-runtime.exe').write_bytes(z.read(exe))

with download('https://dl.google.com/android/repository/platform-tools-latest-windows.zip') as z:
    for name in ['adb.exe','AdbWinApi.dll','AdbWinUsbApi.dll','NOTICE.txt']:
        z.extract('platform-tools/'+name)

with download('https://github.com/Genymobile/scrcpy/releases/download/v5.1/'
              'scrcpy-win64-v5.1.zip',
              'c605b06a5875f54dcceecc499dcee0eca0e3102ecfacf738660c12dbcbdc78d4') as z:
    z.extractall()
for folder in ('Send','Received'):
    Path(folder).mkdir(exist_ok=True)
