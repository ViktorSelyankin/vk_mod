"""Read-only USB backup for an unlocked Android screen. Run from VK-Phone folder.
Only primary shared storage and Sova APKs. No private app data or SD card.
Keep output outside repositories. Requires Python 3.9+ and recent platform-tools.
"""
import hashlib
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path

adb = Path("platform-tools/adb.exe").resolve()
issues = []

def run(command, output=None):
    p = subprocess.run([str(adb), "-d", "shell", "-T", command],
                       stdout=output or subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode or p.stderr.strip():
        issues.append(command + " rc=" + str(p.returncode) + " " +
                      p.stderr.decode("utf8", "replace"))
    return (p.stdout or b"").decode("utf8", "replace").strip()

def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()

def backup(dest):
    if run("getprop ro.product.model").upper() != "V2027" or run(
            "am get-current-user") != "0" or run("test -d /sdcard/Android && echo ok") != "ok":
        sys.exit("Check USB, V2027, ADB permission and unlocked primary profile.")
    print("Checking space (GiB available):", shutil.disk_usage(dest).free // 2**30)
    usage = run("du -sk /sdcard/.").split()
    if usage and usage[0].isdigit():
        size = int(usage[0]) * 1024
        if size + 2**31 > shutil.disk_usage(dest).free:
            sys.exit("Insufficient space. Choose a larger disk.")
    else:
        issues.append("Storage size unknown")
    root = dest / datetime.now().strftime("Vivo-%Y%m%d-%H%M%S")
    root.mkdir()
    print(root, flush=True)
    count = apks = 0
    try:
        packages = run("pm list packages -3 --user 0")
        (root / "packages.txt").write_text(packages, encoding="utf8")
        paths = run("pm path --user 0 re.sova.five").splitlines()
        for line in paths:
            if not line.startswith("package:/") or not line.endswith(".apk"):
                issues.append("Unexpected package path")
                continue
            path = line[8:]
            name = path.split("/")[-1]
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+[.]apk", name):
                issues.append("APK name skipped")
                continue
            target = root / ("Sova-" + name)
            with target.open("xb") as out:
                run("cat " + shlex.quote(path), out)
            with target.open("rb") as src:
                if run("sha256sum " + shlex.quote(path)).split()[:1] == [digest(src)]:
                    apks += 1
                else:
                    issues.append("Bad APK: " + name)
        if not apks or not (root / "Sova-base.apk").exists():
            issues.append("Missing Sova base APK")
        print("Verified APKs:", apks, "Copying shared storage...", flush=True)
        archive = root / "shared.tar"
        with archive.open("xb") as out:
            run("cd /sdcard && tar -cf - .", out)
        print("Comparing phone and archive SHA-256...", flush=True)
        manifest = root / "phone.sha256"
        with manifest.open("xb") as out:
            run("cd /sdcard && find . -type f -exec sha256sum {} +", out)
        expected = {}
        for line in manifest.read_bytes().decode("utf8", "replace").splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})  [.]/(.+)", line)
            if match:
                expected[match[2]] = match[1]
            else:
                issues.append("Unparsed manifest line")
        with tarfile.open(archive, "r|") as tar:
            for entry in tar:
                if entry.isdir():
                    continue
                if not entry.isfile():
                    issues.append("Special file: " + entry.name)
                    continue
                with tar.extractfile(entry) as src:
                    if digest(src) == expected.pop(entry.name.removeprefix("./"), None):
                        count += 1
                    else:
                        issues.append("Changed or unverified: " + entry.name)
        issues.extend("Missing: " + name for name in expected)
        if not count:
            issues.append("No shared files verified")
    except BaseException:
        issues.append("Interrupted or incomplete")
        raise
    finally:
        summary = f"Verified files={count} Sova APKs={apks} Issues={len(issues)}"
        print(summary)
        print("Private app data and other volumes excluded. Do not reset.")
        (root / "report.txt").write_text(summary + "\nPrivate app data and other volumes excluded.\n"
                                         + "\n".join(issues), encoding="utf8", errors="replace")
    return int(bool(issues))

if __name__ == "__main__":
    sys.exit(backup(Path(sys.argv[1]).resolve()))
