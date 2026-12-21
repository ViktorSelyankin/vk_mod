"""Build the settings DEX and instrument VK's modern news mapper."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
MAVEN = 'https://repo.maven.apache.org/maven2/'
JARS = {
    'org/eclipse/jdt/ecj/3.38.0/ecj-3.38.0.jar': '97c566b120009c203a2fc8b291f4a9adbc171cf1ccb70f06f6b4e1828c00ce8e',
    'com/google/android/android/4.1.1.4/android-4.1.1.4.jar': '84072541cbb711eff89f7277100ff854929a446dba7ceb1b195c340e0b4fd3cb',
    'org/smali/dexlib2/2.5.2/dexlib2-2.5.2.jar': '5a5c8982d8bd7d6e3bb1a0713049e3c78b719ec32b20f6b619885cec30a0dd61',
    'com/google/guava/guava/27.1-android/guava-27.1-android.jar': '686404f2d1d4d221911f96bd627ff60dac2226a5dfa6fb8ba517073eb97ec0ef',
    'https://storage.googleapis.com/r8-releases/raw/8.3.37/r8.jar': '900dfbc649519969fc5a4c7520d6b7355338e565fa1249874e0190b8d61b1199',
}


def dependencies():
    folder = ROOT / 'out' / 'tools'
    folder.mkdir(parents=True, exist_ok=True)
    for url, digest in JARS.items():
        path = folder / Path(url).name
        if not path.exists():
            urllib.request.urlretrieve(url if url.startswith('https:') else MAVEN + url, path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Checksum mismatch: {path}')
        yield path


def compile_mod(feed, ads=4903208, groups=4909170):
    import os
    ecj, android, dexlib, guava, r8 = dependencies()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = ROOT / 'mod'
        cp = os.pathsep.join(map(str, (work, dexlib, guava)))

        def run(*args):
            subprocess.run(['java', *args], check=True, cwd=work)

        run('-jar', ecj, '-17', '-cp', cp, '-d', work, src/'Patch.java')
        run('-jar', ecj, '-encoding', 'UTF-8', '-1.8', '-cp', android, '-d', work, src/'Settings.java', src/'Filters.java')
        run('-cp', r8, 'com.android.tools.r8.D8', '--min-api', '24', '--lib', android,
            *sorted(work.glob('local/vkmod/*.class')))
        (work/'in.dex').write_bytes(feed)
        run('-cp', cp, 'Patch', 'in.dex', 'out.dex', str(ads), str(groups))
        return (work/'out.dex').read_bytes(), (work/'classes.dex').read_bytes()
