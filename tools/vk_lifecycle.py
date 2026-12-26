"""One VK startup on the main profile. No force-stop, no log clearing or raw log export."""
import re
import subprocess as sp
import time
from pathlib import Path

PKG = 'com.vkontakte.android'
ADB = str(Path('platform-tools/adb.exe').resolve())


def exits(raw):
    rows = set()
    for block in re.split(r'(?=ApplicationExitInfo\s*#)', raw):
        def field(regex):
            match = re.search(regex, block)
            return match[1].strip() if match else '?'
        pid = field(r'\bpid=(\d+)')
        if pid != '?' and re.search(r'\bprocess='+re.escape(PKG)+r'(?=\s|$)', block):
            rows.add((field(r'timestamp=([0-9:. -]+)'), pid,
                      field(r'\breason=(\d+)'), field(r'\bstatus=(-?\d+)')))
    return rows


def main():
    def run(*args, timeout=12):
        return sp.run([ADB,*args], text=True, encoding='utf8', errors='replace',
                      capture_output=True, timeout=timeout)
    devices = [line.split()[0] for line in run('devices').stdout.splitlines()
               if line.strip().endswith('\tdevice')]
    matches = [s for s in devices if run('-s',s,'shell','getprop','ro.product.model').stdout.strip()=='V2027']
    if not matches or len({run('-s',s,'shell','getprop','ro.serialno').stdout.strip() for s in matches})>1:
        raise SystemExit('Connect only the V2027.')
    serial = next((s for s in matches if ':' not in s and not s.startswith('adb-')),matches[0])
    def adb(*args):
        return run('-s',serial,'shell',*args)
    if adb('am','get-current-user').stdout.strip()!='0':
        raise SystemExit('Use main profile.')
    report = Path('vk_lifecycle_'+time.strftime('%Y%m%d_%H%M%S')+'.txt')
    start = time.monotonic()
    def note(message):
        line = f'{time.monotonic()-start:.2f}s {message}'
        print(line,flush=True)
        with report.open('a',encoding='utf8') as out:
            print(line,file=out)
    def snapshot():
        ps = adb('ps','-A','-o','PID,NAME')
        names = re.findall(r'^\s*(\d+)\s+('+re.escape(PKG)+r'(?::[\w.]+)?)\s*$',ps.stdout,re.M)
        note('processes='+ (str([(pid,'main' if n==PKG else 'secondary') for pid,n in names])
                            if ps.returncode==0 and 'PID' in ps.stdout else 'unknown'))
        for kind in ('recents','activities'):
            result = adb('dumpsys','activity',kind)
            found = any(PKG+'/' in line and ('Task{' in line or 'ActivityRecord{' in line)
                        or 'A=' in line and PKG in line and 'Task{' in line
                        for line in result.stdout.splitlines())
            note(kind+'_record='+ (str(found) if result.returncode==0 and 'ACTIVITY MANAGER' in result.stdout else 'unknown'))
    def history():
        r=adb('dumpsys','activity','exit-info',PKG)
        if r.returncode or 'ACTIVITY MANAGER' not in r.stdout:
            raise SystemExit('Exit history unavailable')
        return exits(r.stdout)
    snapshot()
    before = history()
    note('baseline_exit_count='+str(len(before)))
    intent=['-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER']
    resolved=adb('cmd','package','resolve-activity','--brief','--user','0',*intent,'-p',PKG)
    component=re.search(r'^com\.vkontakte\.android/[\w.$]+$',resolved.stdout,re.M)
    name=component[0] if component else PKG+'/.MainActivity'
    note('launcher_resolved='+str(bool(component))+' component='+name)
    launch=adb('am','start','--user','0',*intent,'-n',name)
    note('start_accepted='+str(launch.returncode==0 and 'Starting:' in launch.stdout and
                               not re.search('Error|Exception|denied',launch.stdout+launch.stderr)))
    for i in range(12):
        pid=adb('pidof',PKG)
        value=pid.stdout.strip()
        note('main_pid='+(value if re.fullmatch(r'[0-9 ]+',value) else
                          'absent' if pid.returncode==1 and not pid.stderr.strip() else 'unknown'))
        time.sleep(0.65)
    snapshot()
    after=history()
    note('new_exit_count='+str(len(after-before)))
    for stamp,pid,reason,status in sorted(after-before):
        note(f'exit time={stamp} pid={pid} reason={reason} status={status}')
    print(report.resolve())


if __name__=='__main__':
    main()
