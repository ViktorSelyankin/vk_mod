"""Read-only network checks for an already running VK Phone. No API key."""
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import tempfile
import time


def health():
    found = 0
    for path in Path(tempfile.gettempdir()).glob('vk-phone-*/health.url'):
        conn = None
        try:
            url = path.read_text(encoding='ascii').strip()
            m = re.fullmatch(r'http://127\.0\.0\.1:(\d{1,5})',url)
            if not m or not 1024 <= int(m[1]) <= 65535:
                continue
            conn = http.client.HTTPConnection('127.0.0.1',int(m[1]),timeout=2)
            conn.request('GET','/health?details=true')
            res = conn.getresponse()
            if res.status != 200:
                continue
            report = json.loads(res.read(262144))
            if report.get('schema_version') != 1:
                continue
            cp = report['components']['control-plane']
            d = cp['details']
            found += 1
            print('Client',found)
            for k in ('state','status','reason_code'):
                v = cp.get(k)
                if isinstance(v,str) and re.fullmatch('[a-z0-9_-]{1,48}',v):
                    print(k,v)
            for k in ('configured_wait_seconds','effective_wait_seconds','deadline_seconds',
                      'current_poll_age_seconds','consecutive_failures'):
                if type(d.get(k)) in (int,float):
                    print(k,d[k])
            print('Observed success:',bool(d.get('last_success')))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException):
            continue
        finally:
            if conn:
                conn.close()
    if not found:
        print('No live local health URL found. Keep VK Phone and its tunnel running.')


def check():
    health()
    names = ('CONTROL_PLANE_HTTP_PROXY','TUNNEL_CLIENT_HTTP_PROXY','HTTPS_PROXY',
             'HTTP_PROXY','NO_PROXY','CONTROL_PLANE_BASE_URL')
    print('Environment flags:',', '.join(k for k in names if os.getenv(k)) or 'none')
    if os.name=='nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                     r'Software\Microsoft\Windows\CurrentVersion\Internet Settings') as key:
                print('Windows manual proxy enabled:',bool(winreg.QueryValueEx(key,'ProxyEnable')[0]))
        except OSError:
            print('Windows manual proxy: unknown')
    # No auth, no retries, no redirects. Do not ignore a configured proxy.
    if any(os.getenv(k) for k in names if k!='NO_PROXY'):
        print('Custom network settings present. Direct test skipped.')
        return
    host='api.openai.com'
    stage='DNS'
    start=time.monotonic()
    try:
        socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
        print('DNS OK')
        stage='TCP'
        with socket.create_connection((host,443),timeout=8) as sock:
            print('TCP OK')
            stage='TLS'
            with ssl.create_default_context().wrap_socket(sock,server_hostname=host) as tls:
                print('TLS OK')
                stage='HTTP'
                tls.sendall(b'GET /v1/models HTTP/1.1\r\nHost: api.openai.com\r\nConnection: close\r\n\r\n')
                response=http.client.HTTPResponse(tls)
                response.begin()
                print('HTTP',response.status,'(401 is expected without an API key)')
    except (OSError,http.client.HTTPException) as exc:
        print(stage,'failed:',type(exc).__name__)
    print('Elapsed seconds:',round(time.monotonic()-start,1))
    health()


if __name__=='__main__':
    check()
