"""Run from the Windows VK-Phone directory. No raw log lines are written."""
import re
import subprocess as sp
import threading
import time
from pathlib import Path

PKG = "re.sova.five"
ADB = str(Path("platform-tools/adb.exe").resolve())
EVENTS = {
    "java_fatal": r"FATAL EXCEPTION",
    "native_fatal": r"Fatal signal",
    "security_exception": r"SecurityException",
    "class_missing": r"NoClassDefFoundError",
    "link_error": r"UnsatisfiedLinkError",
    "vkcore_loaded": r"libvkcore\.so.*: ok",
    "firebase_error": r"FirebaseInstallationsException|Failed to get FIS|invalid configuration.*Firebase",
    "users_store_skip": r"Skip untrusted UsersStore",
    "resource_error": r"No package ID .* found for ID",
    "login_error_hint": r"(?:oauth|auth|login|session).{0,35}(?:failed|error|expired|invalid|denied)|invalid_grant",
    "login_success_hint": r"(?:oauth|auth|login|session).{0,30}(?:success|restored)",
    "login_mention": r"\b(?:oauth|login|authentication|authorization|session)\b",
    "http_denied_hint": r"HTTP\S*\s+(?:401|403)\b",
    "network_error": r"SSLHandshakeException|UnknownHostException|SocketTimeoutException",
}
def events(line):
    return [k for k, pattern in EVENTS.items() if re.search(pattern, line, re.I)]

def main():
    def call(*args, check=True):
        return sp.run([ADB,*args], capture_output=True, timeout=30, check=check,
                      encoding="utf-8", errors="replace").stdout.strip()
    devices = [line.split()[0] for line in call("devices").splitlines() if line.endswith("\tdevice")]
    usb = [s for s in devices if ":" not in s and not s.startswith("adb-")]
    if len(devices)==1:
        serial=devices[0]
    elif len(usb)==1:
        serial=usb[0]
    else:
        raise SystemExit("Connect one phone and authorize USB debugging.")
    def shell(*args, check=True):
        return call("-s",serial,"shell",*args,check=check)
    if shell("am","get-current-user")!="0":
        raise SystemExit("Switch to the main Android profile.")
    listing=shell("pm","list","packages","-U","--user","0",PKG)
    uid=re.search(r"^package:re\.sova\.five\s+uid:(\d+)\s*$",listing,re.M)
    if not uid:
        raise SystemExit("Sova package not found for user 0.")
    intent=["-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-p",PKG]
    resolved=shell("cmd","package","resolve-activity","--brief","--user","0",*intent)
    match=re.search(r"^re\.sova\.five/[\w.$]+$",resolved,re.M)
    if not match:
        raise SystemExit("Sova launcher unavailable. No app stopped.")
    report=Path("sova_trace_"+time.strftime("%Y%m%d_%H%M%S")+".txt")
    records=[]
    started=time.monotonic()
    def note(message):
        records.append(f"{time.monotonic()-started:.2f}s {message}")
    stats=[0]
    def collect(stream):
        for line in stream:
            pid=re.match(r"^\d+-\d+\s+[\d:.]+\s+(\d+)\s+",line)
            if pid:
                stats[0]+=1
                for event in events(line):
                    note("pid="+pid[1]+" "+event)
    # Start at the current device time, retaining logs across PID changes.
    stamp=shell("date","+%s")
    if not stamp.isdigit():
        raise SystemExit("No device time.")
    with sp.Popen([ADB,"-s",serial,"logcat","-v","threadtime","--uid="+uid[1],"-T",stamp+".000"],
                  stdout=sp.PIPE,stderr=sp.DEVNULL,text=True,encoding="utf-8",errors="replace") as log:
        thread=threading.Thread(target=collect,args=(log.stdout,),daemon=True)
        thread.start()
        try:
            time.sleep(0.6)
            if log.poll() is not None:
                raise SystemExit("Logcat unavailable.")
            note("launch_requested")
            result=shell("am","start","-S","-W","--user","0","-n",match[0],*intent,check=False)
            for key,val in re.findall(r"^(Status|LaunchState|TotalTime|WaitTime):\s*(\w+)$",result,re.M):
                if val.isdigit() or val.lower() in ("ok","timeout","cold","warm","hot","unknown"):
                    note(key+"="+val)
            if "Status: ok" not in result:
                note("start_unconfirmed")
            for _ in range(10):
                running=shell("pidof",PKG,check=False)
                note("main_pid="+(running if re.fullmatch(r"[0-9 ]+",running) else "absent"))
                if _ in (0, 3, 9):
                    focus=shell("dumpsys","activity","activities",check=False)
                    screen=re.search(r"(?:mResumedActivity|topResumedActivity)[^\n]*?re\.sova\.five/([\w.$]+)",focus)
                    if screen:
                        note("screen="+screen[1])
                time.sleep(2)
            if log.poll() is not None:
                note("logcat_stopped_early")
        finally:
            if log.poll() is None:
                log.terminate()
            log.wait(timeout=5)
            thread.join(timeout=3)
            note("log_lines="+str(stats[0]))
            report.write_text("\n".join(records)+"\n",encoding="utf-8")
            print(report.resolve())
if __name__=="__main__":
    main()
