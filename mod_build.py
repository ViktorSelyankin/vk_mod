"""Compile the UI and rewrite the five pinned VK dex files using JDK 21."""
from pathlib import Path
import tempfile
import os
import subprocess
import hashlib
import urllib.request

MAVEN = 'https://repo.maven.apache.org/maven2/'
TOOLS = [
    ('com/google/android/android/4.1.1.4/android-4.1.1.4.jar','84072541cbb711eff89f7277100ff854929a446dba7ceb1b195c340e0b4fd3cb'),
    ('org/eclipse/jdt/ecj/3.37.0/ecj-3.37.0.jar','cde026ff966b48b5e5f148b6f041ceff3cf4f85cf75155f4ec0f40e4ee14b545'),
    ('org/smali/dexlib2/2.5.2/dexlib2-2.5.2.jar','5a5c8982d8bd7d6e3bb1a0713049e3c78b719ec32b20f6b619885cec30a0dd61'),
    ('com/google/guava/guava/27.1-android/guava-27.1-android.jar','686404f2d1d4d221911f96bd627ff60dac2226a5dfa6fb8ba517073eb97ec0ef'),
    ('https://storage.googleapis.com/r8-releases/raw/8.3.37/r8.jar','900dfbc649519969fc5a4c7520d6b7355338e565fa1249874e0190b8d61b1199'),
]

def tools():
    cache = Path(os.getenv('VK_JARS',Path.home()/'.vk-mod-tools'))
    cache.mkdir(parents=True,exist_ok=True)
    for url, sha in TOOLS:
        jar = cache/url.split('/')[-1]
        if not jar.exists():
            payload = urllib.request.urlopen(url if url.startswith('https:') else MAVEN+url,timeout=90).read()
            if hashlib.sha256(payload).hexdigest()!=sha:
                raise ValueError(jar.name)
            jar.write_bytes(payload)
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=sha:
            raise ValueError(jar.name)
        yield str(jar.resolve())

def compile_mod(apk):
    android, ecj, dexlib, guava, r8 = tools()
    source = Path(__file__).resolve().parent/'mod'
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        def run(*cmd):
            subprocess.run(['java','-Xmx1500m',*cmd],check=True)
        compiler = ['-jar',ecj,'-proc:none','-encoding','UTF-8','-d',work]
        cp = os.pathsep.join([dexlib,guava,work])
        run(*compiler,'-17','-cp',cp,source/'Patch.java')
        run(*compiler,'-1.8','-cp',android,source/'Panel.java')
        run('-cp',r8,'com.android.tools.r8.D8','--min-api','28','--lib',android,
            '--output',work,*sorted((root/'vkmod').glob('*.class')))
        primary = root/'primary'
        primary.mkdir()
        files = [primary/'classes.dex'] + [root/f'classes{i}.dex' for i in (6,11,12,15)]
        for f in files:
            f.write_bytes(apk.read(f.name))
        run('-cp',cp,'Patch',*files)
        return {**{f.name:Path(str(f)+'.new').read_bytes() for f in files},
                'classes22.dex':(root/'classes.dex').read_bytes()}
