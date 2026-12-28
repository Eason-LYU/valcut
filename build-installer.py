"""Create a clean staging area from verified runtime files. No models or project data."""
from pathlib import Path
from collections import defaultdict
import argparse,hashlib,json,os,re,shutil,subprocess
ROOT=Path(__file__).resolve().parent
APP='VALCUT.exe Studio.xaml Montage.xaml Reference.xaml Mixer.xaml Director.xaml conversation.py palette.json Models.xaml montage.py director.py reference.py rhythm.py run.cmd config.json catalog.json media.py detect.py combat.py ocr.py review.py review.html render.py model_store.py backends.py vlm.py evidence.py highlights.py README.md README.en.md BUILD.md THIRD-PARTY.md LICENSE PRIVACY.md CODE_SIGNING.md CONTRIBUTING.md i18n.json localize.py'.split()

def release_version():
    source=(ROOT/'Version.cs').read_text(encoding='utf-8-sig')
    version,=re.findall(r'public const string Number = "([0-9]+\.[0-9]+\.[0-9]+)";',source)
    if any(str(int(n))!=n or int(n)>65534 for n in version.split('.')):
        raise ValueError('Invalid Windows release number in Version.cs')
    # Catch stale badges and titles before spending time on NSIS compression.
    literal=re.compile(r'\bVALCUT[\s/·-]*v?\d+\.\d+',re.I)
    for pattern in ('*.cs','*.xaml','i18n.json'):
        for file in ROOT.glob(pattern):
            if file.name.startswith('test_'):continue  # Release parser fixtures contain sample versions.
            if literal.search(file.read_text(encoding='utf-8-sig')):
                raise ValueError(f'Hard-coded VALCUT version in {file.name}. Use AppVersion or appVersion.')
    return version

VERSION=release_version()

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def stage(assets):
    stage=ROOT/'build'/'app'
    stage.mkdir(parents=True,exist_ok=True)
    (ROOT/'dist').mkdir(exist_ok=True)
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8-sig'))
    if cfg['names'] or cfg['fixed_player'] or cfg['model']['backend']!='bundled':
        raise ValueError('Build only from the clean Git source configuration')
    files=list(APP)
    for line in (ROOT/'dependencies.sha256').read_text(encoding='utf8').splitlines():
        sha,name=line.split('  ',1)
        p=Path(name)
        if p.is_absolute() or '..' in p.parts or p.parts[0] not in ('runtime','models','tools'):
            raise ValueError(name)
        if p.suffix.lower() in ('.gguf','.partial','.mp4','.webm','.jpg','.log','.csv','.pkl','.pt','.safetensors','.bin'):
            raise ValueError(name)
        if p.parts[0]=='models' and name not in ('models/ability.npy','models/rec.onnx','models/det.onnx'):
            raise ValueError(name)
        if digest(assets/p)!=sha:raise ValueError('Runtime checksum mismatch: '+name)
        (stage/p).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(assets/p,stage/p)
        files.append(name)
    for name in APP:shutil.copyfile(ROOT/name,stage/name)
    files.append('installed.flag')
    (stage/'installed.flag').write_text(f'VALCUT {VERSION}\n',encoding='ascii')
    # NSIS only sees this explicit list. Ignore any leftovers from earlier builds.
    data=defaultdict(list)
    dirs=set()
    for file in files:
        rel=Path(file)
        if any(c in file for c in ('$', '"','\r','\n','*','?')):raise ValueError(file)
        data[rel.parent].append(rel)
        dirs.update(p for p in rel.parents if p!=Path('.'))
    install=[];uninstall=[]
    for folder,paths in sorted(data.items()):
        suffix='' if folder==Path('.') else '\\'+str(folder)
        install.append('SetOutPath "$INSTDIR'+suffix+'"')
        for rel in paths:
            install.append('File "build\\app\\'+str(rel)+'"')
            uninstall.append('Delete "$INSTDIR\\'+str(rel)+'"')
    for folder in sorted(dirs,key=lambda p:(-len(p.parts),str(p))):
        uninstall.append('RMDir "$INSTDIR\\'+str(folder)+'"')
    for key,lines in [('install',install),('uninstall',uninstall)]:
        (ROOT/'build'/(key+'.nsh')).write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
    (ROOT/'build'/'contents.txt').write_text('\n'.join(files),encoding='utf8')
    print('Staged',len(files),'files, no GGUF',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--assets',type=Path,required=True)
    p.add_argument('--compiler',type=Path,help='NSIS makensis.exe')
    args=p.parse_args()
    stage(args.assets.resolve())
    if args.compiler:
        exe=args.compiler.resolve()
        env=dict(os.environ,NSISDIR=str(exe.parent.parent if exe.parent.name.lower()=='bin' else exe.parent))
        subprocess.run([str(exe),'/INPUTCHARSET','UTF8',f'/DAPP_VERSION={VERSION}','/V2','setup.nsi'],cwd=ROOT,env=env,check=True)
        setup=ROOT/f'dist/VALCUT-{VERSION}-Windows-x64-Setup.exe'
        setup.with_suffix('.exe.sha256').write_text(digest(setup)+'  '+setup.name+'\n',encoding='ascii')
