"""Release-only updater. Never installs over user data or library directories."""
from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile
REPO='Propeex/Game-Archive'
VERSION='0.9.15'
ASSET='Game_Archive_Windows.zip'
FILES={'app.py','core.py','legacy.py','platforms.py','updater.py','launch_app.pyw','requirements.txt','Setup.bat','archive.ico','settings.svg','trash.svg','chevron-right.svg','chevron-down.svg','plus.svg','link.svg','unlink.svg','README.txt','SOURCES.txt'}
ALLOWED={'_internal/'+x for x in FILES}|{'Game Archive.exe'}
REQUIRED={'_internal/'+x for x in ('app.py','core.py','legacy.py','platforms.py','updater.py','launch_app.pyw','Setup.bat','requirements.txt')}
MAX_BYTES=15*1024*1024

def version(s):
    m=re.fullmatch(r'v?(\d+)\.(\d+)(?:\.(\d+))?',s)
    return tuple(int(x or 0) for x in m.groups()) if m else None

def request(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'GameArchive/'+VERSION,'Accept':'application/vnd.github+json'})
    with urllib.request.urlopen(req,timeout=6) as r:
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('Update size limit exceeded')
    return data

def stage_zip(data,expected,stage):
    if not re.fullmatch(r'[0-9a-f]{64}',expected) or hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Update SHA-256 mismatch')
    import io
    stage=Path(stage);seen=set();total=0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.is_dir():continue
            name=info.filename
            if name not in ALLOWED or name in seen or (info.external_attr>>16)&0o170000==0o120000:raise ValueError('Unexpected update file: '+name)
            seen.add(name);total+=info.file_size
            if total>MAX_BYTES:raise ValueError('Extracted size limit exceeded')
            dest=stage/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(info))
    if not REQUIRED<=seen:raise ValueError('Incomplete update archive')
    return stage

def fetch_update():
    release=json.loads(request('https://api.github.com/repos/'+REPO+'/releases/latest',1024*1024))
    tag=release.get('tag_name','');v=version(tag)
    if not v or v<=version(VERSION) or release.get('draft') or release.get('prerelease'):return None
    asset=next((a for a in release.get('assets',[]) if a['name']==ASSET),None)
    if not asset:return None
    url=asset['browser_download_url'];prefix='https://github.com/'+REPO+'/releases/download/'+tag+'/'
    if url!=prefix+ASSET:raise ValueError('Unexpected release asset URL')
    h=asset.get('digest') or ''
    if h.startswith('sha256:'):expected=h[7:]
    else:
        checksum=next((a for a in release['assets'] if a['name']==ASSET+'.sha256'),None)
        if not checksum or checksum['browser_download_url']!=prefix+ASSET+'.sha256':raise ValueError('Release checksum unavailable')
        expected=request(checksum['browser_download_url'],4096).decode('ascii').split()[0].lower()
    data=request(url,MAX_BYTES);temp=Path(tempfile.mkdtemp(prefix='GameArchiveUpdate-'))
    try:stage_zip(data,expected,temp/'stage');return temp
    except Exception:shutil.rmtree(temp,ignore_errors=True);raise

def start_install(temp,root):
    temp=Path(temp);helper=temp/'install.py';shutil.copy2(__file__,helper)
    subprocess.Popen([sys.executable,str(helper),'--install',str(temp),str(root),str(os.getpid())],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),cwd=str(temp))

def install(temp,root,pid):
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        k=ctypes.windll.kernel32;k.OpenProcess.restype=wintypes.HANDLE;k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.CloseHandle.argtypes=[wintypes.HANDLE];h=k.OpenProcess(0x00100000,False,pid)
        if h:
            result=k.WaitForSingleObject(h,60000);k.CloseHandle(h)
            if result!=0:raise RuntimeError('Application did not exit')
    stage=temp/'stage';back=temp/'backup';changes=[]
    try:
        for p in sorted(stage.rglob('*')):
            if not p.is_file():continue
            rel=p.relative_to(stage).as_posix()
            if rel not in ALLOWED:raise ValueError('Unexpected path')
            dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True);old=back/rel
            if dst.exists():old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,old)
            pending=dst.with_name(dst.name+'.update-tmp');shutil.copy2(p,pending);os.replace(pending,dst);changes.append((dst,old))
        # New dependency requirements must be checked by the launcher.
        marker=root/'_internal'/'.venv'/'.archive-essentials-v1'
        # Marker remains valid for same Qt dependency family; setup checks version on change.
        subprocess.Popen([str(root/'Game Archive.exe')],cwd=str(root))
    except Exception:
        for dst,old in reversed(changes):
            if old.exists():shutil.copy2(old,dst)
            else:dst.unlink(missing_ok=True)
        subprocess.Popen([str(root/'Game Archive.exe')],cwd=str(root));raise
    finally:shutil.rmtree(temp,ignore_errors=True)

if __name__=='__main__' and len(sys.argv)==5 and sys.argv[1]=='--install':install(Path(sys.argv[2]),Path(sys.argv[3]),int(sys.argv[4]))
